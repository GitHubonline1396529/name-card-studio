"""Build identifier for versioned frontend assets.

Pages reference `/static/<build>/...` instead of the plain `/static/...`
path. The identifier is derived from the web assets themselves, so after a
frontend change the browser requests new URLs and can never mix modules from
two different versions, even when an old copy is still cached on a phone.
"""

from __future__ import annotations

import hashlib

from .. import config

WEB_DIR = config.BASE_DIR / "web"
_ASSET_SUFFIXES = frozenset({".css", ".html", ".js", ".png", ".svg"})


def build_id() -> str:
    """Return a short identifier for the current frontend files.

    Returns:
        Ten hexadecimal characters derived from the relative path, size and
        modification time of every frontend asset.
    """
    digest = hashlib.sha1()
    if WEB_DIR.exists():
        for path in sorted(WEB_DIR.rglob("*")):
            if not path.is_file() or path.suffix.lower() not in _ASSET_SUFFIXES:
                continue
            stat = path.stat()
            relative = path.relative_to(WEB_DIR).as_posix()
            digest.update(
                f"{relative}:{stat.st_size}:{stat.st_mtime_ns};".encode()
            )
    return digest.hexdigest()[:10]


def static_prefix() -> str:
    """Return the URL prefix that serves the current frontend build.

    Returns:
        A path such as `/static/1a2b3c4d5e`.
    """
    return f"/static/{build_id()}"
