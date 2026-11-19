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

SECTIONS = ("web", "prompts", "extraction", "auth")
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
        A nested mapping with `web`, `prompts`, `extraction` and `auth`.
        Values missing from `config/app.yaml` fall back to the tracked
        default and finally to the dataclass defaults.
    """
    app = config.load_app_config()
    return {
        "web": {
            "host": app.web.host,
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
        if "host" in web:
            merged["web"]["host"] = _text(
                web["host"], messages.SETTINGS_HOST_INVALID
            )
        if "port" in web:
            merged["web"]["port"] = _integer(
                web["port"], messages.SETTINGS_PORT_INVALID, 1, 65535
            )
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
    return merged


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
    config.WEB_HOST = config.APP_CONFIG.web.host
    config.WEB_PORT = config.APP_CONFIG.web.port
    config.WEB_AUTO_OPEN = config.APP_CONFIG.web.auto_open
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
    for section in SECTIONS:
        node = data.get(section)
        if not isinstance(node, dict):
            node = {}
            data[section] = node
        for key, value in merged[section].items():
            node[key] = value
    try:
        _write(path, data)
    except Exception as exc:
        raise CardError(
            messages.SETTINGS_SAVE_FAILED.format(error=exc)
        ) from exc
    _refresh_runtime()
    return load_settings()
