"""NEXUS Update: release check, hash-verified download. Installation is manual (never auto-executed)."""
from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

import requests
from packaging.version import InvalidVersion, Version

API = "https://api.github.com/repos/{repo}/releases/latest"


def is_newer(current: str, tag: str) -> bool:
    try:
        return Version(tag.lstrip("vV")) > Version(current)
    except InvalidVersion:
        return False


def latest_release(repo: str) -> dict[str, Any]:
    if not repo or "/" not in repo or " " in repo:
        raise ValueError("Invalid repository")
    r = requests.get(API.format(repo=repo), timeout=10, headers={"Accept": "application/vnd.github+json"})
    r.raise_for_status()
    return dict(r.json())


def pick_asset(release: dict[str, Any], name: str = "NEXUS-Portable.zip") -> tuple[str, str | None]:
    """Return (download_url, expected_sha256_or_None) using the release's SHA256SUMS.txt asset if present."""
    assets = {a["name"]: a["browser_download_url"] for a in release.get("assets", [])}
    url = assets.get(name)
    if not url or not url.startswith("https://"):
        raise ValueError("Asset not found")
    sha = None
    if "SHA256SUMS.txt" in assets:
        for line in requests.get(assets["SHA256SUMS.txt"], timeout=10).text.splitlines():
            parts = line.split()
            if len(parts) == 2 and parts[1].lstrip("*") == name:
                sha = parts[0].lower()
    return url, sha


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def verify(path: Path, expected: str | None) -> bool:
    """False if no checksum is known — unverified updates are never accepted."""
    return bool(expected) and sha256_file(path) == expected.lower()


def download(url: str, dest: Path) -> Path:
    if not url.startswith("https://"):
        raise ValueError("HTTPS required")
    with requests.get(url, stream=True, timeout=30) as r:
        r.raise_for_status()
        with open(dest, "wb") as f:
            for chunk in r.iter_content(1 << 16):
                f.write(chunk)
    return dest
