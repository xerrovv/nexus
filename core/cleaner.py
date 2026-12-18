"""Temporary-file cleanup restricted to known safe locations."""
from __future__ import annotations

import logging
import os
import time
from dataclasses import dataclass
from pathlib import Path

log = logging.getLogger(__name__)


def safe_roots() -> list[Path]:
    """Directories whose contents may be cleaned."""
    roots = [Path(os.environ.get("TEMP", "")), Path(os.environ.get("WINDIR", "")) / "Temp"]
    return [r for r in roots if str(r) not in ("", ".", "Temp") and r.is_dir()]


@dataclass
class CleanReport:
    files: int = 0
    bytes: int = 0
    errors: int = 0


def scan(roots: list[Path], min_age_s: float = 86400) -> list[Path]:
    """List files older than min_age_s under the given roots."""
    cutoff = time.time() - min_age_s
    found: list[Path] = []
    for root in roots:
        for dirpath, _, names in os.walk(root):
            for n in names:
                p = Path(dirpath) / n
                try:
                    if not p.is_symlink() and p.stat().st_mtime < cutoff:
                        found.append(p)
                except OSError:
                    continue
    return found


def size_of(paths: list[Path]) -> int:
    total = 0
    for p in paths:
        try:
            total += p.stat().st_size
        except OSError:
            pass
    return total


def clean(paths: list[Path], roots: list[Path]) -> CleanReport:
    """Delete files; refuses anything outside the safe roots."""
    rep = CleanReport()
    resolved = [r.resolve() for r in roots]
    for p in paths:
        try:
            rp = p.resolve()
            if not any(r in rp.parents for r in resolved):
                rep.errors += 1
                continue
            size = rp.stat().st_size
            rp.unlink()
            rep.files += 1
            rep.bytes += size
        except OSError:
            rep.errors += 1
    log.info("Cleaned %s files, %s bytes, %s errors", rep.files, rep.bytes, rep.errors)
    return rep
