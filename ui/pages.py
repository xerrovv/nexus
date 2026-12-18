"""Feature pages."""
from __future__ import annotations

import logging
from typing import Any

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QFrame, QGridLayout, QGroupBox, QHBoxLayout, QLabel, QMessageBox,
    QPushButton, QScrollArea, QTabWidget, QVBoxLayout, QWidget,
)

from app.config import Settings
from app.constants import APP_FULL_NAME, APP_VERSION, SUPPORTED_LANGUAGES
from core import cleaner, diagnostics, drivers, network, security, software_manager
from core import windows_update as wu
from core.profiles import BUILTIN
from core.optimizer import TWEAKS, Optimizer, TweakState
from core.powershell import run_ps
from core.system_info import get_snapshot, is_admin
from ui.widgets.common import CommandPanel, LogView, TablePage, confirm, header
from ui.worker import Worker

log = logging.getLogger(__name__)


def _gb(n: int) -> str:
    return f"{n / 1024**3:.1f} ГБ"


def _uptime(sec: float) -> str:
    d, r = divmod(int(sec), 86400)
    h, r = divmod(r, 3600)
    return f"{d} д {h} год {r // 60} хв"


class DashboardPage(QWidget):
    """Live metrics and SMART SCAN."""

    def __init__(self) -> None:
        super().__init__()
        self._w: Worker | None = None
        self._scan: Worker | None = None
        lay = QVBoxLayout(self)
        lay.addWidget(header("Головна", "Реальні показники вашого комп’ютера."))
        grid = QGridLayout()
        self.vals: dict[str, QLabel] = {}
        keys = ["Комп’ютер", "Windows", "Архітектура", "Процесор", "Відеокарта", "RAM",
                "Завантаження CPU", "Диски", "Час роботи", "Мережа", "Температура", "Активація"]
        for i, k in enumerate(keys):
            card = QFrame()
            card.setObjectName("card")
            cl = QVBoxLayout(card)
            t = QLabel(k)
            t.setObjectName("muted")
            v = QLabel("…")
            v.setObjectName("metric")
            v.setWordWrap(True)
            cl.addWidget(t)
            cl.addWidget(v)
            grid.addWidget(card, i // 3, i % 3)
            self.vals[k] = v
        lay.addLayout(grid)
        row = QHBoxLayout()
        self.scan_btn = QPushButton("SMART SCAN")
        self.scan_btn.setObjectName("primary")
        self.scan_btn.clicked.connect(self._smart_scan)
        row.addWidget(self.scan_btn)
        self.scan_status = QLabel("")
        self.scan_status.setObjectName("muted")
        row.addWidget(self.scan_status, 1)
        lay.addLayout(row)
        self.report = LogView()
        lay.addWidget(self.report, 1)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(3000)
        self._static_loaded = False
        QTimer.singleShot(200, self.refresh)

    def refresh(self) -> None:
        if self._w and self._w.isRunning():
            return
        self._w = Worker(lambda _e: (get_snapshot(), self._static()))
        self._w.done.connect(self._apply)
        self._w.start()

    def _static(self) -> dict[str, str]:
        if self._static_loaded:
            return {}
        self._static_loaded = True
        import platform
        info = {"Windows": f"{platform.system()} {platform.release()} ({platform.version()})"}
        ed = run_ps("(Get-CimInstance Win32_OperatingSystem).Caption")
        if ed.ok and ed.output.strip():
            info["Windows"] = f"{ed.output.strip()} · {platform.version()}"
        gpu = run_ps("(Get-CimInstance Win32_VideoController | Select-Object -ExpandProperty Name) -join '; '")
        info["Відеокарта"] = gpu.output.strip() if gpu.ok and gpu.output.strip() else "недоступно"
        cpu = run_ps("(Get-CimInstance Win32_Processor).Name")
        if cpu.ok and cpu.output.strip():
            info["Процесор"] = cpu.output.strip()
        act = run_ps("(Get-CimInstance SoftwareLicensingProduct -Filter \"PartialProductKey IS NOT NULL AND "
                     "Name LIKE 'Windows%'\" | Select-Object -First 1).LicenseStatus")
        info["Активація"] = {"1": "Активовано", "0": "Не активовано"}.get(act.output.strip(), "недоступно")
        temp = run_ps("(Get-CimInstance -Namespace root/wmi -ClassName MSAcpi_ThermalZoneTemperature | "
                      "Select-Object -First 1).CurrentTemperature")
        try:
            info["Температура"] = f"{int(temp.output.strip()) / 10 - 273.15:.0f} °C"
        except ValueError:
            info["Температура"] = "датчики недоступні"
        return info

    def _apply(self, data: Any) -> None:
        snap, static = data
        v = self.vals
        v["Комп’ютер"].setText(snap.hostname)
        v["Архітектура"].setText(snap.architecture)
        if "Процесор" not in static:
            v["Процесор"].setText(v["Процесор"].text() if v["Процесор"].text() != "…" else snap.cpu_model)
        v["RAM"].setText(f"{_gb(snap.ram_used)} / {_gb(snap.ram_total)} ({snap.ram_used / snap.ram_total:.0%})")
        v["Завантаження CPU"].setText(f"{snap.cpu_percent:.0f}%")
        v["Диски"].setText("\n".join(f"{m}: вільно {_gb(f)} з {_gb(t)}" for m, (f, t) in snap.disks.items()))
        v["Час роботи"].setText(_uptime(snap.uptime_seconds))
        v["Мережа"].setText("Підключено" if snap.network_up else "Немає з’єднання")
        for k, val in static.items():
            v[k].setText(val)

    def _smart_scan(self) -> None:
        self.scan_btn.setEnabled(False)
        self.report.clear()
        self._scan = Worker(lambda emit: diagnostics.smart_scan(emit))
        self._scan.line.connect(lambda m: self.scan_status.setText(f"Перевірка: {m}…"))
        self._scan.done.connect(self._scan_done)
        self._scan.failed.connect(lambda m: (self.scan_btn.setEnabled(True), self.scan_status.setText(f"Помилка: {m}")))
        self._scan.start()

    def _scan_done(self, findings: list[diagnostics.Finding]) -> None:
        self.scan_btn.setEnabled(True)
        icon = {"ok": "✔", "warning": "⚠", "error": "✖"}
        for f in findings:
            self.report.appendPlainText(f"{icon[f.severity]} {f.area}: {f.message}")
            if f.recommendation:
                self.report.appendPlainText(f"    → {f.recommendation}")
        bad = sum(f.severity != "ok" for f in findings)
        self.scan_status.setText("Проблем не виявлено" if not bad else f"Знайдено зауважень: {bad}")


class OptimizerPage(QWidget):
    """Tweaks with current/recommended values, apply and revert."""

    def __init__(self, opt: Optimizer, categories: tuple[str, ...]) -> None:
        super().__init__()
        self.opt = opt
        self.categories = categories
        lay = QVBoxLayout(self)
        lay.addWidget(header("Оптимізація", "Лише безпечні, документовані параметри. Кожна зміна зберігається у Restore Center."))
        self.tabs = QTabWidget()
        lay.addWidget(self.tabs, 1)
        self.build()

    def build(self) -> None:
        self.tabs.clear()
        for cat in self.categories:
            area = QScrollArea()
            area.setWidgetResizable(True)
            inner = QWidget()
            il = QVBoxLayout(inner)
            for st in self.opt.states(cat):
                il.addWidget(self._row(st))
            if cat == "Storage" or not self.opt.states(cat):
                il.addWidget(StoragePanel())
            il.addStretch(1)
            area.setWidget(inner)
            self.tabs.addTab(area, cat)

    def _row(self, st: TweakState) -> QWidget:
        t = st.tweak
        box = QGroupBox(t.title)
        bl = QVBoxLayout(box)
        d = QLabel(t.description)
        d.setWordWrap(True)
        cur = "не задано" if st.current is None else str(st.current)
        info = QLabel(f"Поточне: {cur}   ·   Рекомендоване: {t.recommended}   ·   Наслідки: {t.consequences}")
        info.setObjectName("muted")
        info.setWordWrap(True)
        bl.addWidget(d)
        bl.addWidget(info)
        if not t.read_only:
            row = QHBoxLayout()
            ap = QPushButton("Застосувати")
            ap.setObjectName("primary")
            ap.setEnabled(not st.is_recommended)
            ap.clicked.connect(lambda _=False, tw=t: self._apply(tw))
            rv = QPushButton("Повернути початкове")
            rv.setEnabled(self._last_op(t) is not None)
            rv.clicked.connect(lambda _=False, tw=t: self._revert(tw))
            row.addWidget(ap)
            row.addWidget(rv)
            row.addStretch(1)
            bl.addLayout(row)
        return box

    def _last_op(self, t: Any) -> int | None:
        target = f"{t.path}\\{t.name}"
        ids = [o.id for o in self.opt.ledger.pending() if o.target == target]
        return ids[-1] if ids else None

    def _apply(self, t: Any) -> None:
        cur = self.opt.state(t).current
        if not confirm(self, t.title, f"{t.description}\n\n{t.path}\\{t.name}: {cur} → {t.recommended}\n"
                                      f"Наслідки: {t.consequences}\n\nЗастосувати? Початкове значення буде збережено."):
            return
        try:
            self.opt.apply(t)
        except Exception as exc:  # noqa: BLE001
            log.exception("apply failed")
            QMessageBox.critical(self, "Помилка", str(exc))
        self.build()

    def _revert(self, t: Any) -> None:
        op = self._last_op(t)
        if op is not None and confirm(self, t.title, "Повернути початкове значення?"):
            self.opt.revert(op)
            self.build()


class StoragePanel(QGroupBox):
    """Temp cleanup and recycle bin."""

    def __init__(self) -> None:
        super().__init__("Очищення сховища")
        lay = QVBoxLayout(self)
        self.out = QLabel("Аналіз не виконано.")
        self.out.setWordWrap(True)
        row = QHBoxLayout()
        self.scan = QPushButton("Проаналізувати")
        self.clean = QPushButton("Очистити тимчасові файли")
        self.clean.setObjectName("primary")
        self.clean.setEnabled(False)
        self.bin = QPushButton("Очистити кошик")
        row.addWidget(self.scan)
        row.addWidget(self.clean)
        row.addWidget(self.bin)
        lay.addLayout(row)
        lay.addWidget(self.out)
        self._files: list[Any] = []
        self._w: Worker | None = None
        self.scan.clicked.connect(self._scan)
        self.clean.clicked.connect(self._clean)
        self.bin.clicked.connect(self._empty_bin)

    def _scan(self) -> None:
        self.out.setText("Аналіз…")
        self._w = Worker(lambda _e: cleaner.scan(cleaner.safe_roots()))
        self._w.done.connect(self._scanned)
        self._w.start()

    def _scanned(self, files: list[Any]) -> None:
        self._files = files
        self.out.setText(f"Знайдено файлів старших за добу: {len(files)} ({cleaner.size_of(files) / 1e6:.0f} МБ)")
        self.clean.setEnabled(bool(files))

    def _clean(self) -> None:
        if not confirm(self, "Очищення", f"Видалити {len(self._files)} тимчасових файлів? Системні файли не чіпаються."):
            return
        files = self._files
        self._w = Worker(lambda _e: cleaner.clean(files, cleaner.safe_roots()))
        self._w.done.connect(lambda r: self.out.setText(f"Видалено: {r.files} файлів, {r.bytes / 1e6:.0f} МБ; пропущено: {r.errors}"))
        self._w.start()

    def _empty_bin(self) -> None:
        if confirm(self, "Кошик", "Остаточно очистити кошик?"):
            self._w = Worker(lambda _e: run_ps("Clear-RecycleBin -Force"))
            self._w.done.connect(lambda r: self.out.setText("Кошик очищено" if r.ok else "Не вдалося очистити кошик"))
            self._w.start()


class DriversPage(QWidget):
    def __init__(self) -> None:
        super().__init__()
        lay = QVBoxLayout(self)
        tabs = QTabWidget()
        lay.addWidget(tabs)
        cols = [("Пристрій", "name"), ("Виробник", "manufacturer"), ("Версія", "version"), ("Дата", "date"),
                ("Підписаний", "signed"), ("Hardware ID", "hardware_id"), ("Device ID", "device_id")]

        def load() -> list[dict[str, Any]]:
            return [d.__dict__ for d in drivers.scan_drivers()]
        tabs.addTab(TablePage("Встановлені драйвери", "Дані з Win32_PnPSignedDriver. Фільтр за виробником у полі пошуку (NVIDIA, Intel, Realtek…).", cols, load), "Драйвери")
        tabs.addTab(TablePage("Проблемні пристрої", "Пристрої з кодом помилки (включно з відсутніми драйверами).",
                              [("Назва", "Name"), ("Device ID", "DeviceID"), ("Код", "ConfigManagerErrorCode")],
                              drivers.problem_devices), "Проблеми")
        tabs.addTab(TablePage("Оновлення драйверів", "Пропозиції Windows Update (офіційне джерело). Якщо порожньо — оновлень немає.",
                              [("Назва", "Title"), ("Драйвер", "Driver"), ("Дата версії", "Version"), ("Клас", "Class"), ("Розмір", "Size")],
                              drivers.search_driver_updates), "Оновлення")
        tabs.addTab(DriverInstallPanel(), "Встановлення")


class DriverInstallPanel(QWidget):
    def __init__(self) -> None:
        super().__init__()
        lay = QVBoxLayout(self)
        lay.addWidget(header("Встановлення драйверів", "Спочатку створюється точка відновлення. Встановлюються лише драйвери, запропоновані Windows Update."))
        self.btn = QPushButton("Створити точку відновлення та встановити оновлення драйверів")
        self.btn.setObjectName("primary")
        self.btn.clicked.connect(self._go)
        self.rb = QPushButton("Відкрити диспетчер пристроїв (відкат драйвера)")
        self.rb.clicked.connect(lambda: run_ps("Start-Process devmgmt.msc"))
        self.out = LogView()
        lay.addWidget(self.btn)
        lay.addWidget(self.rb)
        lay.addWidget(self.out, 1)
        self._w: Worker | None = None

    def _go(self) -> None:
        if not confirm(self, "Драйвери", "Буде створено точку відновлення, потім завантажено й встановлено драйвери з Windows Update. Продовжити?"):
            return
        self.btn.setEnabled(False)
        self.out.appendPlainText("Створення точки відновлення…")

        def job(emit: Any) -> bool:
            if not drivers.create_restore_point():
                emit("Точку відновлення створити не вдалося (можливо, захист системи вимкнено або потрібні права адміністратора). Встановлення скасовано.")
                return False
            emit("Точку відновлення створено. Встановлення драйверів…")
            return drivers.install_driver_updates()
        self._w = Worker(job)
        self._w.line.connect(self.out.appendPlainText)
        self._w.done.connect(lambda ok: (self.btn.setEnabled(True), self.out.appendPlainText("Готово." if ok else "Не виконано — див. повідомлення вище.")))
        self._w.failed.connect(lambda m: (self.btn.setEnabled(True), self.out.appendPlainText(f"Помилка: {m}")))
        self._w.start()


def updates_page() -> QWidget:
    w = QWidget()
    lay = QVBoxLayout(w)
    tabs = QTabWidget()
    lay.addWidget(tabs)
    tabs.addTab(TablePage("Доступні оновлення", "Пошук через Windows Update Agent.", [("Назва", "Title"), ("KB", "KB"), ("Розмір", "Size")], wu.available_updates), "Доступні")
    tabs.addTab(TablePage("Історія", "Історія встановлення та помилок (ResultCode 2 = успіх).", [("Назва", "Title"), ("Дата", "Date"), ("Результат", "ResultCode"), ("HRESULT", "HResult")], wu.history), "Історія")
    tabs.addTab(TablePage("Встановлені виправлення", "", [("KB", "HotFixID"), ("Опис", "Description"), ("Дата", "InstalledOn")], wu.installed_hotfixes), "Встановлені")
    tabs.addTab(TablePage("Служби оновлення", "", [("Служба", "Name"), ("Стан", "Status"), ("Запуск", "StartType")], wu.service_status), "Служби")
    tabs.addTab(CommandPanel([("Запустити перевірку", "Штатний UsoClient StartScan.", lambda: list(wu.START_SCAN)),
                              ("Зупинити wuauserv", "Зупиняє службу оновлень (потрібен адмін).", lambda: list(wu.RESET_SERVICES_STOP)),
                              ("Запустити wuauserv", "Запускає службу оновлень.", lambda: list(wu.RESET_SERVICES_START))]), "Дії")
    return w


def software_page() -> QWidget:
    w = QWidget()
    lay = QVBoxLayout(w)
    tabs = QTabWidget()
    lay.addWidget(tabs)
    tabs.addTab(TablePage("Встановлені програми", "Видалення — через штатні деінсталятори Windows (Параметри → Застосунки).",
                          [("Назва", "DisplayName"), ("Версія", "DisplayVersion"), ("Виробник", "Publisher"), ("Дата", "InstallDate"), ("Розмір КБ", "EstimatedSize")],
                          software_manager.installed_programs), "Програми")
    tabs.addTab(TablePage("Автозавантаження", "", [("Назва", "Name"), ("Команда", "Command"), ("Розташування", "Location"), ("Користувач", "User")], software_manager.startup_items), "Автозавантаження")
    wg = QWidget()
    wl = QVBoxLayout(wg)
    wl.addWidget(QLabel("winget: " + ("знайдено" if software_manager.winget_available() else "не знайдено (встановіть «Інсталятор застосунків»)")))
    panel = CommandPanel([("Доступні оновлення", "Список оновлень програм.", lambda: software_manager.winget_args("upgrades")),
                          ("Пошук", "Пошук пакета за назвою.", lambda h="": software_manager.winget_args("search", h)),
                          ("Встановити (ID)", "Встановлення за ID пакета.", lambda h="": software_manager.winget_args("install", h)),
                          ("Оновити (ID)", "Оновлення за ID пакета.", lambda h="": software_manager.winget_args("upgrade", h))],
                         host_input=True)
    panel.host.setPlaceholderText("Назва для пошуку або ID пакета (наприклад, Mozilla.Firefox)")
    wl.addWidget(panel)
    tabs.addTab(wg, "winget")
    return w


def repair_page() -> QWidget:
    w = QWidget()
    lay = QVBoxLayout(w)
    lay.addWidget(header("Ремонт Windows", "Реальний вивід інструментів Windows. Для більшості потрібні права адміністратора."))
    lay.addWidget(CommandPanel([(a.title, a.description, (lambda a=a: list(a.args))) for a in diagnostics.REPAIR_ACTIONS]), 1)
    return w


def network_page() -> QWidget:
    w = QWidget()
    lay = QVBoxLayout(w)
    lay.addWidget(header("Мережа", "Ping, traceroute, DNS, конфігурація та реальний тест швидкості."))
    panel = CommandPanel([("Ping", "ping -n 4", network.ping_args), ("Traceroute", "tracert", network.traceroute_args),
                          ("DNS Lookup", "nslookup", network.nslookup_args),
                          ("IP Configuration", "ipconfig /all", lambda h="": list(network.IPCONFIG_ARGS)),
                          ("Очистити DNS", "ipconfig /flushdns", lambda h="": list(network.FLUSH_DNS_ARGS)),
                          ("Підключення", "netstat -ano", lambda h="": list(network.CONNECTIONS_ARGS))], host_input=True)
    lay.addWidget(panel, 1)
    row = QHBoxLayout()
    sp = QPushButton("Тест швидкості (завантаження 25 МБ, Cloudflare)")
    res = QLabel("")
    row.addWidget(sp)
    row.addWidget(res, 1)
    lay.addLayout(row)
    holder: dict[str, Worker] = {}

    def run() -> None:
        if not network.internet_available():
            res.setText("Інтернет недоступний")
            return
        if not confirm(w, "Тест швидкості", "Буде завантажено ~25 МБ з speed.cloudflare.com. Продовжити?"):
            return
        sp.setEnabled(False)
        res.setText("Вимірювання…")
        holder["w"] = Worker(lambda _e: network.speed_test())
        holder["w"].done.connect(lambda r: (sp.setEnabled(True), res.setText(f"{r[0]:.1f} Мбіт/с за {r[1]:.1f} с")))
        holder["w"].failed.connect(lambda m: (sp.setEnabled(True), res.setText(f"Помилка: {m}")))
        holder["w"].start()
    sp.clicked.connect(run)
    return w


def security_page() -> QWidget:
    w = QWidget()
    lay = QVBoxLayout(w)
    tabs = QTabWidget()
    lay.addWidget(tabs)
    tabs.addTab(TablePage("Windows Defender", "", [("Антивірус", "AntivirusEnabled"), ("Захист у реальному часі", "RealTimeProtectionEnabled"), ("Вік сигнатур (дні)", "AntivirusSignatureAge")], lambda: [security.defender()]), "Defender")
    tabs.addTab(TablePage("Firewall", "", [("Профіль", "Name"), ("Увімкнено", "Enabled")], security.firewall), "Firewall")
    tabs.addTab(TablePage("TPM / Secure Boot", "Secure Boot: True/False; порожньо — недоступно (Legacy BIOS).", [("TPM є", "TpmPresent"), ("TPM готовий", "TpmReady"), ("Версія", "ManufacturerVersion"), ("Secure Boot", "SecureBoot")],
                          lambda: [{**security.tpm(), "SecureBoot": security.secure_boot()}]), "TPM")
    tabs.addTab(TablePage("BitLocker", "Потрібні права адміністратора.", [("Диск", "MountPoint"), ("Захист", "ProtectionStatus"), ("Стан", "VolumeStatus")], security.bitlocker), "BitLocker")
    tabs.addTab(TablePage("Підозрілий автозапуск", "Евристика: записи з тимчасових/завантажених папок. Перевірте вручну.", [("Назва", "Name"), ("Команда", "Command"), ("Розташування", "Location")], security.suspicious_startup), "Автозапуск")
    return w


class RestorePage(QWidget):
    def __init__(self, opt: Optimizer, on_change: Any) -> None:
        super().__init__()
        self.opt = opt
        self.on_change = on_change
        lay = QVBoxLayout(self)
        lay.addWidget(header("Restore Center", "Журнал змін NEXUS. Кожну застосовану зміну можна скасувати."))
        self.box = QVBoxLayout()
        inner = QWidget()
        inner.setLayout(self.box)
        lay.addWidget(inner)
        rp = QPushButton("Створити точку відновлення Windows")
        rp.clicked.connect(self._rp)
        lay.addWidget(rp)
        self.status = QLabel("")
        lay.addWidget(self.status)
        lay.addStretch(1)
        self._w: Worker | None = None
        self.reload()

    def showEvent(self, e: Any) -> None:  # noqa: N802
        self.reload()
        super().showEvent(e)

    def reload(self) -> None:
        while self.box.count():
            it = self.box.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        ops = self.opt.ledger.pending()
        if not ops:
            self.box.addWidget(QLabel("Немає змін, які можна скасувати."))
        for op in ops:
            row = QWidget()
            rl = QHBoxLayout(row)
            rl.addWidget(QLabel(f"#{op.id} {op.target}: {op.old_value} → {op.new_value}  ({op.timestamp[:19]})"), 1)
            b = QPushButton("Скасувати")
            b.clicked.connect(lambda _=False, i=op.id: self._undo(i))
            rl.addWidget(b)
            self.box.addWidget(row)

    def _undo(self, op_id: int) -> None:
        if confirm(self, "Restore", "Скасувати цю зміну?"):
            self.opt.revert(op_id)
            self.reload()
            self.on_change()

    def _rp(self) -> None:
        if not confirm(self, "Точка відновлення", "Створити точку відновлення Windows?"):
            return
        self.status.setText("Створення…")
        self._w = Worker(lambda _e: drivers.create_restore_point())
        self._w.done.connect(lambda ok: self.status.setText("Точку відновлення створено" if ok else "Не вдалося (потрібні права адміністратора, захист системи, ліміт: одна точка на 24 год)"))
        self._w.start()


PROFILES: dict[str, list[str]] = {k: v.tweaks for k, v in BUILTIN.items()}


class FirstSetupPage(QWidget):
    """Profile-based setup with a full preview before applying."""

    def __init__(self, opt: Optimizer, on_change: Any) -> None:
        super().__init__()
        self.opt = opt
        self.on_change = on_change
        lay = QVBoxLayout(self)
        lay.addWidget(header("Початкове налаштування", "Оберіть профіль, перегляньте зміни та застосуйте. Драйвери, оновлення й очищення — у відповідних розділах."))
        self.combo = QComboBox()
        self.combo.addItems(PROFILES)
        self.combo.currentTextChanged.connect(self.preview)
        lay.addWidget(self.combo)
        self.out = LogView()
        lay.addWidget(self.out, 1)
        self.btn = QPushButton("Застосувати профіль")
        self.btn.setObjectName("primary")
        self.btn.clicked.connect(self.apply)
        lay.addWidget(self.btn)
        self.preview(self.combo.currentText())

    def _pending(self) -> list[TweakState]:
        ids = PROFILES[self.combo.currentText()]
        return [s for s in (self.opt.state(t) for t in TWEAKS if t.id in ids) if not s.is_recommended and not s.tweak.read_only]

    def preview(self, _name: str = "") -> None:
        self.out.clear()
        items = self._pending()
        if not items:
            self.out.appendPlainText("Усі параметри цього профілю вже відповідають рекомендованим.")
        for s in items:
            self.out.appendPlainText(f"• {s.tweak.title}: {s.current} → {s.tweak.recommended}\n   {s.tweak.consequences}")
        self.btn.setEnabled(bool(items))

    def apply(self) -> None:
        items = self._pending()
        if not confirm(self, "Профіль", f"Буде змінено параметрів: {len(items)}. Початкові значення збережуться. Продовжити?"):
            return
        for s in items:
            self.opt.apply(s.tweak)
        self.on_change()
        self.preview()


class SettingsPage(QWidget):
    def __init__(self, settings: Settings) -> None:
        super().__init__()
        self.settings = settings
        lay = QVBoxLayout(self)
        lay.addWidget(header("Налаштування"))
        self.lang = QComboBox()
        self.lang.addItems(SUPPORTED_LANGUAGES)
        self.lang.setCurrentText(settings.language)
        self.level = QComboBox()
        self.level.addItems(["DEBUG", "INFO", "WARNING", "ERROR"])
        self.level.setCurrentText(settings.log_level)
        self.upd = QCheckBox("Автоматично перевіряти оновлення NEXUS")
        self.upd.setChecked(settings.check_updates)
        for label, wdg in (("Мова інтерфейсу (набуде чинності після перезапуску)", self.lang), ("Рівень журналу", self.level)):
            lay.addWidget(QLabel(label))
            lay.addWidget(wdg)
        lay.addWidget(self.upd)
        save = QPushButton("Зберегти")
        save.setObjectName("primary")
        save.clicked.connect(self._save)
        lay.addWidget(save)
        self.msg = QLabel("")
        lay.addWidget(self.msg)
        import platform
        ok = platform.system() == "Windows" and int(platform.version().split(".")[0]) >= 10 and platform.machine().endswith("64")
        lay.addWidget(QLabel(f"{APP_FULL_NAME} v{APP_VERSION} · Адміністратор: {'так' if is_admin() else 'ні'} · "
                             f"Сумісність (Windows 10/11 x64): {'так' if ok else 'ні'}"))
        lay.addStretch(1)

    def _save(self) -> None:
        self.settings.language = self.lang.currentText()
        self.settings.log_level = self.level.currentText()
        self.settings.check_updates = self.upd.isChecked()
        try:
            self.settings.save()
            self.msg.setText("Збережено")
        except (OSError, ValueError) as exc:
            self.msg.setText(f"Помилка: {exc}")


