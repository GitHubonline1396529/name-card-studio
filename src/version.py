"""Read the application version from the project metadata."""

from __future__ import annotations

import tomllib
from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as package_version
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
PYPROJECT_PATH = PROJECT_ROOT / "pyproject.toml"
PACKAGE_NAME = "name-card-studio"


def get_version() -> str:
    """Return the version declared in `pyproject.toml`.

    The source tree is the primary source. When the project is installed
    without `pyproject.toml`, fall back to package metadata, then to a safe
    placeholder so a broken deployment can still start.

    Returns:
        PEP 440 version string.
    """
    try:
        with PYPROJECT_PATH.open("rb") as handle:
            data = tomllib.load(handle)
        return str(data["project"]["version"])
    except (OSError, KeyError, tomllib.TOMLDecodeError):
        return _installed_version()


def _installed_version() -> str:
    """Return the installed package version, or a safe fallback."""
    try:
        return package_version(PACKAGE_NAME)
    except PackageNotFoundError:
        return "0.0.0+unknown"
