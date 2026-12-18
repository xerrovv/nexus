"""Persistent user settings stored as JSON (no secrets are ever stored)."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, fields
from pathlib import Path

from app import paths
from app.constants import DEFAULT_LANGUAGE, SUPPORTED_LANGUAGES


def data_dir() -> Path:
    """Return the data directory (portable-aware)."""
    return paths.data_dir()


@dataclass
class Settings:
    """User-configurable options."""

    language: str = DEFAULT_LANGUAGE
    theme: str = "dark"
    check_updates: bool = True
    log_level: str = "INFO"
    cloud_enabled: bool = False
    update_repo: str = ""

    def validate(self) -> None:
        """Raise ValueError if any value is unsupported."""
        if self.language not in SUPPORTED_LANGUAGES:
            raise ValueError(f"Unsupported language: {self.language}")
        if self.log_level not in {"DEBUG", "INFO", "WARNING", "ERROR"}:
            raise ValueError(f"Unsupported log level: {self.log_level}")

    def save(self, path: Path | None = None) -> None:
        """Write settings to disk."""
        self.validate()
        target = path or data_dir() / "settings.json"
        target.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")

    @classmethod
    def load(cls, path: Path | None = None) -> Settings:
        """Load settings; fall back to defaults on missing or corrupt files."""
        source = path or data_dir() / "settings.json"
        try:
            raw = json.loads(source.read_text(encoding="utf-8"))
            known = {f.name for f in fields(cls)}
            settings = cls(**{k: v for k, v in raw.items() if k in known})
            settings.validate()
            return settings
        except (OSError, ValueError, TypeError):
            return cls()
