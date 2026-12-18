import pytest

pytest.importorskip("psutil")

from core.system_info import get_snapshot


def test_snapshot_real_values():
    s = get_snapshot()
    assert s.ram_total > 0 and s.hostname and s.uptime_seconds > 0
