"""Registry Studio: protected browsing, search, .reg export. Writes only via documented tweaks (optimizer)."""
from __future__ import annotations

import re
from pathlib import Path

PROTECTED = ("hklm\\sam", "hklm\\security", "hklm\\system\\currentcontrolset\\control\\lsa",
             "hklm\\system\\currentcontrolset\\services", "hklm\\bcd00000000",
             "hklm\\software\\microsoft\\windows defender", "hklm\\software\\policies\\microsoft\\windows defender")
_VALID = re.compile(r"^(HKCU|HKLM)(\\[^\\\"<>|?*\r\n]+)*$", re.I)


def validate_key(path: str) -> str:
    """Normalize and validate a key path; raise ValueError for malformed or protected locations."""
    p = path.strip().rstrip("\\")
    if not _VALID.match(p) or ".." in p.split("\\"):
        raise ValueError("Invalid registry path")
    return p


def is_protected(path: str) -> bool:
    low = validate_key(path).lower()
    return any(low == b or low.startswith(b + "\\") for b in PROTECTED)


def export_args(path: str, dest: Path) -> list[str]:
    """reg.exe export arguments (list form, no shell)."""
    key = validate_key(path)
    if dest.suffix.lower() != ".reg":
        raise ValueError("Destination must be a .reg file")
    return ["reg.exe", "export", key, str(dest), "/y"]


def search(reg, root: str, text: str, limit: int = 200) -> list[tuple[str, str, object]]:  # type: ignore[no-untyped-def]
    """Breadth-first value search (name or data contains text) with depth/limit caps."""
    root = validate_key(root)
    if is_protected(root):
        raise PermissionError("Protected registry area")
    needle, hits, queue = text.lower(), [], [(root, 0)]
    while queue and len(hits) < limit:
        key, depth = queue.pop(0)
        for name, val in reg.list_values(key).items():
            if needle in name.lower() or needle in str(val).lower():
                hits.append((key, name, val))
        if depth < 4:
            queue += [(f"{key}\\{s}", depth + 1) for s in reg.list_subkeys(key) if not is_protected(f"{key}\\{s}")]
    return hits[:limit]
