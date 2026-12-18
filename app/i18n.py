"""Localization: JSON catalogues, fallback to English, locale-aware formatting."""
from __future__ import annotations

import json
import logging
from datetime import datetime
from pathlib import Path

from app.paths import resource_dir

log = logging.getLogger(__name__)
LANGS = ("uk", "en", "pl")
FALLBACK = "en"


def _load(directory: Path, lang: str) -> dict[str, str]:
    try:
        data = json.loads((directory / f"{lang}.json").read_text(encoding="utf-8"))
        return {str(k): str(v) for k, v in data.items()}
    except (OSError, ValueError):
        log.warning("Cannot load translation %s", lang)
        return {}


class Translator:
    """Looks up keys in the selected language, then English, then returns the key itself."""

    def __init__(self, lang: str = "uk", directory: Path | None = None) -> None:
        self.directory = directory or resource_dir() / "translations"
        self.lang = lang if lang in LANGS else FALLBACK
        self._fallback = _load(self.directory, FALLBACK)
        self._cur = self._fallback if self.lang == FALLBACK else _load(self.directory, self.lang)

    def t(self, key: str, **kwargs: object) -> str:
        text = self._cur.get(key) or self._fallback.get(key) or key
        try:
            return text.format(**kwargs)
        except (KeyError, IndexError, ValueError):
            return text

    def number(self, value: float, decimals: int = 1) -> str:
        s = f"{value:,.{decimals}f}"
        if self.lang == "en":
            return s
        return s.replace(",", "\u00a0").replace(".", ",")

    def date(self, dt: datetime) -> str:
        return dt.strftime("%m/%d/%Y %H:%M") if self.lang == "en" else dt.strftime("%d.%m.%Y %H:%M")
