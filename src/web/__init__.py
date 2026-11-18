"""FastAPI application package.

The factory lives in `src.web.app`. Importing this package must stay free of
side effects so tools and documentation builds can import it without touching
the card library on disk; the application object is created on first access.
"""

from __future__ import annotations

from typing import Any

__all__ = ["app", "create_app"]


def __getattr__(name: str) -> Any:
    """Resolve the application objects lazily.

    Args:
        name: Attribute requested from the package.

    Returns:
        The `create_app` factory or a lazily created application instance.

    Raises:
        AttributeError: If the attribute is not part of the public API.
    """
    if name == "create_app":
        from .app import create_app

        return create_app
    if name == "app":
        from .app import create_app

        instance = create_app()
        globals()["app"] = instance
        return instance
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
