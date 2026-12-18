"""Safe, reversible Windows settings. Only documented per-user options; nothing that
disables security features. Every change is journalled with its original value first."""
from __future__ import annotations

import logging
from dataclasses import dataclass

from core.backup import Ledger
from core.registry import RegistryBackend

log = logging.getLogger(__name__)

CU = "HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\"


@dataclass(frozen=True)
class Tweak:
    """A single registry-backed DWORD setting."""

    id: str
    category: str  # Performance | Privacy | Gaming | Storage
    title: str
    description: str
    consequences: str
    path: str
    name: str
    recommended: int
    read_only: bool = False


TWEAKS: tuple[Tweak, ...] = (
    Tweak("game_mode", "Gaming", "Game Mode",
          "Режим гри пріоритезує ресурси для запущеної гри.",
          "Мінімальні; можна вимкнути в будь-який момент.",
          "HKCU\\Software\\Microsoft\\GameBar", "AutoGameModeEnabled", 1),
    Tweak("game_capture", "Gaming", "Фоновий запис Game Bar",
          "Фоновий захоплення відео (DVR) використовує ресурси GPU/диска.",
          "Не працюватиме запис останніх хвилин гри.",
          CU + "GameDVR", "AppCaptureEnabled", 0),
    Tweak("hags", "Gaming", "Апаратне планування GPU (HAGS)",
          "Лише перегляд: 2 = увімкнено, 1 = вимкнено. Змінюється в Параметри → Дисплей → Графіка.",
          "Зміна лише через налаштування Windows.",
          "HKLM\\SYSTEM\\CurrentControlSet\\Control\\GraphicsDrivers", "HwSchMode", 2, True),
    Tweak("ad_id", "Privacy", "Рекламний ідентифікатор",
          "Дозволяє застосункам персоналізувати рекламу.",
          "Реклама стане менш релевантною.",
          CU + "AdvertisingInfo", "Enabled", 0),
    Tweak("tailored", "Privacy", "Персоналізовані поради на основі діагностики",
          "Windows використовує діагностичні дані для порад і реклами.",
          "Менше персоналізованих рекомендацій.",
          CU + "Privacy", "TailoredExperiencesWithDiagnosticDataEnabled", 0),
    Tweak("suggestions", "Privacy", "Рекомендації в меню Пуск",
          "Показ пропонованих застосунків у меню Пуск.",
          "Пропозиції застосунків зникнуть.",
          CU + "ContentDeliveryManager", "SystemPaneSuggestionsEnabled", 0),
    Tweak("tips", "Privacy", "Поради та підказки Windows",
          "Сповіщення з порадами щодо Windows.",
          "Поради не показуватимуться.",
          CU + "ContentDeliveryManager", "SoftLandingEnabled", 0),
)


@dataclass(frozen=True)
class TweakState:
    """Live state of a tweak."""

    tweak: Tweak
    current: int | str | None

    @property
    def is_recommended(self) -> bool:
        return self.current == self.tweak.recommended


class Optimizer:
    """Reads, applies and reverts tweaks through a registry backend."""

    def __init__(self, reg: RegistryBackend, ledger: Ledger) -> None:
        self.reg = reg
        self.ledger = ledger

    def state(self, tweak: Tweak) -> TweakState:
        return TweakState(tweak, self.reg.get(tweak.path, tweak.name))

    def states(self, category: str | None = None) -> list[TweakState]:
        return [self.state(t) for t in TWEAKS if category in (None, t.category)]

    def apply(self, tweak: Tweak) -> int:
        """Apply the recommended value; returns the ledger id. Backup comes first."""
        if tweak.read_only:
            raise PermissionError("This setting is view-only")
        old = self.reg.get(tweak.path, tweak.name)
        op = self.ledger.record("registry", f"{tweak.path}\\{tweak.name}",
                                None if old is None else str(old), str(tweak.recommended))
        self.reg.set_dword(tweak.path, tweak.name, tweak.recommended)
        log.info("Applied %s", tweak.id)
        return op.id

    def revert(self, op_id: int) -> None:
        """Restore the original value (or delete the value if it did not exist)."""
        for op in self.ledger.pending():
            if op.id == op_id and op.kind == "registry":
                path, _, name = op.target.rpartition("\\")
                if op.old_value is None:
                    self.reg.delete(path, name)
                else:
                    self.reg.set_dword(path, name, int(op.old_value))
                self.ledger.mark_reverted(op_id)
                log.info("Reverted %s", op.target)
                return
        raise KeyError(op_id)
