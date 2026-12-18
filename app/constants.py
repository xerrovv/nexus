"""Application-wide constants."""
from __future__ import annotations

APP_NAME = "NEXUS"
APP_FULL_NAME = "NEXUS Windows Toolkit"
APP_VERSION = "0.3.0"

PALETTE: dict[str, str] = {
    "background": "#171B20",
    "secondary": "#20272D",
    "card": "#252D34",
    "accent": "#19C784",
    "text": "#F1F5F4",
    "muted": "#9BA8A5",
    "warning": "#F0B44D",
    "error": "#E45D65",
}

SUPPORTED_LANGUAGES: tuple[str, ...] = ("uk", "en", "pl")
DEFAULT_LANGUAGE = "uk"
