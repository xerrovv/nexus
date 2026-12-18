import pytest

from core.backup import Ledger
from core.optimizer import TWEAKS, Optimizer


class FakeReg:
    def __init__(self):
        self.d = {}

    def get(self, path, name):
        return self.d.get((path, name))

    def set_dword(self, path, name, value):
        self.d[(path, name)] = value

    def delete(self, path, name):
        self.d.pop((path, name), None)


def tweak(i):
    return next(t for t in TWEAKS if t.id == i)


def test_apply_and_revert_existing(tmp_path):
    reg, led = FakeReg(), Ledger(tmp_path / "l.json")
    t = tweak("ad_id")
    reg.set_dword(t.path, t.name, 1)
    opt = Optimizer(reg, led)
    op = opt.apply(t)
    assert reg.get(t.path, t.name) == 0 and opt.state(t).is_recommended
    opt.revert(op)
    assert reg.get(t.path, t.name) == 1 and not led.pending()


def test_revert_deletes_value_that_did_not_exist(tmp_path):
    reg = FakeReg()
    opt = Optimizer(reg, Ledger(tmp_path / "l.json"))
    t = tweak("game_mode")
    op = opt.apply(t)
    opt.revert(op)
    assert reg.get(t.path, t.name) is None


def test_read_only_tweak_rejected(tmp_path):
    with pytest.raises(PermissionError):
        Optimizer(FakeReg(), Ledger(tmp_path / "l.json")).apply(tweak("hags"))


def test_no_tweak_touches_security():
    banned = ("defender", "firewall", "smartscreen", "policies")
    assert not any(b in t.path.lower() for t in TWEAKS for b in banned)
