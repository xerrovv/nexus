"""Data/resource locations with portable-mode support."""
from __future__ import annotations

import os
import sys
from pathlib import Path

from app.constants import APP_NAME


def app_dir() -> Path:
    """Folder containing the EXE (frozen) or the project root (dev)."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def resource_dir() -> Path:
    """Bundled read-only resources (PyInstaller _MEIPASS aware)."""
    base = Path(getattr(sys, "_MEIPASS", app_dir()))
    return base / "resources"


def is_portable(argv: list[str] | None = None) -> bool:
    """Portable if launched with --portable or a 'portable.flag' file sits next to the app."""
    args = sys.argv if argv is None else argv
    return "--portable" in args or (app_dir() / "portable.flag").exists()


def data_dir(argv: list[str] | None = None) -> Path:
    """Per-user data directory, or ./data next to the app in portable mode."""
    override = os.environ.get("NEXUS_DATA_DIR")
    if override:
        root = Path(override)
    elif is_portable(argv):
        root = app_dir() / "data"
    else:
        base = os.environ.get("APPDATA")
        root = (Path(base) if base else Path.home() / ".config") / APP_NAME
    root.mkdir(parents=True, exist_ok=True)
    return root
