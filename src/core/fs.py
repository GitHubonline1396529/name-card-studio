"""Filesystem helpers shared by the card store and exporters."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

_DRIVE_PATH = re.compile(r"[A-Za-z]:[\\/][^\s\"'<>|]+")
_UNIX_HOME = re.compile(
    r"(?<![\w:/])/(?:home|Users|opt|srv|var|usr)/[^\s\"'<>|]+"
)


def sha256_bytes(data: bytes) -> str:
    """Return the hexadecimal SHA-256 digest of `data`."""
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    """Return the hexadecimal SHA-256 digest of a file."""
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def atomic_write(path: Path, data: bytes) -> None:
    """Write `data` to `path` through a temporary file and atomic replace."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(data)
    tmp.replace(path)


def atomic_json(path: Path, data: dict) -> None:
    """Write `data` as UTF-8 JSON using an atomic replace."""
    atomic_write(
        path,
        json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8"),
    )


def display_path(path: str | Path, root: Path | None = None) -> str:
    """Return a path safe to show in the WebUI or an HTTP response.

    Deployment details such as drive letters and home directories are not
    part of the product, so paths inside the project become relative and
    paths outside it keep at most one parent directory.

    Args:
        path: Raw path, possibly absolute and outside the project.
        root: Project root; the repository root is used when omitted.

    Returns:
        A forward-slash relative path, a `…/parent/name` form, or the
        basename alone. Empty input returns an empty string.
    """
    text = str(path or "").strip()
    if not text:
        return ""
    item = Path(text).expanduser()
    if root is None:
        from .. import config

        root = config.BASE_DIR
    if not item.is_absolute():
        item = Path(root) / item
    try:
        return item.resolve().relative_to(Path(root).resolve()).as_posix()
    except (OSError, ValueError):
        parent = item.parent.name
        if parent and parent not in {".", "..", "/", "\\"}:
            return f"…/{parent}/{item.name}"
        return item.name


def redact_text(text: str, root: Path | None = None) -> str:
    """Remove absolute filesystem paths from log or error text.

    Args:
        text: Log tail or error message that may contain local paths.
        root: Project root; the repository root is used when omitted.

    Returns:
        Text with the project root replaced by `<项目>` and other absolute
        paths reduced to their file name.
    """
    if not text:
        return ""
    if root is None:
        from .. import config

        root = config.BASE_DIR
    base = str(root)
    for candidate in {base, base.replace("\\", "/")}:
        text = text.replace(candidate, "<项目>")
    text = _DRIVE_PATH.sub(lambda match: Path(match.group()).name, text)
    return _UNIX_HOME.sub(lambda match: Path(match.group()).name, text)
