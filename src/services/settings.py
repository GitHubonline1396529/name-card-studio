"""Read and write `config/app.yaml` without losing comments.

The runtime file is edited with a ruamel round-trip loader so hand-written
comments, key order and unknown keys survive a WebUI save. Only the known
sections are validated; everything else is written back untouched.
"""

from __future__ import annotations

import os
import re
import tempfile
from pathlib import Path

from ruamel.yaml import YAML

from .. import config, messages
from ..core.errors import CardError

APP_SECTIONS = ("web", "prompts", "extraction", "auth", "upload")
NETWORK_KEYS = frozenset({"mode", "port"})
LANGUAGE_RE = re.compile(r"^[a-z0-9_-]+$")
COOKIE_RE = re.compile(r"^[A-Za-z0-9_.-]+$")


def _yaml() -> YAML:
    """Return a round-trip YAML parser configured for UTF-8 files."""
    yaml = YAML(typ="rt")
    yaml.version = (1, 2)
    yaml.preserve_quotes = True
    return yaml


def load_settings() -> dict[str, dict]:
    """Return the effective application settings.

    Returns:
        A nested mapping with `web`, `prompts`, `extraction`, `auth` and
        `upload`. Values missing from `config/app.yaml` fall back to the
        tracked default and finally to the dataclass defaults.
    """
    app = config.load_app_config()
    return {
        "web": {
            "mode": app.web.mode,
            "host": app.web.bind_host,
            "port": app.web.port,
            "auto_open": app.web.auto_open,
            "theme": app.web.theme,
        },
        "prompts": {"language": app.prompts.language},
        "extraction": {
            "preferred_language": app.extraction.preferred_language,
        },
        "auth": {
            "session_ttl_hours": app.auth.session_ttl_hours,
            "cookie_name": app.auth.cookie_name,
        },
        "upload": {
            "max_side": app.upload.max_side,
            "jpeg_quality": app.upload.jpeg_quality,
        },
    }


def _text(value, error: str, *, allow_empty: bool = False) -> str:
    """Return a stripped string or raise `CardError`."""
    if not isinstance(value, str):
        raise CardError(error)
    text = value.strip()
    if not text and not allow_empty:
        raise CardError(error)
    return text


def _flag(value, error: str) -> bool:
    """Return a boolean or raise `CardError`."""
    if not isinstance(value, bool):
        raise CardError(error)
    return value


def _integer(value, error: str, low: int, high: int) -> int:
    """Return a bounded integer or raise `CardError`."""
    if isinstance(value, bool) or not isinstance(value, int):
        raise CardError(error)
    if not low <= value <= high:
        raise CardError(error)
    return value


def _merge(current: dict[str, dict], updates: dict) -> dict[str, dict]:
    """Validate and merge a partial settings payload.

    Args:
        current: Effective settings returned by `load_settings`.
        updates: Request body; unknown sections and keys are ignored.

    Returns:
        A new settings mapping with the submitted values applied.

    Raises:
        CardError: If a known value is invalid.
    """
    merged = {section: dict(values) for section, values in current.items()}
    web = updates.get("web")
    if isinstance(web, dict):
        # Network keys are written through `save_network`; ignore them here so
        # an admin cannot bypass the `su`-only network check.
        if "auto_open" in web:
            merged["web"]["auto_open"] = _flag(
                web["auto_open"], messages.SETTINGS_BOOLEAN_INVALID
            )
        if "theme" in web:
            theme = _text(web["theme"], messages.SETTINGS_THEME_INVALID)
            if theme not in config.WEB_THEMES:
                raise CardError(messages.SETTINGS_THEME_INVALID)
            merged["web"]["theme"] = theme
    prompts = updates.get("prompts")
    if isinstance(prompts, dict) and "language" in prompts:
        language = _text(
            prompts["language"], messages.SETTINGS_LANGUAGE_INVALID
        ).lower()
        if not LANGUAGE_RE.fullmatch(language):
            raise CardError(messages.SETTINGS_LANGUAGE_INVALID)
        merged["prompts"]["language"] = language
    extraction = updates.get("extraction")
    if isinstance(extraction, dict) and "preferred_language" in extraction:
        preferred = _text(
            extraction["preferred_language"],
            messages.SETTINGS_LANGUAGE_INVALID,
            allow_empty=True,
        ).lower()
        if preferred and not LANGUAGE_RE.fullmatch(preferred):
            raise CardError(messages.SETTINGS_LANGUAGE_INVALID)
        merged["extraction"]["preferred_language"] = preferred
    auth = updates.get("auth")
    if isinstance(auth, dict):
        if "session_ttl_hours" in auth:
            merged["auth"]["session_ttl_hours"] = _integer(
                auth["session_ttl_hours"],
                messages.SETTINGS_SESSION_TTL_INVALID,
                1,
                720,
            )
        if "cookie_name" in auth:
            cookie = _text(
                auth["cookie_name"], messages.SETTINGS_COOKIE_NAME_INVALID
            )
            if not COOKIE_RE.fullmatch(cookie):
                raise CardError(messages.SETTINGS_COOKIE_NAME_INVALID)
            merged["auth"]["cookie_name"] = cookie
    upload = updates.get("upload")
    if isinstance(upload, dict):
        if "max_side" in upload:
            merged["upload"]["max_side"] = _integer(
                upload["max_side"],
                messages.SETTINGS_UPLOAD_MAX_SIDE_INVALID,
                0,
                6000,
            )
        if "jpeg_quality" in upload:
            merged["upload"]["jpeg_quality"] = _quality(upload["jpeg_quality"])
    return merged


def _quality(value) -> float:
    """Return a bounded JPEG quality value or raise `CardError`."""
    if isinstance(value, bool):
        raise CardError(messages.SETTINGS_UPLOAD_QUALITY_INVALID)
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise CardError(messages.SETTINGS_UPLOAD_QUALITY_INVALID) from exc
    if not 0.4 <= number <= 1.0:
        raise CardError(messages.SETTINGS_UPLOAD_QUALITY_INVALID)
    return round(number, 2)


def _write(path: Path, data) -> None:
    """Atomically write a YAML mapping, keeping the original formatting."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        "w",
        encoding="utf-8",
        dir=path.parent,
        prefix=f".{path.stem}-",
        suffix=".yaml.tmp",
        delete=False,
    ) as handle:
        temp = Path(handle.name)
        try:
            _yaml().dump(data, handle)
        except Exception:
            temp.unlink(missing_ok=True)
            raise
    try:
        os.replace(temp, path)
    except Exception:
        temp.unlink(missing_ok=True)
        raise


def _refresh_runtime() -> None:
    """Reload in-process constants that can change without a restart."""
    config.APP_CONFIG = config.load_app_config()
    config.WEB_MODE = config.APP_CONFIG.web.mode
    config.WEB_HOST = config.APP_CONFIG.web.bind_host
    config.WEB_PORT = config.APP_CONFIG.web.port
    config.WEB_AUTO_OPEN = config.APP_CONFIG.web.auto_open
    config.UPLOAD_MAX_SIDE = config.APP_CONFIG.upload.max_side
    config.UPLOAD_JPEG_QUALITY = config.APP_CONFIG.upload.jpeg_quality
    config.PROMPT_LANG = config.APP_CONFIG.prompts.language
    config.PREFERRED_LANGUAGE = config.APP_CONFIG.effective_language()


def save_settings(updates: dict) -> dict[str, dict]:
    """Apply a partial settings update and return the new values.

    Args:
        updates: Nested mapping with any subset of the known sections.

    Returns:
        The effective settings after the write.

    Raises:
        CardError: If a submitted value is invalid or the file cannot be
            written.
    """
    if not isinstance(updates, dict):
        raise CardError(messages.SETTINGS_BODY_INVALID)
    current = load_settings()
    merged = _merge(current, updates)

    path = config.APP_CONFIG_PATH
    if not path.exists():
        config.ensure_config_files()
    source = path if path.exists() else config.APP_CONFIG_DEFAULT_PATH
    yaml = _yaml()
    try:
        with source.open("r", encoding="utf-8") as handle:
            data = yaml.load(handle) or {}
    except Exception as exc:
        raise CardError(
            messages.SETTINGS_SAVE_FAILED.format(error=exc)
        ) from exc
    if not isinstance(data, dict):
        data = {}
    _apply(merged, data, skip_network=True)
    try:
        _write(path, data)
    except Exception as exc:
        raise CardError(
            messages.SETTINGS_SAVE_FAILED.format(error=exc)
        ) from exc
    _refresh_runtime()
    return load_settings()


def _apply(
    merged: dict[str, dict], data, *, skip_network: bool = False
) -> None:
    """Write merged values back into the round-trip YAML mapping.

    Args:
        merged: Validated settings returned by `_merge`.
        data: Round-trip YAML mapping loaded from `config/app.yaml`.
        skip_network: Leave `web.mode` and `web.port` untouched.
    """
    for section in APP_SECTIONS:
        node = data.get(section)
        if not isinstance(node, dict):
            node = {}
            data[section] = node
        for key, value in merged[section].items():
            if key == "host":
                continue
            if skip_network and section == "web" and key in NETWORK_KEYS:
                continue
            node[key] = value


def save_network(updates: dict) -> dict[str, dict]:
    """Apply a network-only settings update and return the new values.

    Args:
        updates: Mapping with `mode` and/or `port`.

    Returns:
        The effective settings after the write.

    Raises:
        CardError: If a submitted value is invalid.
    """
    if not isinstance(updates, dict):
        raise CardError(messages.SETTINGS_BODY_INVALID)
    current = load_settings()
    merged = {section: dict(values) for section, values in current.items()}
    web = (
        updates.get("web") if isinstance(updates.get("web"), dict) else updates
    )
    if "mode" in web:
        mode = _text(web["mode"], messages.SETTINGS_MODE_INVALID).lower()
        if mode not in config.WEB_MODES:
            raise CardError(messages.SETTINGS_MODE_INVALID)
        merged["web"]["mode"] = mode
    if "port" in web:
        merged["web"]["port"] = _integer(
            web["port"], messages.SETTINGS_PORT_INVALID, 1, 65535
        )
    merged["web"]["host"] = config.bind_host_for_mode(merged["web"]["mode"])

    path = config.APP_CONFIG_PATH
    if not path.exists():
        config.ensure_config_files()
    source = path if path.exists() else config.APP_CONFIG_DEFAULT_PATH
    yaml = _yaml()
    try:
        with source.open("r", encoding="utf-8") as handle:
            data = yaml.load(handle) or {}
    except Exception as exc:
        raise CardError(
            messages.SETTINGS_SAVE_FAILED.format(error=exc)
        ) from exc
    if not isinstance(data, dict):
        data = {}
    _apply(merged, data, skip_network=False)
    # Drop the legacy `host` key so the mode stays authoritative.
    web_node = data.get("web")
    if isinstance(web_node, dict):
        web_node.pop("host", None)
    try:
        _write(path, data)
    except Exception as exc:
        raise CardError(
            messages.SETTINGS_SAVE_FAILED.format(error=exc)
        ) from exc
    _refresh_runtime()
    return load_settings()
