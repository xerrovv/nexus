import json
import time

import pytest

from core import cloud, disk, gaming, intelligence, profiles, registry_studio, reports, startup, updater
from core.backup import Ledger
from core.database import Database
from core.diagnostics import Finding
from core.monitor import Sampler


class Reg:
    def __init__(self):
        self.v = {}

    def list_values(self, path):
        return {n: val for (p, n), val in self.v.items() if p == path}

    def list_subkeys(self, path):
        return []

    def set_binary(self, path, name, value):
        self.v[(path, name)] = value


def test_profile_validation_rejects_code():
    ok = {"schema_version": 1, "name": "My", "description": "", "tweaks": ["ad_id"]}
    assert profiles.validate(ok).tweaks == ["ad_id"]
    for bad in ({**ok, "tweaks": ["powershell -c calc"]}, {**ok, "extra": "x"}, {**ok, "name": "../x"},
                {**ok, "schema_version": 2}, {**ok, "tweaks": ["hags"]}, [1], "x"):
        with pytest.raises(profiles.ProfileError):
            profiles.validate(bad)
    with pytest.raises(profiles.ProfileError):
        profiles.import_profile("{not json")
    with pytest.raises(profiles.ProfileError):
        profiles.import_profile(" " * 70000)


def test_profile_store(tmp_path):
    st = profiles.ProfileStore(Database(tmp_path / "d.db"))
    p = st.duplicate("Gaming", "Mine")
    assert "Mine" in st.all()
    st.rename("Mine", "Mine2")
    assert "Mine2" in st.all() and "Mine" not in st.all()
    with pytest.raises(profiles.ProfileError):
        st.delete("Gaming")
    assert profiles.compare(profiles.BUILTIN["Gaming"], profiles.BUILTIN["Maximum Stability"])["only_b"] == []
    assert json.loads(profiles.export_profile(p))["schema_version"] == 1


def test_startup_toggle(tmp_path):
    reg = Reg()
    run = "HKCU" + startup.SOURCES[0][1]
    reg.v[(run, "App")] = '"C:\\Program Files\\App\\app.exe" --x'
    led = Ledger(tmp_path / "l.json")
    e = startup.list_entries(reg)[0]
    assert e.enabled and e.exe == "C:\\Program Files\\App\\app.exe"
    startup.set_enabled(reg, led, e, False)
    assert not startup.list_entries(reg)[0].enabled
    startup.set_enabled(reg, led, startup.list_entries(reg)[0], True)
    assert startup.list_entries(reg)[0].enabled and len(led.pending()) == 2


def test_health_and_recommendations():
    f = [Finding("Диск", "error", "x"), Finding("Y", "warning", "y"), Finding("Z", "ok", "z")]
    assert intelligence.health_score(f) == 80
    recs = intelligence.recommendations(f, [])
    assert len(recs) == 2 and all(r.kind == "problem" for r in recs)


def test_reports_escape_html(tmp_path):
    f = [Finding("<script>", "warning", "a&b", "do")]
    reports.export_html(f, tmp_path / "r.html")
    txt = (tmp_path / "r.html").read_text("utf-8")
    assert "<script>" not in txt.split("<table>")[1] and "&lt;script&gt;" in txt
    reports.export_json(f, tmp_path / "r.json")
    assert json.loads((tmp_path / "r.json").read_text("utf-8"))["health_score"] == 95


def test_disk_tools(tmp_path):
    (tmp_path / "a.bin").write_bytes(b"x" * 2000)
    (tmp_path / "b.bin").write_bytes(b"x" * 2000)
    (tmp_path / "c.bin").write_bytes(b"y" * 5000)
    assert disk.large_files(tmp_path, 1, 3000)[0][0] == 5000
    groups = disk.find_duplicates(tmp_path, 1000)
    assert len(groups) == 1 and len(groups[0]) == 2
    assert disk.classify("SSD", "NVMe") == "NVMe" and disk.classify("HDD", "SATA") == "HDD"
    assert disk.optimize_args("c") == ["defrag.exe", "C:", "/O"]
    with pytest.raises(ValueError):
        disk.optimize_args("C:\\ & calc")


def test_registry_studio():
    assert registry_studio.validate_key("HKCU\\Software\\X\\") == "HKCU\\Software\\X"
    for bad in ("HKCU\\..\\x", "HKEY_X\\a", "HKLM\\a|b"):
        with pytest.raises(ValueError):
            registry_studio.validate_key(bad)
    assert registry_studio.is_protected("HKLM\\SAM\\Domains")
    assert not registry_studio.is_protected("HKCU\\Software\\X")
    from pathlib import Path
    with pytest.raises(ValueError):
        registry_studio.export_args("HKCU\\Software\\X", Path("x.exe"))


def test_cloud(tmp_path):
    good = {"version": 1, "apps": [{"id": "VideoLAN.VLC", "name": "VLC", "category": "Multimedia", "publisher": "V"}]}
    assert cloud.validate_catalog(good)[0]["id"] == "VideoLAN.VLC"
    for bad in ({"version": 2, "apps": []}, {"version": 1, "apps": [{"id": "x; calc", "name": "a", "category": "Gaming", "publisher": "p"}]},
                {"version": 1, "apps": [{"id": "A.B", "name": "a", "category": "Evil", "publisher": "p"}]}, []):
        with pytest.raises(cloud.CatalogError):
            cloud.validate_catalog(bad)
    with pytest.raises(cloud.CatalogError):
        cloud.HttpsProvider("http://example.com/c.json")
    import pathlib
    local = cloud.LocalProvider(pathlib.Path(__file__).resolve().parent.parent / "resources" / "catalog" / "software.json")
    assert len(cloud.CloudClient(Database(tmp_path / "d.db"), local).software_catalog()) == 10


def test_updater(tmp_path):
    assert updater.is_newer("0.2.0", "v1.0.0") and not updater.is_newer("1.0.0", "v1.0.0") and not updater.is_newer("1.0", "junk")
    f = tmp_path / "f.bin"
    f.write_bytes(b"abc")
    h = updater.sha256_file(f)
    assert updater.verify(f, h) and not updater.verify(f, "0" * 64) and not updater.verify(f, None)
    with pytest.raises(ValueError):
        updater.download("http://x/y", f)


def test_gaming(tmp_path):
    steam = tmp_path / "Steam"
    (steam / "steamapps").mkdir(parents=True)
    (steam / "steamapps" / "appmanifest_730.acf").write_text('"AppState"\n{\n"appid" "730"\n"name" "Counter-Strike 2"\n"installdir" "cs"\n}')
    g = gaming.installed_games(steam)
    assert g[0]["name"] == "Counter-Strike 2" and g[0]["appid"] == "730"
    db = Database(tmp_path / "d.db")
    r = gaming.run_benchmark(db, "t", seconds=2, sleep=lambda _s: time.sleep(0.01))
    assert db.conn.execute("select count(*) from benchmark_results").fetchone()[0] == 1 and "FPS" in r["limitation"]


def test_sampler():
    s = Sampler()
    time.sleep(0.05)
    x = s.sample()
    assert 0 <= x.ram <= 100 and len(s.history) == 1
