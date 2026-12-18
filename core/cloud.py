"""Cloud-ready catalogue access: optional, HTTPS-only, schema-validated, cached, offline-safe.
Only a local provider exists today; see CLOUD_API.md for the contract a real backend must follow."""
from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Any, Protocol

import requests

from core.database import Database

MAX_BYTES = 1_000_000
_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9.\-_+]{1,127}$")
CATEGORIES = {"Browsers", "Communication", "Gaming", "Multimedia", "Productivity", "Archives",
              "Hardware monitoring", "Development", "Security", "Utilities"}


class CatalogError(ValueError):
    """Invalid catalogue data."""


def validate_catalog(data: object) -> list[dict[str, str]]:
    """Accept only {'version':1,'apps':[{'id','name','category','publisher'}]} with official winget ids."""
    if not isinstance(data, dict) or data.get("version") != 1 or not isinstance(data.get("apps"), list):
        raise CatalogError("Bad catalogue structure")
    apps: list[dict[str, str]] = []
    for a in data["apps"][:500]:
        if not isinstance(a, dict) or set(a) != {"id", "name", "category", "publisher"}:
            raise CatalogError("Bad app entry")
        if not all(isinstance(v, str) for v in a.values()) or not _ID.match(a["id"]) or a["category"] not in CATEGORIES:
            raise CatalogError(f"Invalid app: {a.get('id')}")
        apps.append(dict(a))
    return apps


class Provider(Protocol):
    def software_catalog(self) -> list[dict[str, str]]: ...


class LocalProvider:
    def __init__(self, path: Path) -> None:
        self.path = path

    def software_catalog(self) -> list[dict[str, str]]:
        return validate_catalog(json.loads(self.path.read_text(encoding="utf-8")))


class HttpsProvider:
    """Fetches a catalogue from a user-configured HTTPS URL (nothing is hard-coded)."""

    def __init__(self, url: str, min_interval_s: float = 60.0) -> None:
        if not url.lower().startswith("https://"):
            raise CatalogError("Only HTTPS endpoints are allowed")
        self.url, self.min_interval, self._last = url, min_interval_s, 0.0

    def software_catalog(self) -> list[dict[str, str]]:
        if time.monotonic() - self._last < self.min_interval and self._last:
            raise CatalogError("Rate limited")
        self._last = time.monotonic()
        r = requests.get(self.url, timeout=10, stream=True)
        r.raise_for_status()
        body = r.raw.read(MAX_BYTES + 1, decode_content=True)
        if len(body) > MAX_BYTES:
            raise CatalogError("Response too large")
        return validate_catalog(json.loads(body))


class CloudClient:
    """Remote → cache → local fallback; cloud can be disabled entirely."""

    def __init__(self, db: Database, local: Provider, remote: Provider | None = None, ttl_s: float = 86400) -> None:
        self.db, self.local, self.remote, self.ttl = db, local, remote, ttl_s

    def software_catalog(self) -> list[dict[str, Any]]:
        if self.remote:
            cached = self.db.cache_get("software_catalog")
            if cached:
                return list(cached)
            try:
                apps = self.remote.software_catalog()
                self.db.cache_put("software_catalog", apps, self.ttl)
                return apps
            except (CatalogError, requests.RequestException, ValueError):
                pass
        return self.local.software_catalog()
