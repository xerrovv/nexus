import json
import sqlite3
from datetime import datetime
from pathlib import Path

from app import paths
from app.i18n import LANGS, Translator
from core.database import SCHEMA_VERSION, Database

TR = Path(__file__).resolve().parent.parent / "resources" / "translations"


def test_migrate_and_settings(tmp_path):
    db = Database(tmp_path / "n.db")
    assert db.version == SCHEMA_VERSION
    db.set_setting("a", {"x": 1})
    assert db.get_setting("a") == {"x": 1} and db.get_setting("missing", 5) == 5
    db.close()
    assert Database(tmp_path / "n.db").get_setting("a") == {"x": 1}


def test_operations_and_backup(tmp_path):
    db = Database(tmp_path / "n.db")
    op = db.add_operation("optimizer", "k", "1", "0", "set k=1")
    db.set_operation_status(op, "reverted")
    assert db.operations("applied") == [] and len(db.operations("reverted")) == 1
    db.backup(tmp_path / "b" / "copy.db")
    assert sqlite3.connect(tmp_path / "b" / "copy.db").execute("select count(*) from operations_history").fetchone()[0] == 1


def test_corrupt_db_recovers(tmp_path):
    p = tmp_path / "n.db"
    p.write_bytes(b"this is not a database" * 100)
    db = Database(p)
    assert db.recovered and db.version == SCHEMA_VERSION
    assert list(tmp_path.glob("n.corrupt-*"))


def test_cache_expiry(tmp_path):
    db = Database(tmp_path / "n.db")
    db.cache_put("k", [1], 100)
    db.cache_put("old", [2], -1)
    assert db.cache_get("k") == [1] and db.cache_get("old") is None


def test_translations_complete_and_fallback():
    cat = {l: set(json.loads((TR / f"{l}.json").read_text("utf-8"))) for l in LANGS}
    assert cat["uk"] == cat["en"] == cat["pl"]
    t = Translator("pl", TR)
    assert t.t("nav.settings") == "Ustawienia"
    assert t.t("no.such.key") == "no.such.key"
    assert t.t("scan.found", count=3).endswith("3")
    assert Translator("xx", TR).lang == "en"


def test_formatting():
    assert Translator("uk", TR).number(1234.5) == "1\u00a0234,5"
    assert Translator("en", TR).number(1234.5) == "1,234.5"
    assert Translator("en", TR).date(datetime(2026, 12, 18, 9, 5)) == "12/18/2026 09:05"


def test_portable_data_dir(tmp_path, monkeypatch=None):
    import os
    os.environ.pop("NEXUS_DATA_DIR", None)
    assert paths.is_portable(["x", "--portable"])
    assert not paths.is_portable(["x"]) or (paths.app_dir() / "portable.flag").exists()
    os.environ["NEXUS_DATA_DIR"] = str(tmp_path / "d")
    try:
        assert paths.data_dir().is_dir()
    finally:
        del os.environ["NEXUS_DATA_DIR"]
