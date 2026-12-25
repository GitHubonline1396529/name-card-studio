"""Card store: one directory per card.

The directory name is the SHA-256 of the first uploaded image; image files
are named by their own digest as well. This module only owns files,
`meta.json`, the image index, thumbnails and the trash directory. It does
not run OCR or call an LLM.

Every write goes through `core.fs.atomic_json` or `atomic_write`, so a crash
cannot leave a half-written `meta.json` behind.
"""

from __future__ import annotations

import copy
import io
import json
import logging
import shutil
import threading
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageOps

from .. import config, messages
from ..core import marks, review
from ..core.errors import (
    CardError,
    CardNotFound,
    TooManyImages,
    UnsupportedImage,
)
from ..core.fs import atomic_json, atomic_write, sha256_bytes
from ..core.ids import CARD_ID_RE, SHA_RE
from ..core.status import (
    STATUS_COLLECTING,
    STATUS_DONE,
    STATUS_FAILED,
    STATUS_OCR_DONE,
    STATUS_OCR_FAILED,
    STATUS_OCR_PENDING,
    STATUS_STALE,
    UNRECOGNIZED_STATUSES,
)
from ..core.text import clean_qr_wx
from ..core.time import now_iso

log = logging.getLogger(__name__)

# Process-wide generation numbers let multiple CardStore instances for the
# same directory notice writes made through one another. External processes
# stay outside this registry and require an explicit `reload()`.
_CACHE_REGISTRY_LOCK = threading.Lock()
_CACHE_GENERATIONS: dict[str, int] = {}


def _cache_key(path: Path) -> str:
    try:
        return str(path.resolve())
    except OSError:
        return str(path)


def _get_cache_generation(key: str) -> int:
    with _CACHE_REGISTRY_LOCK:
        return _CACHE_GENERATIONS.get(key, 0)


def _bump_cache_generation(key: str) -> int:
    with _CACHE_REGISTRY_LOCK:
        generation = _CACHE_GENERATIONS.get(key, 0) + 1
        _CACHE_GENERATIONS[key] = generation
        return generation


def _clean_name(name: str) -> str:
    base = Path(name or "image").name
    return base[:120] or "image"


class CardStore:
    """Own the card directories, metadata, image index and thumbnails.

    The store keeps a deep-copied in-memory snapshot of valid metadata plus
    lazily derived duplicate and statistics caches. Reads return copies, and
    writes through this store update the snapshot after the atomic disk write
    succeeds. Call `reload()` after an external process edits `meta.json`
    directly.

    Attributes:
        cards_dir: Directory holding one subdirectory per card.
        trash_dir: Where deleted cards and images are moved.
        tmp_dir: Scratch space used by atomic writes.
        index_path: JSON file mapping image digests to card IDs.
    """

    def __init__(self, cards_dir: Path | None = None):
        """Open the library and rebuild the index when it is missing.

        Args:
            cards_dir: Alternative card directory, used by tests.
        """
        config.ensure_dirs()
        self.cards_dir = Path(cards_dir or config.CARDS_DIR)
        self.trash_dir = config.TRASH_DIR
        self.tmp_dir = config.TMP_DIR
        self.index_path = config.INDEX_PATH
        self.cards_dir.mkdir(parents=True, exist_ok=True)
        self.trash_dir.mkdir(parents=True, exist_ok=True)
        self.tmp_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._card_locks: dict[str, threading.RLock] = {}
        self._cache_key = _cache_key(self.cards_dir)
        self._cache_generation = 0
        self._cards: dict[str, dict] = {}
        self._stamps: dict[str, tuple[int, int]] = {}
        self._stats_cache: dict[str, int] | None = None
        self._duplicate_cache: dict[str, dict] | None = None
        self._summary_cache: dict[str, int] | None = None
        self._load_cards_locked()
        self._index: dict[str, str] = self._load_index()
        if not self._index:
            self.rebuild_index()

    # ------------------------------------------------------------ 内存快照
    @staticmethod
    def _read_meta(path: Path) -> dict:
        """Decode one `meta.json` file and require a JSON object."""
        meta = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(meta, dict):
            raise ValueError(messages.META_NOT_OBJECT)
        return meta

    @staticmethod
    def _stamp(path: Path) -> tuple[int, int]:
        """Return the modification stamp of one metadata file."""
        info = path.stat()
        return (info.st_mtime_ns, info.st_size)

    def _load_cards_locked(self) -> None:
        """Replace the snapshot from disk and drop every derived cache."""
        cards: dict[str, dict] = {}
        stamps: dict[str, tuple[int, int]] = {}
        if self.cards_dir.exists():
            for directory in self.cards_dir.iterdir():
                if not directory.is_dir() or not CARD_ID_RE.match(
                    directory.name
                ):
                    continue
                path = directory / "meta.json"
                try:
                    meta = self._read_meta(path)
                    if meta.get("id") != directory.name:
                        continue
                    stamp = self._stamp(path)
                except Exception:
                    continue
                cards[directory.name] = meta
                stamps[directory.name] = stamp
        self._cards = cards
        self._stamps = stamps
        self._stats_cache = None
        self._duplicate_cache = None
        self._summary_cache = None
        self._cache_generation = _get_cache_generation(self._cache_key)

    def _sync_cache_locked(self) -> None:
        """Reload the snapshot when another instance wrote to the same dir."""
        if _get_cache_generation(self._cache_key) != self._cache_generation:
            self._load_cards_locked()

    def _cache_card_locked(self, meta: dict) -> None:
        """Store a copy of one card and invalidate affected derived caches."""
        card_id = meta["id"]
        old = self._cards.get(card_id)
        self._cards[card_id] = copy.deepcopy(meta)
        if old is None or old.get("status", "") != meta.get("status", ""):
            self._stats_cache = None
        if old is None:
            if meta.get("entries"):
                self._duplicate_cache = None
        elif old.get("entries") != meta.get("entries") or old.get(
            "created_at", ""
        ) != meta.get("created_at", ""):
            self._duplicate_cache = None
        self._summary_cache = None

    def _drop_cached_card_locked(self, card_id: str) -> None:
        """Remove one card from the snapshot and invalidate derived caches."""
        old = self._cards.pop(card_id, None)
        self._stamps.pop(card_id, None)
        if old is None:
            return
        self._stats_cache = None
        if old.get("entries"):
            self._duplicate_cache = None
        self._summary_cache = None
        self._cache_generation = _bump_cache_generation(self._cache_key)

    def _record_saved_card(self, meta: dict) -> None:
        """Publish a successfully saved card to the in-memory snapshot."""
        card_id = meta["id"]
        path = self._meta_path(card_id)
        with self._lock:
            self._sync_cache_locked()
            self._cache_card_locked(meta)
            self._stamps[card_id] = self._stamp(path)
            self._cache_generation = _bump_cache_generation(self._cache_key)

    def _stats_counts_locked(self) -> dict[str, int]:
        """Return the cached status counts for the current snapshot."""
        if self._stats_cache is None:
            counts: dict[str, int] = {}
            for meta in self._cards.values():
                status = meta.get("status", "")
                counts[status] = counts.get(status, 0) + 1
            self._stats_cache = counts
        return self._stats_cache

    def _duplicate_index_locked(self) -> dict[str, dict]:
        """Return the cached duplicate index for the current snapshot."""
        if self._duplicate_cache is None:
            from ..core import duplicates

            self._duplicate_cache = duplicates.duplicate_index(
                list(self._cards.values())
            )
        return self._duplicate_cache

    def reload(self) -> None:
        """Reload the card snapshot from disk and drop all derived caches.

        Call this after an external script or migration writes `meta.json`
        files directly. Writes through any `CardStore` for the same directory
        update the snapshot automatically.
        """
        with self._lock:
            self._load_cards_locked()
            self._cache_generation = _bump_cache_generation(self._cache_key)

    # ------------------------------------------------------------ 索引
    def _load_index(self) -> dict[str, str]:
        try:
            if self.index_path.exists():
                data = json.loads(self.index_path.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    return {
                        str(k): str(v)
                        for k, v in data.items()
                        if SHA_RE.match(str(k))
                    }
        except Exception as exc:
            log.warning("Failed to read the card index, rebuilding: %s", exc)
        return {}

    def _save_index(self) -> None:
        with self._lock:
            atomic_json(self.index_path, self._index)

    def rebuild_index(self) -> dict[str, str]:
        """Rebuild the image index from the `meta.json` files on disk.

        Returns:
            The new mapping from image SHA-256 to card ID.
        """
        index: dict[str, str] = {}
        for meta in self.iter_cards():
            for image in meta.get("images", []):
                index[image["sha256"]] = meta["id"]
        with self._lock:
            self._index = index
            self._save_index()
        return index

    def image_owner(self, sha: str) -> str | None:
        """Return the card that owns an image digest.

        Args:
            sha: Image SHA-256.

        Returns:
            The owning card ID, or `None` when the digest is unknown or its
            card directory no longer exists.
        """
        with self._lock:
            cid = self._index.get(sha)
        if cid and self.card_dir(cid).exists():
            return cid
        return None

    def _register(self, cid: str, sha: str) -> None:
        with self._lock:
            self._index[sha] = cid
            self._save_index()

    def _unregister(self, sha: str) -> None:
        with self._lock:
            self._index.pop(sha, None)
            self._save_index()

    # ------------------------------------------------------------ 基础
    def card_dir(self, card_id: str) -> Path:
        """Return the directory of a card after validating its ID.

        Args:
            card_id: Card identifier, the SHA-256 of the first image.

        Returns:
            The card directory path.

        Raises:
            CardNotFound: If the ID is not a valid digest.
        """
        if not CARD_ID_RE.match(card_id or ""):
            raise CardNotFound(messages.CARD_ID_INVALID)
        return self.cards_dir / card_id

    def lock(self, card_id: str) -> threading.RLock:
        """Return the per-card lock used to serialise writes.

        Args:
            card_id: Card whose lock is requested.

        Returns:
            A re-entrant lock dedicated to that card.
        """
        with self._lock:
            return self._card_locks.setdefault(card_id, threading.RLock())

    def _meta_path(self, card_id: str) -> Path:
        return self.card_dir(card_id) / "meta.json"

    def get(self, card_id: str) -> dict:
        """Read and parse the metadata of one card.

        Cached entries are revalidated against the metadata file stamp so
        direct edits to `meta.json` remain visible.

        Args:
            card_id: Card to read.

        Returns:
            A fresh copy of the decoded `meta.json` object.

        Raises:
            CardNotFound: If the ID is invalid or the card does not exist.
            CardError: If the metadata is not a JSON object or is corrupt.
        """
        if not CARD_ID_RE.match(card_id or ""):
            raise CardNotFound(messages.CARD_ID_INVALID)
        path = self._meta_path(card_id)
        with self._lock:
            self._sync_cache_locked()
            cached = self._cards.get(card_id)
            if cached is not None:
                try:
                    stamp = self._stamp(path)
                except OSError:
                    stamp = None
                if stamp is not None and self._stamps.get(card_id) == stamp:
                    return copy.deepcopy(cached)
            if not path.exists():
                self._drop_cached_card_locked(card_id)
                raise CardNotFound(messages.CARD_NOT_FOUND)
            try:
                meta = self._read_meta(path)
            except Exception as exc:
                self._drop_cached_card_locked(card_id)
                raise CardError(
                    messages.META_JSON_CORRUPT.format(error=exc)
                ) from exc
            if meta.get("id") == card_id:
                self._cache_card_locked(meta)
                try:
                    self._stamps[card_id] = self._stamp(path)
                except OSError:
                    self._stamps.pop(card_id, None)
                self._cache_generation = _bump_cache_generation(self._cache_key)
            else:
                self._drop_cached_card_locked(card_id)
            return copy.deepcopy(meta)

    def save(self, meta: dict) -> dict:
        """Write metadata atomically and refresh its update timestamp.

        Updates the in-memory snapshot only after the atomic disk write
        succeeds.

        Args:
            meta: Metadata to persist; it must carry an `id`.

        Returns:
            The same metadata with `updated_at` set.
        """
        cid = meta["id"]
        meta["updated_at"] = now_iso()
        with self.lock(cid):
            atomic_json(self._meta_path(cid), meta)
            self._record_saved_card(meta)
        return meta

    def update_relationship(
        self, card_id: str, updates: dict[str, str]
    ) -> dict:
        """Update the card-level relationship fields.

        Args:
            card_id: Card to update.
            updates: Mapping of relationship field names to new values.

        Returns:
            The updated metadata.

        Raises:
            CardError: If no field is given, a field is unknown, or a value
                is not allowed.
            CardNotFound: If the card does not exist.
        """
        if not updates:
            raise CardError(messages.RELATIONSHIP_NO_FIELDS)
        unknown = [
            field
            for field in updates
            if field not in config.RELATIONSHIP_OPTIONS
        ]
        if unknown:
            raise CardError(
                messages.RELATIONSHIP_FIELD_INVALID.format(field=unknown[0])
            )
        for field, value in updates.items():
            if value not in config.RELATIONSHIP_OPTIONS[field]:
                raise CardError(
                    messages.RELATIONSHIP_VALUE_INVALID.format(value=value)
                )
        with self.lock(card_id):
            meta = self.get(card_id)
            for field, default in config.RELATIONSHIP_DEFAULTS.items():
                if meta.get(field) not in config.RELATIONSHIP_OPTIONS[field]:
                    meta[field] = default
            meta.update(updates)
            self.save(meta)
            return meta

    def set_wechat_mark(self, card_id: str, username: str, status: str) -> dict:
        """Set or clear the current user's WeChat contact status.

        Args:
            card_id: Card to update.
            username: Immutable login name of the user owning the mark.
            status: One of the four statuses or `未标记`.

        Returns:
            The updated metadata.

        Raises:
            CardError: If the status is not allowed.
            CardNotFound: If the card does not exist.
        """
        if status not in config.WECHAT_MARK_CHOICES:
            raise CardError(
                messages.WECHAT_MARK_VALUE_INVALID.format(value=status)
            )
        with self.lock(card_id):
            meta = self.get(card_id)
            marks.set_user_mark(meta, username, str(status))
            self.save(meta)
            return meta

    def set_nature(self, card_id: str, nature: str) -> dict:
        """Replace the card-level nature.

        Args:
            card_id: Card to update.
            nature: New nature value.

        Returns:
            The updated metadata.

        Raises:
            CardError: If the value is not allowed.
            CardNotFound: If the card does not exist.
        """
        if nature not in config.NATURE_OPTIONS:
            raise CardError(
                messages.RELATIONSHIP_VALUE_INVALID.format(value=nature)
            )
        with self.lock(card_id):
            meta = self.get(card_id)
            meta["nature"] = nature
            self.save(meta)
            return meta

    def set_cooperator(self, card_id: str, cooperator: str) -> dict:
        """Replace the card-level cooperating salesperson.

        Args:
            card_id: Card to update.
            cooperator: Login name of the assigned user, or an empty string
                to clear the assignment.

        Returns:
            The updated metadata.

        Raises:
            CardNotFound: If the card does not exist.
        """
        with self.lock(card_id):
            meta = self.get(card_id)
            meta[config.COOPERATOR_FIELD] = str(cooperator or "").strip()
            self.save(meta)
            return meta

    def update_fields(self, card_id: str, entries: list[dict]) -> dict:
        """Replace the editable field values of a card's entries.

        Internal keys such as `confidence`, `entry_index` and the review
        metadata are kept. The card label is rebuilt from the first entry's
        name and company.

        Args:
            card_id: Card to update.
            entries: New values, one dict per existing entry, in order.

        Returns:
            The updated metadata.

        Raises:
            CardError: If the card is reviewed, has no entries, the body is
                malformed, an unknown field is sent or a value is not text.
            CardNotFound: If the card does not exist.
        """
        with self.lock(card_id):
            meta = self.get(card_id)
            if meta.get("reviewed"):
                raise CardError(messages.CARD_REVIEWED_LOCKED)
            current = meta.get("entries") or []
            if not current:
                raise CardError(messages.FIELD_NO_ENTRIES)
            if len(entries) != len(current):
                raise CardError(messages.FIELD_ENTRIES_MISMATCH)

            cleaned: list[dict[str, str]] = []
            for updates in entries:
                if not isinstance(updates, dict):
                    raise CardError(messages.FIELD_BODY_INVALID)
                unknown = [
                    field for field in updates if field not in config.FIELDS
                ]
                if unknown:
                    raise CardError(
                        messages.FIELD_UNKNOWN.format(field=unknown[0])
                    )
                row: dict[str, str] = {}
                for field, value in updates.items():
                    if not isinstance(value, str):
                        raise CardError(
                            messages.FIELD_VALUE_INVALID.format(field=field)
                        )
                    row[field] = value.strip()
                cleaned.append(row)

            for entry, updates in zip(current, cleaned, strict=True):
                entry.update(updates)
            first = current[0]
            meta["label"] = " · ".join(
                part
                for part in (first.get("name", ""), first.get("company", ""))
                if part
            )
            self.save(meta)
            return meta

    def set_reviewed(
        self, card_id: str, reviewed: bool, reviewer: str = ""
    ) -> dict:
        """Mark a card as reviewed or move it back to unreviewed.

        Review reasons stay in the entries. Marking a stale or failed card
        reviewed also normalises its status to `done` and clears old errors,
        so the card no longer looks like pending work.

        Args:
            card_id: Card to update.
            reviewed: New review state.
            reviewer: Login name of the user performing the change; cleared
                when the card returns to unreviewed.

        Returns:
            The updated metadata.

        Raises:
            CardError: If the value is not a boolean or the card has no
                entries to review.
            CardNotFound: If the card does not exist.
        """
        if not isinstance(reviewed, bool):
            raise CardError(messages.REVIEW_BODY_INVALID)
        with self.lock(card_id):
            meta = self.get(card_id)
            if reviewed and not meta.get("entries"):
                raise CardError(messages.REVIEW_WITHOUT_FIELDS)
            meta["reviewed"] = reviewed
            meta["reviewed_at"] = now_iso() if reviewed else ""
            meta["reviewer"] = reviewer if reviewed else ""
            if reviewed:
                if meta.get("status") in (
                    STATUS_STALE,
                    STATUS_FAILED,
                    STATUS_OCR_FAILED,
                ):
                    meta["status"] = STATUS_DONE
                meta["errors"] = []
            self.save(meta)
            return meta

    @staticmethod
    def _clear_review(meta: dict) -> None:
        """Drop the review flag after the card content changes."""
        meta["reviewed"] = False
        meta["reviewed_at"] = ""
        meta["reviewer"] = ""

    def iter_cards(self) -> list[dict]:
        """Return every valid card, newest first.

        Cards with unreadable or mismatched metadata are skipped rather than
        aborting the whole listing. The returned dictionaries are fresh copies
        of the in-memory snapshot.

        Returns:
            Metadata dicts sorted by creation time, descending.
        """
        with self._lock:
            self._sync_cache_locked()
            cards = sorted(
                self._cards.values(),
                key=lambda meta: meta.get("created_at", ""),
                reverse=True,
            )
        return copy.deepcopy(cards)

    def list_cards(
        self,
        query: str = "",
        status: str = "",
        metas: list[dict] | None = None,
    ) -> list[dict]:
        """Return cards filtered by keyword and status.

        Args:
            query: Case-insensitive text matched against ID, label and the
                name, company, mobile and email of each entry.
            status: Exact status to keep; empty keeps every status.
            metas: Preloaded metadata to filter. The cached snapshot is used
                when omitted, letting callers reuse one list for filtering
                and statistics.

        Returns:
            Matching metadata dicts, newest first.
        """
        q = (query or "").strip().lower()
        cards = self.iter_cards() if metas is None else metas
        if status:
            cards = [m for m in cards if m.get("status") == status]
        if q:

            def match(meta: dict) -> bool:
                hay = " ".join(
                    [
                        meta.get("id", ""),
                        meta.get("label", ""),
                        " ".join(
                            str(e.get(k, ""))
                            for e in meta.get("entries", [])
                            for k in ("name", "company", "mobile", "email")
                        ),
                    ]
                ).lower()
                return q in hay

            cards = [m for m in cards if match(m)]
        return cards

    def stats(self, metas: list[dict] | None = None) -> dict:
        """Count cards per status.

        Args:
            metas: Preloaded metadata to count. The cached snapshot is used
                when omitted.

        Returns:
            Mapping from status value to number of cards.
        """
        if metas is not None:
            counts: dict[str, int] = {}
            for meta in metas:
                status = meta.get("status", "")
                counts[status] = counts.get(status, 0) + 1
            return counts
        with self._lock:
            self._sync_cache_locked()
            counts = self._stats_counts_locked()
        return dict(counts)

    def revision(self) -> int:
        """Return a change counter for the current card snapshot.

        The counter increases after every create, save, delete or reload so
        lightweight polling clients can refresh only when cards changed.

        Returns:
            Monotonic in-process revision number for this card directory.
        """
        with self._lock:
            self._sync_cache_locked()
            return self._cache_generation

    def duplicate_index(self) -> dict[str, dict]:
        """Return the cached duplicate index for the current snapshot.

        The cache is invalidated only when cards with entries are added or
        removed, or when a card's entries or creation time change.

        Returns:
            Mapping from duplicate card ID to `{"is_duplicate",
            "duplicate_of"}`.
        """
        with self._lock:
            self._sync_cache_locked()
            index = self._duplicate_index_locked()
        return copy.deepcopy(index)

    def stats_summary(self) -> dict:
        """Return the cached taskbar summary for the current snapshot.

        Returns:
            Mapping with `pending`, `duplicates`, `needs_review`, `total` and
            `revision`. `pending` sums the unrecognized statuses, `duplicates`
            counts cards in the duplicate index, `needs_review` counts `done`
            cards carrying a truthy top-level `needs_review` flag, and
            `revision` is the snapshot change counter.
        """
        with self._lock:
            self._sync_cache_locked()
            if self._summary_cache is None:
                counts = self._stats_counts_locked()
                index = self._duplicate_index_locked()
                self._summary_cache = {
                    "pending": sum(
                        counts.get(status, 0)
                        for status in UNRECOGNIZED_STATUSES
                    ),
                    "duplicates": len(index),
                    "needs_review": sum(
                        1
                        for meta in self._cards.values()
                        if meta.get("status") == STATUS_DONE
                        and meta.get("needs_review")
                    ),
                    "total": len(self._cards),
                    "revision": self._cache_generation,
                }
            summary = self._summary_cache
        return dict(summary)

    # ------------------------------------------------------------ 图片检查
    def inspect_upload(self, data: bytes, original_name: str) -> dict:
        """Validate one uploaded image and build its stored metadata.

        Args:
            data: Encoded image bytes.
            original_name: Original file name, kept for tracing.

        Returns:
            Digest, format, size, dimensions and a JPEG thumbnail.

        Raises:
            UnsupportedImage: If the bytes are empty, too large or unreadable.
        """
        return self._inspect(data, original_name)

    def _inspect(self, data: bytes, original_name: str) -> dict:
        if not data:
            raise UnsupportedImage(messages.EMPTY_FILE)
        if len(data) > config.MAX_UPLOAD_MB * 1024 * 1024:
            raise UnsupportedImage(
                messages.IMAGE_TOO_LARGE.format(limit=config.MAX_UPLOAD_MB)
            )
        try:
            with Image.open(io.BytesIO(data)) as im:
                im.verify()
            with Image.open(io.BytesIO(data)) as im:
                fmt = (im.format or "").upper()
                width, height = im.size
                im = ImageOps.exif_transpose(im)
                im = im.convert("RGB")
                im.thumbnail((config.THUMB_MAX_SIDE, config.THUMB_MAX_SIDE))
                buf = io.BytesIO()
                im.save(buf, "JPEG", quality=82)
                thumb = buf.getvalue()
        except UnsupportedImage:
            raise
        except Exception as exc:
            raise UnsupportedImage(
                messages.IMAGE_UNREADABLE.format(error=exc)
            ) from exc
        ext = config.IMAGE_FORMAT_EXT.get(fmt)
        if not ext:
            raise UnsupportedImage(
                messages.IMAGE_FORMAT_UNSUPPORTED.format(fmt=fmt or "未知")
            )
        return {
            "sha256": sha256_bytes(data),
            "ext": ext,
            "width": width,
            "height": height,
            "original_name": _clean_name(original_name),
            "size": len(data),
            "thumb": thumb,
        }

    def _write_image(self, card_id: str, info: dict, data: bytes) -> dict:
        base = self.card_dir(card_id)
        rel = Path("images") / f"{info['sha256']}{info['ext']}"
        (base / rel).parent.mkdir(parents=True, exist_ok=True)
        if not (base / rel).exists():
            atomic_write(base / rel, data)
        thumb_rel = Path("thumbs") / f"{info['sha256']}.jpg"
        (base / thumb_rel).parent.mkdir(parents=True, exist_ok=True)
        atomic_write(base / thumb_rel, info["thumb"])
        return {
            "sha256": info["sha256"],
            "file": rel.as_posix(),
            "thumb": thumb_rel.as_posix(),
            "original_name": info["original_name"],
            "size": info["size"],
            "width": info["width"],
            "height": info["height"],
            "added_at": now_iso(),
            "ocr_status": "pending",
            "ocr_mean": 0.0,
            "ocr_min": 0.0,
        }

    # ------------------------------------------------------------ 创建 / 追加
    def create_card(
        self, uploads: list[tuple[bytes, str]], created_by: str = "su"
    ) -> tuple[dict, bool]:
        """Create a card from one or two uploaded images.

        When an upload already belongs to a card, the remaining images are
        appended to that card instead of creating a duplicate.

        Args:
            uploads: Pairs of image bytes and original file names.
            created_by: Login name that owns the new card. CLI and migration
                callers keep the `su` default; the Web API passes the session
                user.

        Returns:
            A tuple of the card metadata and whether a new card was created.

        Raises:
            CardError: If no image is given, images belong to different cards,
                or the target directory already exists.
            TooManyImages: If more than the configured image limit is sent.
            UnsupportedImage: If an upload is empty, too large or unreadable.
        """
        if not uploads:
            raise CardError(messages.NO_IMAGES_RECEIVED)
        if len(uploads) > config.MAX_IMAGES_PER_CARD:
            raise TooManyImages(
                messages.TOO_MANY_IMAGES_ONCE.format(
                    limit=config.MAX_IMAGES_PER_CARD
                )
            )
        infos: list[dict] = []
        seen: set[str] = set()
        for data, name in uploads:
            info = self._inspect(data, name)
            if info["sha256"] in seen:
                continue
            seen.add(info["sha256"])
            info["_data"] = data
            infos.append(info)

        owners = {
            o for o in (self.image_owner(i["sha256"]) for i in infos) if o
        }
        if len(owners) > 1:
            raise CardError(messages.IMAGES_ACROSS_CARDS)
        if owners:
            cid = owners.pop()
            for info in infos:
                if self.image_owner(info["sha256"]) is None:
                    self.add_upload(cid, info["_data"], info["original_name"])
            return self.get(cid), False

        cid = infos[0]["sha256"]
        base = self.card_dir(cid)
        if base.exists():
            raise CardError(messages.CARD_ALREADY_EXISTS)
        base.mkdir(parents=True, exist_ok=True)
        for sub in ("images", "thumbs", "ocr"):
            (base / sub).mkdir(parents=True, exist_ok=True)

        images = [self._write_image(cid, info, info["_data"]) for info in infos]
        status = (
            STATUS_OCR_PENDING
            if len(images) >= config.MAX_IMAGES_PER_CARD
            else STATUS_COLLECTING
        )
        meta = {
            "id": cid,
            "schema_version": 2,
            "status": status,
            "created_at": now_iso(),
            "updated_at": now_iso(),
            "created_by": created_by,
            "single_confirmed": False,
            "label": "",
            "wechat_contact": config.RELATIONSHIP_DEFAULTS["wechat_contact"],
            "wechat_marks": {},
            "nature": config.RELATIONSHIP_DEFAULTS["nature"],
            "cooperator": config.COOPERATOR_DEFAULT,
            "reviewed": False,
            "reviewer": "",
            "reviewed_at": "",
            "images": images,
            "entries": [],
            "llm": None,
            "errors": [],
        }
        self.save(meta)
        for image in images:
            self._register(cid, image["sha256"])
        return meta, True

    def add_upload(
        self,
        card_id: str,
        data: bytes,
        original_name: str,
        info: dict | None = None,
    ) -> dict:
        """Append one image to an existing card.

        Args:
            card_id: Card receiving the image.
            data: Image bytes.
            original_name: Original file name, kept for tracing.
            info: Result of `inspect_upload` for the same bytes. When omitted,
                the image is inspected here; callers that already inspected
                it can pass the result to avoid decoding twice.

        Returns:
            The updated metadata; unchanged when the image is already there.

        Raises:
            CardNotFound: If the card does not exist.
            TooManyImages: If the card already holds the maximum images.
            CardError: If the image belongs to another card.
            UnsupportedImage: If the bytes are not a supported image.
        """
        info = info or self._inspect(data, original_name)
        with self.lock(card_id):
            meta = self.get(card_id)
            if any(img["sha256"] == info["sha256"] for img in meta["images"]):
                return meta
            if len(meta["images"]) >= config.MAX_IMAGES_PER_CARD:
                raise TooManyImages(
                    messages.TOO_MANY_IMAGES_ON_CARD.format(
                        limit=config.MAX_IMAGES_PER_CARD
                    )
                )
            owner = self.image_owner(info["sha256"])
            if owner and owner != card_id:
                raise CardError(messages.IMAGE_ALREADY_OWNED)
            image = self._write_image(card_id, info, data)
            meta["images"].append(image)
            self._clear_review(meta)
            if meta.get("entries"):
                meta["status"] = STATUS_STALE
            elif len(meta["images"]) >= config.MAX_IMAGES_PER_CARD or meta.get(
                "single_confirmed"
            ):
                meta["status"] = STATUS_OCR_PENDING
            else:
                meta["status"] = STATUS_COLLECTING
            self.save(meta)
            self._register(card_id, info["sha256"])
            return meta

    def remove_image(self, card_id: str, sha: str) -> dict:
        """Remove one image from a card and move its files to the trash.

        Args:
            card_id: Card owning the image.
            sha: Digest of the image to remove.

        Returns:
            The updated metadata.

        Raises:
            CardError: If the digest is invalid or it is the last image.
            CardNotFound: If the card or the image does not exist.
        """
        if not SHA_RE.match(sha or ""):
            raise CardError(messages.IMAGE_ID_INVALID)
        with self.lock(card_id):
            meta = self.get(card_id)
            image = next(
                (i for i in meta["images"] if i["sha256"] == sha), None
            )
            if image is None:
                raise CardNotFound(messages.IMAGE_NOT_FOUND)
            if len(meta["images"]) <= 1:
                raise CardError(messages.LAST_IMAGE_CANNOT_DELETE)

            base = self.card_dir(card_id)
            rels = [
                rel for rel in (image.get("file"), image.get("thumb")) if rel
            ]
            rels.append(str(Path("ocr") / f"{sha}.json"))

            meta["images"] = [i for i in meta["images"] if i["sha256"] != sha]
            self._clear_review(meta)
            if len(meta["images"]) == 1:
                # 主动删到只剩一张，说明这张卡按单面处理
                meta["single_confirmed"] = True
            if meta.get("entries"):
                meta["status"] = STATUS_STALE
            elif meta.get("single_confirmed") and meta["images"]:
                meta["status"] = (
                    STATUS_OCR_DONE
                    if all(
                        i.get("ocr_status") == "done" for i in meta["images"]
                    )
                    else STATUS_OCR_PENDING
                )
            else:
                meta["status"] = STATUS_COLLECTING
            self.save(meta)
            self._unregister(sha)
            self._trash_image(base, card_id, sha, image, rels)
            return meta

    def _trash_image(
        self, base: Path, card_id: str, sha: str, image: dict, rels: list[str]
    ) -> None:
        """Move an image and its OCR file into the trash group for its card."""
        target = self.trash_dir / f"{sha[:16]}_{datetime.now():%Y%m%d-%H%M%S}"
        moved: list[str] = []
        try:
            for rel in rels:
                path = base / rel
                if not path.is_relative_to(base) or not path.exists():
                    continue
                dest = target / rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(path), str(dest))
                moved.append(rel)
            if not moved:
                return
            atomic_json(
                target / "removed.json",
                {
                    "card_id": card_id,
                    "sha256": sha,
                    "original_name": image.get("original_name", ""),
                    "removed_at": now_iso(),
                    "files": moved,
                },
            )
        except Exception as exc:
            log.warning(
                "Failed to move image to the trash: %s/%s %s", card_id, sha, exc
            )

    def mark_stale(self, card_id: str) -> None:
        """Flag a card as needing another LLM pass.

        Cards without entries keep their current status, because nothing has
        been extracted yet.

        Args:
            card_id: Card to mark.
        """
        with self.lock(card_id):
            meta = self.get(card_id)
            if meta.get("entries"):
                meta["status"] = STATUS_STALE
                self.save(meta)

    def delete_card(self, card_id: str) -> None:
        """Move a whole card directory into the trash and drop its index rows.

        Args:
            card_id: Card to delete.

        Raises:
            CardNotFound: If the card does not exist.
        """
        with self.lock(card_id):
            base = self.card_dir(card_id)
            meta = self.get(card_id)
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
            target = self.trash_dir / f"{card_id}_{stamp}"
            if base.exists():
                shutil.move(str(base), str(target))
            with self._lock:
                self._drop_cached_card_locked(card_id)
                self._card_locks.pop(card_id, None)
            for image in meta.get("images", []):
                self._unregister(image["sha256"])

    # ------------------------------------------------------------ 读取辅助
    def image_path(self, meta: dict, image: dict) -> Path:
        """Return the absolute path of an original image.

        Args:
            meta: Metadata of the owning card.
            image: Image entry from the metadata.

        Returns:
            The image path.

        Raises:
            CardError: If the recorded path escapes the card directory.
        """
        base = self.card_dir(meta["id"])
        path = base / image["file"]
        if not path.is_relative_to(base):
            raise CardError(messages.IMAGE_PATH_ESCAPE)
        return path

    def thumb_path(self, card_id: str, sha: str) -> Path:
        """Return the thumbnail path, generating it on first access.

        Args:
            card_id: Card owning the image.
            sha: Digest of the image.

        Returns:
            Path to the JPEG thumbnail.

        Raises:
            CardNotFound: If the card or the image does not exist.
        """
        base = self.card_dir(card_id)
        path = base / "thumbs" / f"{sha}.jpg"
        if not path.exists():
            meta = self.get(card_id)
            image = next(
                (i for i in meta["images"] if i["sha256"] == sha), None
            )
            if image is None:
                raise CardNotFound(messages.IMAGE_NOT_FOUND)
            src = self.image_path(meta, image)
            with Image.open(src) as im:
                im = ImageOps.exif_transpose(im).convert("RGB")
                im.thumbnail((config.THUMB_MAX_SIDE, config.THUMB_MAX_SIDE))
                path.parent.mkdir(parents=True, exist_ok=True)
                im.save(path, "JPEG", quality=82)
        return path

    def ocr_path(self, meta: dict, image: dict) -> Path:
        """Return the JSON path holding the OCR record of one image.

        Args:
            meta: Metadata of the owning card.
            image: Image entry from the metadata.

        Returns:
            Path to `ocr/<sha>.json`, whether or not it exists.
        """
        return self.card_dir(meta["id"]) / "ocr" / f"{image['sha256']}.json"

    def load_ocr(self, meta: dict, image: dict) -> dict | None:
        """Load the stored OCR record of one image.

        Args:
            meta: Metadata of the owning card.
            image: Image entry from the metadata.

        Returns:
            The decoded record, or `None` when missing or unreadable.
        """
        path = self.ocr_path(meta, image)
        if not path.exists():
            return None
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else None
        except Exception:
            return None

    def save_ocr(self, meta: dict, image: dict, data: dict) -> None:
        """Write the OCR record of one image atomically.

        Args:
            meta: Metadata of the owning card.
            image: Image entry from the metadata.
            data: Record with OCR lines, QR codes and preprocessing details.
        """
        atomic_json(self.ocr_path(meta, image), data)

    def combined_text_path(self, card_id: str) -> Path:
        """Return the path of the merged text file of a card.

        Args:
            card_id: Card owning the text.

        Returns:
            Path to `ocr/combined.txt`.
        """
        return self.card_dir(card_id) / "ocr" / "combined.txt"

    def save_combined_text(self, card_id: str, text: str) -> None:
        """Write the merged OCR text of a card atomically.

        Args:
            card_id: Card owning the text.
            text: Text to store.
        """
        atomic_write(self.combined_text_path(card_id), text.encode("utf-8"))

    def load_combined_text(self, card_id: str) -> str:
        """Read the merged OCR text of a card.

        Args:
            card_id: Card owning the text.

        Returns:
            The stored text, or an empty string when the file is missing.
        """
        path = self.combined_text_path(card_id)
        return path.read_text(encoding="utf-8") if path.exists() else ""

    def save_result(self, card_id: str, data: dict) -> None:
        """Write the raw LLM and merge result of a card.

        Args:
            card_id: Card owning the result.
            data: Debug payload with prompt metadata, rule and merged values.
        """
        atomic_json(self.card_dir(card_id) / "result.json", data)

    # ------------------------------------------------------------ 展示
    @staticmethod
    def public(meta: dict, detail: bool = False, viewer: str = "") -> dict:
        """Build the JSON payload returned by the HTTP API.

        Args:
            meta: Card metadata.
            detail: Include entries, LLM metadata and clean QR links.
            viewer: Login name of the requesting user. When set, the legacy
                `wechat_contact` key mirrors that user's own mark so older
                clients keep showing the right value.

        Returns:
            A payload without internal paths, safe to send to the browser.
        """
        images = []
        for img in meta.get("images", []):
            images.append(
                {
                    "sha256": img["sha256"],
                    "original_name": img.get("original_name", ""),
                    "ocr_status": img.get("ocr_status", "pending"),
                    "ocr_mean": img.get("ocr_mean", 0.0),
                    "width": img.get("width", 0),
                    "height": img.get("height", 0),
                    "thumb_url": (
                        f"/api/cards/{meta['id']}/thumb/{img['sha256']}"
                    ),
                    "image_url": (
                        f"/api/cards/{meta['id']}/image/{img['sha256']}"
                    ),
                }
            )
        entries = meta.get("entries", [])
        reasons = review.card_review_reasons(meta)
        my_mark = marks.user_mark(meta, viewer)
        out = {
            "id": meta["id"],
            "status": meta.get("status", ""),
            "status_label": config.CARD_STATUS_LABELS.get(
                meta.get("status", ""), meta.get("status", "")
            ),
            "created_at": meta.get("created_at", ""),
            "updated_at": meta.get("updated_at", ""),
            "created_by": meta.get("created_by", ""),
            "label": meta.get("label", ""),
            "wechat_contact": (
                my_mark
                if viewer
                else config.relationship_value(meta, "wechat_contact")
            ),
            "my_wechat_contact": my_mark,
            "wechat_mark_summary": marks.mark_summary(meta),
            "nature": config.relationship_value(meta, "nature"),
            "cooperator": str(meta.get(config.COOPERATOR_FIELD) or ""),
            "image_count": len(images),
            "images": images,
            "entries_count": len(entries),
            "reviewed": bool(meta.get("reviewed")),
            "reviewer": meta.get("reviewer", ""),
            "reviewed_at": meta.get("reviewed_at", ""),
            "needs_review": review.card_needs_review(meta),
            "review_reasons": reasons,
            "errors": meta.get("errors", []),
        }
        if detail:
            # 老数据里的二维码还带着“个人微信/企业微信”前缀，展示前统一去掉
            out["entries"] = []
            for entry in entries:
                item = dict(entry)
                if item.get("qr_wx"):
                    item["qr_wx"] = clean_qr_wx(item["qr_wx"])
                item["needs_review"] = review.entry_needs_review(meta, entry)
                item["review_reasons"] = review.entry_review_reasons(
                    meta, entry
                )
                out["entries"].append(item)
            out["llm"] = meta.get("llm")
        else:
            out["entries"] = [
                {
                    "entry_index": e.get("entry_index", ""),
                    "name": e.get("name", ""),
                    "company": e.get("company", ""),
                    "main_business": e.get("main_business", ""),
                    "mobile": e.get("mobile", ""),
                    "wechat": e.get("wechat", ""),
                    "has_qr": bool(clean_qr_wx(e.get("qr_wx", ""))),
                }
                for e in entries
            ]
        return out
