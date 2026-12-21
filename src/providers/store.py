"""YAML-backed provider store with atomic, comment-preserving writes."""

from __future__ import annotations

import contextlib
import logging
import os
import threading
from pathlib import Path
from typing import Any

from ruamel.yaml import YAML

from .. import config, messages
from ..core.fs import display_path, redact_text
from .models import (
    ProviderNotFound,
    ProviderRecord,
    ProviderSecretError,
    ProviderValidationError,
    fingerprint_key,
    normalize_base_url,
    normalize_model_path,
    slugify,
)
from .secrets import SecretBox, key_hint

log = logging.getLogger(__name__)

_LOCK = threading.RLock()

KNOWN_KEYS = {
    "id",
    "name",
    "type",
    "enabled",
    "base_url",
    "api_key",
    "api_key_enc",
    "key_hint",
    "key_fingerprint",
    "model",
    "concurrency",
    "timeout",
    "max_retries",
    "min_interval",
    "max_tokens",
    "json_schema",
    "extra_body",
    "exe",
    "model_path",
    "host",
    "port",
    "ctx",
    "threads",
    "ngl",
    "autostart",
    "start_on_boot",
    "stop_on_exit",
    "start_timeout",
    "extra_args",
}

DEFAULT_PROVIDERS: list[dict[str, Any]] = [
    {
        "id": "local",
        "name": "本地 llama.cpp",
        "type": "llama_cpp",
        "enabled": False,
        "exe": "llama-server",
        "model_path": "",
        "host": "127.0.0.1",
        "port": 18080,
        "ctx": 4096,
        "threads": 8,
        "ngl": 99,
        "autostart": True,
        "start_on_boot": False,
        "stop_on_exit": True,
        "start_timeout": 180,
        "extra_args": [],
        "model": "",
        "concurrency": 1,
        "timeout": 300,
        "max_retries": 1,
        "min_interval": 0,
        "max_tokens": 300,
        "json_schema": True,
    }
]


class ProviderConfigError(RuntimeError):
    """Raised when `providers.yaml` cannot be read or validated."""


def _yaml() -> YAML:
    yaml = YAML(typ="rt")
    yaml.version = (1, 2)
    yaml.preserve_quotes = True
    yaml.width = 1000
    yaml.allow_duplicate_keys = False
    yaml.indent(mapping=2, sequence=4, offset=2)
    return yaml


class ProviderStore:
    """Read and write `config/providers.yaml`.

    Attributes:
        path: Runtime YAML path.
        default_path: Tracked default file copied on first use.
        secret_box: Encryption helper used for API keys.
    """

    def __init__(
        self,
        path: Path | None = None,
        *,
        default_path: Path | None = None,
        secret_box: SecretBox | None = None,
    ):
        """Create a store around one YAML file.

        Args:
            path: Runtime config path; defaults to `config.PROVIDERS_PATH`.
            default_path: Default config copied when the file is missing.
            secret_box: Encryption helper; defaults to a user-bound box.
        """
        self.path = path or config.PROVIDERS_PATH
        self.default_path = default_path or config.PROVIDERS_DEFAULT_PATH
        self.secret_box = secret_box or SecretBox()
        self._doc: Any = None

    def ensure_exists(self) -> None:
        """Create the runtime file from the tracked default when missing."""
        if self.path.exists():
            return
        with _LOCK:
            if self.path.exists():
                return
            self.path.parent.mkdir(parents=True, exist_ok=True)
            if self.default_path.exists():
                text = self.default_path.read_text(encoding="utf-8")
                tmp = self.path.with_suffix(".tmp")
                tmp.write_text(text, encoding="utf-8")
                os.replace(tmp, self.path)
                return
            doc = {"version": 1, "providers": DEFAULT_PROVIDERS}
            yaml = _yaml()
            tmp = self.path.with_suffix(".tmp")
            with tmp.open("w", encoding="utf-8") as handle:
                yaml.dump(doc, handle)
            os.replace(tmp, self.path)

    def _read_doc(self) -> Any:
        self.ensure_exists()
        try:
            with self.path.open("r", encoding="utf-8") as handle:
                doc = _yaml().load(handle)
        except Exception as exc:
            raise ProviderConfigError(
                messages.PROVIDER_CONFIG_READ_FAILED.format(
                    path=display_path(self.path), error=redact_text(str(exc))
                )
            ) from exc
        if doc is None:
            doc = {"version": 1, "providers": []}
        if not isinstance(doc, dict):
            raise ProviderConfigError(
                messages.PROVIDER_CONFIG_TOP_LEVEL.format(
                    path=display_path(self.path)
                )
            )
        providers = doc.get("providers")
        if providers is None:
            doc["providers"] = []
        elif not isinstance(providers, list):
            raise ProviderConfigError(
                messages.PROVIDER_LIST_INVALID.format(
                    path=display_path(self.path)
                )
            )
        return doc

    def load(self) -> list[ProviderRecord]:
        """Return every provider in priority order."""
        with _LOCK:
            self._doc = self._read_doc()
            records: list[ProviderRecord] = []
            seen: set[str] = set()
            for index, item in enumerate(self._doc["providers"]):
                try:
                    record = ProviderRecord.from_mapping(
                        item, default_id=f"provider-{index + 1}"
                    )
                except ProviderValidationError as exc:
                    raise ProviderConfigError(
                        messages.PROVIDER_ENTRY_INVALID.format(
                            index=index + 1, error=exc
                        )
                    ) from exc
                if record.id in seen:
                    raise ProviderConfigError(
                        messages.PROVIDER_ID_DUPLICATE.format(id=record.id)
                    )
                seen.add(record.id)
                records.append(record)
            return records

    def records(self) -> list[ProviderRecord]:
        """Return the cached records, loading them when needed."""
        return self.load()

    def get(self, provider_id: str) -> ProviderRecord:
        """Return one provider by ID.

        Raises:
            ProviderNotFound: If the ID is unknown.
        """
        for record in self.load():
            if record.id == provider_id:
                return record
        raise ProviderNotFound(provider_id)

    def find(self, text: str) -> ProviderRecord | None:
        """Find a provider by ID or case-insensitive display name."""
        needle = text.strip().lower()
        if not needle:
            return None
        records = self.load()
        for record in records:
            if record.id.lower() == needle:
                return record
        for record in records:
            if record.name.lower() == needle:
                return record
        return None

    def public_list(self) -> list[dict[str, Any]]:
        """Return WebUI-safe provider payloads in priority order."""
        return [
            {**record.public(), "order": index + 1}
            for index, record in enumerate(self.load())
        ]

    def _unique_id(self, name: str, records: list[ProviderRecord]) -> str:
        base = slugify(name) or "provider"
        used = {record.id for record in records}
        if base not in used:
            return base
        index = 2
        while f"{base}-{index}" in used:
            index += 1
        return f"{base}-{index}"

    def _assert_unique(
        self,
        records: list[ProviderRecord],
        record: ProviderRecord,
        *,
        skip_id: str = "",
    ) -> None:
        """Reject names and configurations that would be indistinguishable.

        A name must always be unique because users rely on it to tell
        providers apart. A cloud entry counts as a duplicate only when the
        base URL, model and API key all match; a local entry only when the
        listening address and model file match.

        Args:
            records: Existing providers, including the old version of the
                record being replaced.
            record: Candidate provider.
            skip_id: ID to ignore, used by updates.

        Raises:
            ProviderValidationError: If a conflicting provider exists.
        """
        for other in records:
            if other.id == skip_id:
                continue
            if other.name.casefold() == record.name.casefold():
                raise ProviderValidationError(
                    messages.PROVIDER_NAME_DUPLICATE.format(name=other.name)
                )
        for other in records:
            if other.id == skip_id or other.type != record.type:
                continue
            if record.is_local:
                same_endpoint = (
                    other.host.casefold() == record.host.casefold()
                    and other.port == record.port
                )
                same_model = normalize_model_path(
                    other.model_path
                ) == normalize_model_path(record.model_path)
                if same_endpoint and same_model:
                    raise ProviderValidationError(
                        messages.PROVIDER_LOCAL_DUPLICATE.format(
                            name=other.name
                        )
                    )
                continue
            if normalize_base_url(other.base_url) != normalize_base_url(
                record.base_url
            ):
                continue
            if other.model.strip() != record.model.strip():
                continue
            left = other.resolved_fingerprint(self.secret_box)
            right = record.resolved_fingerprint(self.secret_box)
            if left != right:
                continue
            raise ProviderValidationError(
                messages.PROVIDER_ENDPOINT_DUPLICATE.format(name=other.name)
            )

    def add(self, payload: dict[str, Any]) -> ProviderRecord:
        """Append a new provider.

        Args:
            payload: Mapping with at least a name and type.

        Returns:
            The stored provider.

        Raises:
            ProviderValidationError: If the entry is invalid or duplicates
                an existing name or configuration.
        """
        with _LOCK:
            records = self.load()
            name = str(payload.get("name", "")).strip()
            raw_id = str(payload.get("id", "")).strip()
            if raw_id:
                provider_id = slugify(raw_id)
                if not provider_id:
                    raise ProviderValidationError(messages.PROVIDER_ID_INVALID)
                if any(record.id == provider_id for record in records):
                    raise ProviderValidationError(
                        messages.PROVIDER_ID_EXISTS.format(id=provider_id)
                    )
            else:
                provider_id = self._unique_id(name, records)
            data = dict(payload)
            data["id"] = provider_id
            record = ProviderRecord.from_mapping(data)
            self._assert_unique(records, record)
            self._write_records([*records, record])
            return record

    def update(
        self, provider_id: str, payload: dict[str, Any]
    ) -> ProviderRecord:
        """Replace the editable fields of one provider.

        Args:
            provider_id: Stable provider ID.
            payload: New fields; omitted fields keep their old value.

        Returns:
            The updated provider.

        Raises:
            ProviderNotFound: If the ID is unknown.
            ProviderValidationError: If the result is invalid or duplicates
                another provider.
        """
        with _LOCK:
            records = self.load()
            for index, current in enumerate(records):
                if current.id != provider_id:
                    continue
                data = current.to_mapping()
                for key, value in payload.items():
                    if key in KNOWN_KEYS:
                        data[key] = value
                data["id"] = provider_id
                updated = ProviderRecord.from_mapping(data)
                self._assert_unique(records, updated, skip_id=provider_id)
                next_records = list(records)
                next_records[index] = updated
                self._write_records(next_records)
                return updated
            raise ProviderNotFound(provider_id)

    def delete(self, provider_id: str) -> None:
        """Remove one provider.

        Raises:
            ProviderNotFound: If the ID is unknown.
        """
        with _LOCK:
            records = self.load()
            next_records = [
                record for record in records if record.id != provider_id
            ]
            if len(next_records) == len(records):
                raise ProviderNotFound(provider_id)
            self._write_records(next_records)

    def reorder(self, ids: list[str]) -> list[ProviderRecord]:
        """Persist a new priority order.

        Args:
            ids: Every provider ID exactly once, highest priority first.

        Returns:
            The reordered records.

        Raises:
            ProviderValidationError: If the ID set does not match.
        """
        with _LOCK:
            records = self.load()
            by_id = {record.id: record for record in records}
            if len(ids) != len(records) or set(ids) != set(by_id):
                raise ProviderValidationError(messages.PROVIDER_ORDER_INVALID)
            ordered = [by_id[provider_id] for provider_id in ids]
            self._write_records(ordered)
            return ordered

    def encrypt_key(self, provider_id: str) -> ProviderRecord:
        """Encrypt a stored plaintext API key.

        Args:
            provider_id: Provider whose key should be encrypted.

        Returns:
            The updated provider with no plaintext key.

        Raises:
            ProviderNotFound: If the ID is unknown.
            ProviderValidationError: If there is no plaintext key or
                encryption is unavailable.
        """
        with _LOCK:
            records = self.load()
            for index, current in enumerate(records):
                if current.id != provider_id:
                    continue
                if not current.api_key:
                    raise ProviderValidationError(messages.PROVIDER_KEY_MISSING)
                token = self.secret_box.encrypt(current.api_key)
                data = current.to_mapping()
                data["api_key"] = ""
                data["api_key_enc"] = token
                data["key_hint"] = key_hint(current.api_key)
                data["key_fingerprint"] = fingerprint_key(current.api_key)
                updated = ProviderRecord.from_mapping(data)
                next_records = list(records)
                next_records[index] = updated
                self._write_records(next_records)
                return updated
            raise ProviderNotFound(provider_id)

    def set_key(
        self,
        provider_id: str,
        plaintext: str,
        *,
        encrypt: bool = True,
    ) -> ProviderRecord:
        """Replace the API key of one provider immediately.

        Args:
            provider_id: Provider ID.
            plaintext: Plain API key entered by the user.
            encrypt: Encrypt with the master key when true.

        Returns:
            The updated provider with no plaintext key when encrypted.

        Raises:
            ProviderNotFound: If the ID is unknown.
            ProviderValidationError: If the key is empty or the change
                creates a duplicate configuration.
        """
        text = plaintext.strip()
        if not text:
            raise ProviderValidationError(messages.PROVIDER_KEY_EMPTY)
        with _LOCK:
            records = self.load()
            for index, current in enumerate(records):
                if current.id != provider_id:
                    continue
                data = current.to_mapping()
                data["key_hint"] = key_hint(text)
                data["key_fingerprint"] = fingerprint_key(text)
                if encrypt:
                    data["api_key"] = ""
                    data["api_key_enc"] = self.secret_box.encrypt(text)
                else:
                    data["api_key"] = text
                    data["api_key_enc"] = ""
                updated = ProviderRecord.from_mapping(data)
                self._assert_unique(records, updated, skip_id=provider_id)
                next_records = list(records)
                next_records[index] = updated
                self._write_records(next_records)
                return updated
            raise ProviderNotFound(provider_id)

    def clear_key(self, provider_id: str) -> ProviderRecord:
        """Remove the stored API key from one provider.

        Args:
            provider_id: Provider ID.

        Returns:
            The updated provider without any key material.

        Raises:
            ProviderNotFound: If the ID is unknown.
            ProviderValidationError: If removing the key would duplicate
                another provider.
        """
        with _LOCK:
            records = self.load()
            for index, current in enumerate(records):
                if current.id != provider_id:
                    continue
                data = current.to_mapping()
                data["api_key"] = ""
                data["api_key_enc"] = ""
                data["key_hint"] = ""
                data["key_fingerprint"] = ""
                updated = ProviderRecord.from_mapping(data)
                self._assert_unique(records, updated, skip_id=provider_id)
                next_records = list(records)
                next_records[index] = updated
                self._write_records(next_records)
                return updated
            raise ProviderNotFound(provider_id)

    def _write_records(self, records: list[ProviderRecord]) -> None:
        for record in records:
            if record.key_fingerprint:
                continue
            try:
                key = record.resolved_api_key(self.secret_box)
            except ProviderSecretError:
                continue
            if key:
                record.key_fingerprint = fingerprint_key(key)
        doc = self._doc if isinstance(self._doc, dict) else self._read_doc()
        old_items = {
            str(item.get("id")): item
            for item in doc.get("providers", [])
            if isinstance(item, dict)
        }
        new_items = []
        for record in records:
            mapping = record.to_mapping()
            existing = old_items.get(record.id)
            if isinstance(existing, dict):
                for key in list(existing):
                    if key in KNOWN_KEYS and key not in mapping:
                        del existing[key]
                existing.update(mapping)
                new_items.append(existing)
            else:
                new_items.append(mapping)
        doc["providers"] = new_items
        doc.setdefault("version", 1)
        self._doc = doc
        self._atomic_dump(doc)

    def _atomic_dump(self, doc: Any) -> None:
        yaml = _yaml()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        try:
            with tmp.open("w", encoding="utf-8") as handle:
                yaml.dump(doc, handle)
            os.replace(tmp, self.path)
        except Exception as exc:
            raise ProviderConfigError(
                messages.PROVIDER_CONFIG_SAVE_FAILED.format(
                    error=redact_text(str(exc))
                )
            ) from exc
        finally:
            if tmp.exists():
                with contextlib.suppress(OSError):
                    tmp.unlink()

    def to_llm_config(self, provider_id: str):
        """Build the runtime config for one provider."""
        return self.get(provider_id).to_llm_config(self.secret_box)
