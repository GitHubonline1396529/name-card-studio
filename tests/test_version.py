"""Tests for the application version helper."""

from __future__ import annotations

import tomllib
from pathlib import Path

from src.version import get_version


def test_get_version_matches_pyproject() -> None:
    """Return the version declared in the project metadata."""
    path = Path(__file__).resolve().parent.parent / "pyproject.toml"
    data = tomllib.loads(path.read_text(encoding="utf-8"))

    assert get_version() == data["project"]["version"]
