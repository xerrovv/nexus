import pytest

from app.config import Settings
from core.backup import Ledger


def test_settings_roundtrip(tmp_path):
    p = tmp_path / "s.json"
    Settings(language="en").save(p)
    assert Settings.load(p).language == "en"


def test_settings_corrupt_falls_back(tmp_path):
    p = tmp_path / "s.json"
    p.write_text("{broken")
    assert Settings.load(p).language == "uk"


def test_invalid_language():
    with pytest.raises(ValueError):
        Settings(language="xx").validate()


def test_ledger(tmp_path):
    led = Ledger(tmp_path / "l.json")
    op = led.record("registry", r"HKCU\X", "1", "0")
    assert len(led.pending()) == 1
    led.mark_reverted(op.id)
    assert Ledger(tmp_path / "l.json").pending() == []
