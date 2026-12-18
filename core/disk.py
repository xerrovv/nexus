"""Disk Center: detection, reliability counters, large/duplicate file discovery (read-only), optimization."""
from __future__ import annotations

import hashlib
import heapq
import os
import re
from collections import defaultdict
from pathlib import Path
from typing import Any

from core.powershell import ps_json


def classify(media: str, bus: str) -> str:
    if bus.lower() == "nvme":
        return "NVMe"
    return {"hdd": "HDD", "ssd": "SSD"}.get(media.lower(), "Unknown")


def physical_disks() -> list[dict[str, Any]]:
    rows = ps_json("Get-PhysicalDisk | Select-Object FriendlyName,Size,@{n='MediaType';e={[string]$_.MediaType}},"
                   "@{n='BusType';e={[string]$_.BusType}},@{n='Health';e={[string]$_.HealthStatus}},"
                   "@{n='Operational';e={[string]$_.OperationalStatus}}")
    for r in rows:
        r["Type"] = classify(str(r.get("MediaType", "")), str(r.get("BusType", "")))
    return rows


def reliability() -> list[dict[str, Any]]:
    """SMART-like counters. Empty list means 'unavailable', NOT 'disk failing'."""
    return ps_json("Get-PhysicalDisk | ForEach-Object {$c=$_|Get-StorageReliabilityCounter;"
                   "[pscustomobject]@{Disk=$_.FriendlyName;Temperature=$c.Temperature;Wear=$c.Wear;"
                   "PowerOnHours=$c.PowerOnHours;ReadErrors=$c.ReadErrorsTotal}}")


def large_files(root: Path, count: int = 50, min_size: int = 100 * 1024 * 1024) -> list[tuple[int, Path]]:
    heap: list[tuple[int, str]] = []
    for dirpath, _, names in os.walk(root, onerror=lambda _e: None):
        for n in names:
            p = os.path.join(dirpath, n)
            try:
                if os.path.islink(p):
                    continue
                size = os.path.getsize(p)
            except OSError:
                continue
            if size >= min_size:
                heapq.heappush(heap, (size, p))
                if len(heap) > count:
                    heapq.heappop(heap)
    return [(s, Path(p)) for s, p in sorted(heap, reverse=True)]


def _hash(path: str, limit: int | None = None) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        h.update(f.read(limit) if limit else f.read())
    return h.hexdigest()


def find_duplicates(root: Path, min_size: int = 1024 * 1024) -> list[list[Path]]:
    """Group identical files (size → partial hash → full hash). Never deletes anything."""
    by_size: dict[int, list[str]] = defaultdict(list)
    for dirpath, _, names in os.walk(root, onerror=lambda _e: None):
        for n in names:
            p = os.path.join(dirpath, n)
            try:
                if not os.path.islink(p) and os.path.getsize(p) >= min_size:
                    by_size[os.path.getsize(p)].append(p)
            except OSError:
                continue
    groups: list[list[Path]] = []
    for paths in (v for v in by_size.values() if len(v) > 1):
        by_hash: dict[str, list[str]] = defaultdict(list)
        for p in paths:
            try:
                by_hash[_hash(p)].append(p)
            except OSError:
                continue
        groups += [[Path(x) for x in g] for g in by_hash.values() if len(g) > 1]
    return groups


def optimize_args(drive: str) -> list[str]:
    """`defrag /O` lets Windows pick the right method (TRIM for SSD, defrag for HDD)."""
    if not re.fullmatch(r"[A-Za-z]", drive):
        raise ValueError("Invalid drive letter")
    return ["defrag.exe", f"{drive.upper()}:", "/O"]
