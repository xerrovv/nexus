import os
import time

import pytest

from core import cleaner, network, software_manager
from core.drivers import parse_drivers


def test_host_validation():
    assert network.valid_host("1.1.1.1") and network.valid_host("example.com")
    for bad in ("a b", "x;rm -rf", "$(calc)", "", "-n 9999"):
        assert not network.valid_host(bad)
    with pytest.raises(ValueError):
        network.ping_args("bad host")
    assert network.ping_args("8.8.8.8") == ["ping.exe", "-n", "4", "8.8.8.8"]


def test_winget_args_validated():
    assert "--id" in software_manager.winget_args("install", "Mozilla.Firefox")
    for bad in ("x; calc", "a b", "--source"):
        with pytest.raises(ValueError):
            software_manager.winget_args("install", bad)
    with pytest.raises(ValueError):
        software_manager.winget_args("format", "x")


def test_parse_drivers():
    rows = [{"DeviceName": "NVIDIA GPU", "Manufacturer": "NVIDIA", "DriverVersion": "31.0", "IsSigned": True},
            {"DeviceName": None}]
    d = parse_drivers(rows)
    assert len(d) == 1 and d[0].signed and d[0].manufacturer == "NVIDIA"


def test_cleaner_respects_roots(tmp_path):
    safe, other = tmp_path / "safe", tmp_path / "other"
    safe.mkdir(); other.mkdir()
    old = safe / "a.tmp"; old.write_text("x" * 10)
    foreign = other / "b.txt"; foreign.write_text("keep")
    past = time.time() - 3 * 86400
    os.utime(old, (past, past)); os.utime(foreign, (past, past))
    files = cleaner.scan([safe])
    assert files == [old]
    rep = cleaner.clean([old, foreign], [safe])
    assert rep.files == 1 and rep.errors == 1 and foreign.exists() and not old.exists()
