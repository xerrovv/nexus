"""SMART SCAN (real checks) and repair command catalogue."""
from __future__ import annotations

import shutil
from collections.abc import Callable
from dataclasses import dataclass

from core import cleaner, drivers, software_manager
from core import windows_update as wu
from core.powershell import ps_json


@dataclass(frozen=True)
class Finding:
    area: str
    severity: str  # ok | warning | error
    message: str
    recommendation: str = ""


@dataclass(frozen=True)
class RepairAction:
    id: str
    title: str
    description: str
    args: tuple[str, ...]
    needs_admin: bool = True


REPAIR_ACTIONS: tuple[RepairAction, ...] = (
    RepairAction("sfc", "SFC /scannow", "Перевіряє та відновлює системні файли.", ("sfc.exe", "/scannow")),
    RepairAction("dism_scan", "DISM ScanHealth", "Перевіряє сховище компонентів (лише читання).",
                 ("DISM.exe", "/Online", "/Cleanup-Image", "/ScanHealth")),
    RepairAction("dism_restore", "DISM RestoreHealth", "Відновлює сховище компонентів через Windows Update.",
                 ("DISM.exe", "/Online", "/Cleanup-Image", "/RestoreHealth")),
    RepairAction("chkdsk_ro", "CHKDSK (лише читання)", "Перевірка диска C: без змін.", ("chkdsk.exe", "C:"), True),
    RepairAction("flushdns", "Очистити DNS-кеш", "Скидає кеш DNS.", ("ipconfig.exe", "/flushdns"), False),
    RepairAction("wu_scan", "Запустити перевірку Windows Update", "Штатний механізм оновлення.",
                 ("UsoClient.exe", "StartScan"), True),
)


def smart_scan(progress: Callable[[str], None] | None = None) -> list[Finding]:
    """Run real checks and return findings with concrete recommendations."""
    out: list[Finding] = []
    step = progress or (lambda _m: None)

    step("Вільне місце")
    free = shutil.disk_usage("C:\\" if shutil.os.name == "nt" else "/")  # type: ignore[attr-defined]
    pct = free.free / free.total * 100
    if pct < 10:
        out.append(Finding("Диск", "error", f"Лише {pct:.0f}% вільного місця", "Очистіть тимчасові файли, видаліть непотрібні програми."))
    else:
        out.append(Finding("Диск", "ok", f"Вільно {pct:.0f}%"))

    step("Тимчасові файли")
    files = cleaner.scan(cleaner.safe_roots())
    mb = cleaner.size_of(files) / 1e6
    out.append(Finding("Тимчасові файли", "warning" if mb > 500 else "ok", f"{mb:.0f} МБ старих файлів",
                       "Виконайте очищення у розділі «Сховище»." if mb > 500 else ""))

    step("Автозавантаження")
    n = len(software_manager.startup_items())
    out.append(Finding("Автозавантаження", "warning" if n > 12 else "ok", f"{n} елементів",
                       "Вимкніть зайве в диспетчері завдань → Автозавантаження." if n > 12 else ""))

    step("Системні помилки")
    ev = ps_json("Get-WinEvent -FilterHashtable @{LogName='System';Level=1,2;StartTime=(Get-Date).AddDays(-1)} "
                 "-MaxEvents 200 | Select-Object Id")
    out.append(Finding("Журнал подій", "warning" if len(ev) > 20 else "ok", f"{len(ev)} помилок за 24 год",
                       "Перегляньте журнал та запустіть SFC/DISM." if len(ev) > 20 else ""))

    step("Драйвери")
    bad = drivers.problem_devices()
    out.append(Finding("Драйвери", "error" if bad else "ok", f"Проблемних пристроїв: {len(bad)}",
                       "Відкрийте «Драйвери» та перегляньте пристрої з помилками." if bad else ""))

    step("Windows Update і служби")
    svc = wu.service_status()
    stopped = [s["Name"] for s in svc if s.get("Name") == "wuauserv" and str(s.get("Status")) in ("1",)]
    out.append(Finding("Служби оновлення", "warning" if stopped else "ok",
                       "Служба Windows Update зупинена" if stopped else "Служби працюють",
                       "Запустіть перевірку оновлень." if stopped else ""))

    step("Перезавантаження")
    pend = wu.reboot_pending()
    out.append(Finding("Перезавантаження", "warning" if pend else "ok",
                       "Потрібне перезавантаження після оновлень" if pend else "Не потрібне",
                       "Перезавантажте комп’ютер." if pend else ""))
    return out
