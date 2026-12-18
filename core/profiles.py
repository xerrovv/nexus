"""User/built-in profiles: declarative, allowlisted, schema-validated. Never executes imported code."""
from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field

from core.database import Database
from core.optimizer import TWEAKS

SCHEMA_VERSION = 1
MAX_BYTES = 65536
_NAME = re.compile(r"^[\w .\-]{1,64}$")
_KEYS = {"schema_version", "name", "description", "tweaks"}
ALLOWED = {t.id for t in TWEAKS if not t.read_only}


class ProfileError(ValueError):
    """Raised for any invalid or unsafe profile."""


@dataclass
class Profile:
    name: str
    description: str = ""
    tweaks: list[str] = field(default_factory=list)
    schema_version: int = SCHEMA_VERSION


BUILTIN: dict[str, Profile] = {
    "Balanced": Profile("Balanced", "Мінімальні безпечні зміни приватності.", ["ad_id", "tailored", "suggestions"]),
    "Gaming": Profile("Gaming", "Ігровий режим і вимкнення фонового запису.", ["game_mode", "game_capture", "ad_id", "tailored", "suggestions", "tips"]),
    "Office": Profile("Office", "Приватність і менше відволікань.", ["ad_id", "tailored", "suggestions", "tips"]),
    "Workstation": Profile("Workstation", "Приватність і без фонового запису.", ["ad_id", "tailored", "suggestions", "tips", "game_capture"]),
    "Laptop": Profile("Laptop", "Менше фонових процесів для батареї.", ["game_capture", "ad_id", "tailored", "suggestions", "tips"]),
    "Maximum Stability": Profile("Maximum Stability", "Лише рекламний ідентифікатор.", ["ad_id"]),
}


def validate(data: object) -> Profile:
    """Validate parsed JSON; reject anything not strictly declarative."""
    if not isinstance(data, dict):
        raise ProfileError("Profile must be a JSON object")
    extra = set(data) - _KEYS
    if extra:
        raise ProfileError(f"Unknown fields: {sorted(extra)}")
    if data.get("schema_version") != SCHEMA_VERSION:
        raise ProfileError("Unsupported schema_version")
    name, desc, tweaks = data.get("name"), data.get("description", ""), data.get("tweaks")
    if not isinstance(name, str) or not _NAME.match(name):
        raise ProfileError("Invalid name")
    if not isinstance(desc, str) or len(desc) > 500:
        raise ProfileError("Invalid description")
    if not isinstance(tweaks, list) or len(tweaks) > 64 or not all(isinstance(t, str) for t in tweaks):
        raise ProfileError("tweaks must be a list of ids")
    unknown = [t for t in tweaks if t not in ALLOWED]
    if unknown:
        raise ProfileError(f"Operations not allowed: {unknown}")
    return Profile(name, desc, list(dict.fromkeys(tweaks)))


def import_profile(text: str) -> Profile:
    if len(text.encode("utf-8")) > MAX_BYTES:
        raise ProfileError("Profile file too large")
    try:
        return validate(json.loads(text))
    except json.JSONDecodeError as exc:
        raise ProfileError(f"Invalid JSON: {exc}") from exc


def export_profile(p: Profile) -> str:
    return json.dumps(asdict(p), ensure_ascii=False, indent=2)


def compare(a: Profile, b: Profile) -> dict[str, list[str]]:
    sa, sb = set(a.tweaks), set(b.tweaks)
    return {"only_a": sorted(sa - sb), "only_b": sorted(sb - sa), "common": sorted(sa & sb)}


class ProfileStore:
    """User profiles in SQLite; built-ins are read-only."""

    def __init__(self, db: Database) -> None:
        self.db = db

    def all(self) -> dict[str, Profile]:
        out = dict(BUILTIN)
        for row in self.db.conn.execute("SELECT data FROM optimization_profiles ORDER BY name"):
            p = validate(json.loads(row[0]))
            out[p.name] = p
        return out

    def save(self, p: Profile) -> None:
        validate(asdict(p))
        if p.name in BUILTIN:
            raise ProfileError("Built-in profiles cannot be overwritten")
        self.db.conn.execute("INSERT INTO optimization_profiles(name,schema_version,data) VALUES(?,?,?) "
                             "ON CONFLICT(name) DO UPDATE SET data=excluded.data",
                             (p.name, p.schema_version, json.dumps(asdict(p))))

    def duplicate(self, name: str, new_name: str) -> Profile:
        src = self.all()[name]
        p = Profile(new_name, src.description, list(src.tweaks))
        self.save(p)
        return p

    def rename(self, name: str, new_name: str) -> None:
        if name in BUILTIN:
            raise ProfileError("Built-in profiles cannot be renamed")
        p = self.all()[name]
        self.delete(name)
        p.name = new_name
        self.save(p)

    def delete(self, name: str) -> None:
        if name in BUILTIN:
            raise ProfileError("Built-in profiles cannot be deleted")
        self.db.conn.execute("DELETE FROM optimization_profiles WHERE name=?", (name,))
