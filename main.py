"""Entry point: ``python main.py`` starts the WebUI by default."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from src.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
