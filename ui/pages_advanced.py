"""Smart Scan, Startup, Disk, Monitor, Registry, Gaming, Software Hub, Profiles, Cloud pages."""
from __future__ import annotations

import json
import os
import threading
from collections import deque
from pathlib import Path
from typing import Any

from PySide6.QtCore import QRectF, QTimer
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QFileDialog, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QMessageBox,
    QProgressBar, QPushButton, QSpinBox, QTabWidget, QVBoxLayout, QWidget,
)

from app.config import Settings, data_dir
from app.constants import APP_VERSION, PALETTE
from core import cloud, diagnostics, disk, gaming, intelligence, registry_studio, reports, startup, updater
from core.database import Database
from core.monitor import Sampler
from core.optimizer import TWEAKS, Optimizer
from core.profiles import Profile, ProfileError, ProfileStore, compare, export_profile, import_profile
from core.registry import WinRegistry
from core.software_manager import winget_args
from services.command_runner import CommandRunner
from ui.widgets.common import CommandPanel, LogView, TablePage, confirm, header
from ui.worker import Worker

NA = "Недоступно"


class SmartScanPage(QWidget):
    """Full scan with real step progress, cancellation, recommendations and report export."""

    def __init__(self, opt: Optimizer) -> None:
        super().__init__()
        self.opt = opt
        self._findings: list[diagnostics.Finding] = []
        self._cancel = threading.Event()
        self._w: Worker | None = None
        lay = QVBoxLayout(self)
        lay.addWidget(header("Smart Scan", "Перевірка не змінює систему. Результати можна експортувати в JSON/HTML."))
        row = QHBoxLayout()
        self.go = QPushButton("Почати скан")
        self.go.setObjectName("primary")
        self.stop = QPushButton("Скасувати")
        self.stop.setEnabled(False)
        self.js = QPushButton("Експорт JSON")
        self.ht = QPushButton("Експорт HTML")
        for b in (self.go, self.stop, self.js, self.ht):
            row.addWidget(b)
        self.js.setEnabled(False)
        self.ht.setEnabled(False)
        lay.addLayout(row)
        self.bar = QProgressBar()
        self.bar.setRange(0, 7)
        lay.addWidget(self.bar)
        self.status = QLabel("")
        self.status.setObjectName("muted")
        lay.addWidget(self.status)
        self.out = LogView()
        lay.addWidget(self.out, 1)
        self.go.clicked.connect(self.start)
        self.stop.clicked.connect(self._cancel.set)
        self.js.clicked.connect(lambda: self._export("json"))
        self.ht.clicked.connect(lambda: self._export("html"))

    def start(self) -> None:
        self._cancel.clear()
        self.out.clear()
        self.bar.setValue(0)
        self.go.setEnabled(False)
        self.stop.setEnabled(True)

        def job(emit: Any) -> list[diagnostics.Finding]:
            def step(msg: str) -> None:
                if self._cancel.is_set():
                    raise RuntimeError("Скасовано користувачем")
                emit(msg)
            return diagnostics.smart_scan(step)
        self._w = Worker(job)
        self._w.line.connect(lambda m: (self.status.setText(f"Перевірка: {m}…"), self.bar.setValue(self.bar.value() + 1)))
        self._w.done.connect(self._done)
        self._w.failed.connect(self._failed)
        self._w.start()

    def _failed(self, msg: str) -> None:
        self.go.setEnabled(True)
        self.stop.setEnabled(False)
        self.status.setText(msg)

    def _done(self, findings: list[diagnostics.Finding]) -> None:
        self._findings = findings
        self.go.setEnabled(True)
        self.stop.setEnabled(False)
        self.js.setEnabled(True)
        self.ht.setEnabled(True)
        self.bar.setValue(self.bar.maximum())
        score = intelligence.health_score(findings)
        self.status.setText(f"Оцінка стану: {score}/100 (100 − 15 за помилку − 5 за попередження)")
        recs = intelligence.recommendations(findings, self.opt.states())
        for kind, title in (("problem", "ВИЯВЛЕНІ ПРОБЛЕМИ"), ("optimization", "НЕОБОВ’ЯЗКОВІ ПОКРАЩЕННЯ")):
            self.out.appendPlainText(f"— {title} —")
            items = [r for r in recs if r.kind == kind]
            if not items:
                self.out.appendPlainText("  немає")
            for r in items:
                self.out.appendPlainText(f"• {r.title} [ризик: {r.risk}] — {r.condition}\n   Докази: {r.evidence}\n   Рішення: {r.solution}\n"
                                         f"   Права адміністратора: {'так' if r.admin_required else 'ні'} · Відновлення: {'так' if r.restorable else 'ні'}")

    def _export(self, kind: str) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "Експорт", f"nexus-report.{kind}", f"*.{kind}")
        if path:
            (reports.export_json if kind == "json" else reports.export_html)(self._findings, Path(path))
            self.status.setText(f"Збережено: {path}")


class StartupPage(QWidget):
    def __init__(self, opt: Optimizer) -> None:
        super().__init__()
        self.opt = opt
        self._reg = WinRegistry()
        self._entries: list[startup.StartupEntry] = []
        self._w: Worker | None = None
        lay = QVBoxLayout(self)
        tabs = QTabWidget()
        lay.addWidget(tabs)
        page = QWidget()
        pl = QVBoxLayout(page)
        self.table = TablePage("Автозавантаження", "Вимкнення оборотне (механізм StartupApproved); записи не видаляються. HKLM потребує прав адміністратора.",
                               [("Назва", "name"), ("Команда", "command"), ("Розташування", "location"), ("Увімкнено", "enabled")], self._load)
        pl.addWidget(self.table, 1)
        row = QHBoxLayout()
        for text, fn in (("Вимкнути", lambda: self._toggle(False)), ("Увімкнути", lambda: self._toggle(True)), ("Перевірити підпис", self._sig)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            row.addWidget(b)
        self.msg = QLabel("")
        row.addWidget(self.msg, 1)
        pl.addLayout(row)
        tabs.addTab(page, "Записи Run")
        tabs.addTab(TablePage("Заплановані завдання", "Завдання, що запускаються при вході/старті (лише перегляд).",
                              [("Завдання", "TaskName"), ("Шлях", "TaskPath"), ("Стан", "State")], startup.scheduled_tasks), "Завдання")

    def _load(self) -> list[dict[str, Any]]:
        self._entries = startup.list_entries(self._reg)
        return [{"name": e.name, "command": e.command, "location": e.location, "enabled": "так" if e.enabled else "ні"} for e in self._entries]

    def _selected(self) -> startup.StartupEntry | None:
        r = self.table.table.currentRow()
        if r < 0:
            return None
        name, loc = self.table.table.item(r, 0).text(), self.table.table.item(r, 2).text()
        return next((e for e in self._entries if e.name == name and e.location == loc), None)

    def _toggle(self, enabled: bool) -> None:
        e = self._selected()
        if not e or not confirm(self, "Автозавантаження", f"{'Увімкнути' if enabled else 'Вимкнути'} «{e.name}»?"):
            return
        try:
            startup.set_enabled(self._reg, self.opt.ledger, e, enabled)
            self.msg.setText("Готово")
            self.table.load()
        except OSError as exc:
            self.msg.setText(f"Помилка: {exc} (потрібні права адміністратора?)")

    def _sig(self) -> None:
        e = self._selected()
        if e:
            self.msg.setText("Перевірка підпису…")
            self._w = Worker(lambda _x: startup.signature_status(e.exe))
            self._w.done.connect(lambda r: self.msg.setText(f"Підпис: {r['status']} {r['publisher']}"))
            self._w.start()


def _path_tab(title: str, subtitle: str, loader: Any, cols: list[tuple[str, str]]) -> QWidget:
    w = QWidget()
    lay = QVBoxLayout(w)
    edit = QLineEdit(str(Path.home()))
    lay.addWidget(edit)
    lay.addWidget(TablePage(title, subtitle, cols, lambda: loader(Path(edit.text()))), 1)
    return w


class DiskPage(QWidget):
    def __init__(self) -> None:
        super().__init__()
        lay = QVBoxLayout(self)
        tabs = QTabWidget()
        lay.addWidget(tabs)
        tabs.addTab(TablePage("Диски", "Тип визначається за даними Windows. Відсутність SMART-даних НЕ означає несправність диска.",
                              [("Модель", "FriendlyName"), ("Тип", "Type"), ("Шина", "BusType"), ("Розмір", "Size"), ("Здоров’я", "Health"), ("Стан", "Operational")], disk.physical_disks), "Диски")
        tabs.addTab(TablePage("SMART / лічильники", "Порожньо = дані недоступні (драйвер/права), а не поломка.",
                              [("Диск", "Disk"), ("Температура", "Temperature"), ("Знос %", "Wear"), ("Годин роботи", "PowerOnHours"), ("Помилки читання", "ReadErrors")], disk.reliability), "SMART")
        tabs.addTab(_path_tab("Великі файли", "Лише перегляд: NEXUS нічого не видаляє.", lambda p: [{"size": f"{s / 1e6:.0f} МБ", "path": str(f)} for s, f in disk.large_files(p)],
                              [("Розмір", "size"), ("Шлях", "path")]), "Великі файли")
        tabs.addTab(_path_tab("Дублікати", "Групи однакових файлів (≥1 МБ). Автоматично нічого не видаляється.",
                              lambda p: [{"group": i + 1, "path": str(f)} for i, g in enumerate(disk.find_duplicates(p)) for f in g], [("Група", "group"), ("Шлях", "path")]), "Дублікати")
        opt = CommandPanel([("Оптимізувати диск", "defrag /O: Windows сам обирає TRIM для SSD або дефрагментацію для HDD.", lambda h="C": disk.optimize_args(h or "C"))], host_input=True)
        opt.host.setPlaceholderText("Літера диска (наприклад, C)")
        tabs.addTab(opt, "Оптимізація")


class ChartWidget(QWidget):
    """Minimal line chart for 0–100 % series."""

    def __init__(self) -> None:
        super().__init__()
        self.setMinimumHeight(180)
        self.series: dict[str, tuple[deque[float], str]] = {}

    def paintEvent(self, _e: Any) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(8, 8, -8, -8)
        p.setPen(QPen(QColor("#2f3a42")))
        for i in range(5):
            y = r.top() + r.height() * i / 4
            p.drawLine(r.left(), y, r.right(), y)
        for vals, color in self.series.values():
            if len(vals) < 2:
                continue
            p.setPen(QPen(QColor(color), 2))
            n = vals.maxlen or len(vals)
            pts = [(r.right() - (len(vals) - 1 - i) * r.width() / (n - 1), r.bottom() - r.height() * v / 100) for i, v in enumerate(vals)]
            for a, b in zip(pts, pts[1:], strict=False):
                p.drawLine(a[0], a[1], b[0], b[1])


class MonitorPage(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.sampler = Sampler(120)
        lay = QVBoxLayout(self)
        lay.addWidget(header("Моніторинг заліза", "Реальні дані psutil. Недоступні датчики показуються як «Недоступно»."))
        row = QHBoxLayout()
        self.interval = QComboBox()
        self.interval.addItems(["1", "2", "5"])
        self.interval.setCurrentText("2")
        self.interval.currentTextChanged.connect(self._reset)
        self.toggle = QPushButton("Старт")
        self.toggle.setObjectName("primary")
        self.toggle.clicked.connect(self._flip)
        row.addWidget(QLabel("Інтервал, с:"))
        row.addWidget(self.interval)
        row.addWidget(self.toggle)
        row.addStretch(1)
        lay.addLayout(row)
        self.chart = ChartWidget()
        self.chart.series = {"cpu": (deque(maxlen=120), PALETTE["accent"]), "ram": (deque(maxlen=120), PALETTE["warning"])}
        lay.addWidget(self.chart)
        self.info = QLabel("CPU — зелений, RAM — жовтий")
        self.info.setWordWrap(True)
        lay.addWidget(self.info)
        lay.addStretch(1)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)

    def _flip(self) -> None:
        if self.timer.isActive():
            self.timer.stop()
            self.toggle.setText("Старт")
        else:
            self.timer.start(int(self.interval.currentText()) * 1000)
            self.toggle.setText("Стоп")

    def _reset(self) -> None:
        if self.timer.isActive():
            self.timer.start(int(self.interval.currentText()) * 1000)

    def _tick(self) -> None:
        s = self.sampler.sample()
        self.chart.series["cpu"][0].append(s.cpu)
        self.chart.series["ram"][0].append(s.ram)
        self.chart.update()
        mb = 1024 * 1024
        self.info.setText(f"CPU {s.cpu:.0f}% · RAM {s.ram:.0f}% · Частота CPU: {f'{s.cpu_mhz:.0f} МГц' if s.cpu_mhz else NA} · "
                          f"Температура CPU: {f'{s.cpu_temp:.0f} °C' if s.cpu_temp is not None else NA} · Вентилятори: {NA}\n"
                          f"Диск: читання {s.disk_read_bps / mb:.1f} МБ/с, запис {s.disk_write_bps / mb:.1f} МБ/с · "
                          f"Мережа: ↑ {s.net_up_bps / mb:.2f} МБ/с ↓ {s.net_down_bps / mb:.2f} МБ/с · GPU: {NA}")


class RegistryPage(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.reg = WinRegistry()
        self._w: Worker | None = None
        lay = QVBoxLayout(self)
        lay.addWidget(header("Registry Studio", "Перегляд, пошук та експорт .reg. Критичні розділи захищені. Зміни — лише через задокументовані параметри в «Оптимізації»."))
        self.key = QLineEdit("HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run")
        lay.addWidget(self.key)
        row = QHBoxLayout()
        self.q = QLineEdit()
        self.q.setPlaceholderText("Пошук значень у цьому розділі…")
        for text, fn in (("Переглянути", self.browse), ("Пошук", self.find), ("Експорт .reg", self.export)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            row.addWidget(b)
        row.insertWidget(2, self.q, 1)
        lay.addLayout(row)
        self.status = QLabel("")
        self.status.setObjectName("muted")
        lay.addWidget(self.status)
        self.out = LogView()
        lay.addWidget(self.out, 1)

    def _guard(self) -> str | None:
        try:
            k = registry_studio.validate_key(self.key.text())
            if registry_studio.is_protected(k):
                raise PermissionError("Захищений розділ реєстру")
            return k
        except (ValueError, PermissionError) as exc:
            self.status.setText(f"Помилка: {exc}")
            return None

    def browse(self) -> None:
        k = self._guard()
        if k:
            self.out.clear()
            for s in self.reg.list_subkeys(k):  # type: ignore[attr-defined]
                self.out.appendPlainText(f"[ключ] {s}")
            for n, v in self.reg.list_values(k).items():
                self.out.appendPlainText(f"{n or '(За замовчуванням)'} = {v!r} ({type(v).__name__})")

    def find(self) -> None:
        k = self._guard()
        if k and self.q.text():
            self.out.clear()
            for key, n, v in registry_studio.search(self.reg, k, self.q.text()):
                self.out.appendPlainText(f"{key} :: {n} = {v!r}")

    def export(self) -> None:
        k = self._guard()
        if not k:
            return
        path, _ = QFileDialog.getSaveFileName(self, "Експорт", "backup.reg", "*.reg")
        if path and confirm(self, "Експорт", f"Експортувати {k} у {path}?"):
            args = registry_studio.export_args(k, Path(path))
            self._w = Worker(lambda _e: CommandRunner().run(args, timeout=120))
            self._w.done.connect(lambda r: self.status.setText("Експортовано" if r.ok else f"Помилка: {r.output}"))
            self._w.start()


class GamingPage(QWidget):
    def __init__(self, db: Database, tweak_page: QWidget) -> None:
        super().__init__()
        self.db = db
        self._w: Worker | None = None
        lay = QVBoxLayout(self)
        tabs = QTabWidget()
        lay.addWidget(tabs)
        tabs.addTab(tweak_page, "Налаштування Windows")
        lib = QWidget()
        ll = QVBoxLayout(lib)
        default = Path(os.environ.get("ProgramFiles(x86)", "C:\\Program Files (x86)")) / "Steam"
        self.steam = QLineEdit(str(default))
        ll.addWidget(self.steam)
        ll.addWidget(TablePage("Ігри Steam", "Виявлення за маніфестами Steam. Файли ігор NEXUS не змінює; параметри запуску не вигадуються.",
                               [("Гра", "name"), ("AppID", "appid"), ("Папка", "installdir"), ("Бібліотека", "library")],
                               lambda: gaming.installed_games(Path(self.steam.text()))), 1)
        tabs.addTab(lib, "Бібліотека")
        bench = QWidget()
        bl = QVBoxLayout(bench)
        bl.addWidget(QLabel(gaming.LIMITATION))
        row = QHBoxLayout()
        self.name = QLineEdit("Тест")
        self.secs = QSpinBox()
        self.secs.setRange(5, 600)
        self.secs.setValue(30)
        self.run = QPushButton("Запустити вимірювання")
        self.run.setObjectName("primary")
        self.cmp = QPushButton("Порівняти два останні")
        for x in (self.name, self.secs, self.run, self.cmp):
            row.addWidget(x)
        bl.addLayout(row)
        self.bar = QProgressBar()
        self.bar.setRange(0, 100)
        bl.addWidget(self.bar)
        self.res = LogView()
        bl.addWidget(self.res, 1)
        self.run.clicked.connect(self._run)
        self.cmp.clicked.connect(self._compare)
        tabs.addTab(bench, "Бенчмарк")

    def _run(self) -> None:
        self.run.setEnabled(False)
        name, secs = self.name.text() or "Тест", self.secs.value()
        # Worker uses its own DB connection (SQLite connections are thread-bound).
        path = self.db.path

        def job(emit: Any) -> dict[str, object]:
            return gaming.run_benchmark(Database(path), name, secs, progress=lambda p: emit(str(p)))
        self._w = Worker(job)
        self._w.line.connect(lambda p: self.bar.setValue(int(float(p) * 100)))
        self._w.done.connect(lambda r: (self.run.setEnabled(True), self.res.appendPlainText(
            f"{r['name']}: CPU середнє {r['cpu_avg']}% (макс {r['cpu_max']}%), RAM середнє {r['ram_avg']}% · {r['seconds']} с")))
        self._w.failed.connect(lambda m: (self.run.setEnabled(True), self.res.appendPlainText(f"Помилка: {m}")))
        self._w.start()

    def _compare(self) -> None:
        rows = self.db.conn.execute("SELECT ts,data FROM benchmark_results ORDER BY id DESC LIMIT 2").fetchall()
        if len(rows) < 2:
            self.res.appendPlainText("Потрібно щонайменше два вимірювання.")
            return
        after, before = json.loads(rows[0][1]), json.loads(rows[1][1])
        self.res.appendPlainText(f"Було ({rows[1][0]}) → Стало ({rows[0][0]}): {gaming.compare(before, after)} (різниця; умови вимірювань можуть відрізнятися)")


class SoftwareHubPage(QWidget):
    def __init__(self, client: cloud.CloudClient) -> None:
        super().__init__()
        lay = QVBoxLayout(self)
        lay.addWidget(header("Software Hub", "Каталог з офіційними ідентифікаторами winget. Перед кожною дією показується команда."))
        self.panel = CommandPanel([("Встановити", "winget install", lambda h="": winget_args("install", h)),
                                   ("Оновити", "winget upgrade", lambda h="": winget_args("upgrade", h)),
                                   ("Видалити", "winget uninstall", lambda h="": winget_args("uninstall", h)),
                                   ("Пошук", "winget search", lambda h="": winget_args("search", h))], host_input=True)
        self.panel.host.setPlaceholderText("ID пакета — клікніть рядок каталогу")
        self.tp = TablePage("Каталог", "", [("Категорія", "category"), ("Назва", "name"), ("ID winget", "id"), ("Видавець", "publisher")], client.software_catalog)
        self.tp.table.cellClicked.connect(lambda r, _c: self.panel.host.setText(self.tp.table.item(r, 2).text()))
        lay.addWidget(self.tp, 1)
        lay.addWidget(self.panel, 1)
        self.tp.load()


class ProfilesPage(QWidget):
    def __init__(self, store: ProfileStore, opt: Optimizer, on_change: Any) -> None:
        super().__init__()
        self.store, self.opt, self.on_change = store, opt, on_change
        lay = QVBoxLayout(self)
        lay.addWidget(header("Профілі", "Профілі — декларативні списки дозволених параметрів. Імпорт ніколи не виконує код."))
        self.combo, self.other = QComboBox(), QComboBox()
        lay.addWidget(self.combo)
        row = QHBoxLayout()
        for text, fn in (("Застосувати", self.apply), ("Дублювати", self.dup), ("Перейменувати", self.ren), ("Видалити", self.rm), ("Експорт", self.exp), ("Імпорт", self.imp)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            row.addWidget(b)
        lay.addLayout(row)
        crow = QHBoxLayout()
        crow.addWidget(QLabel("Порівняти з:"))
        crow.addWidget(self.other)
        cb = QPushButton("Порівняти")
        cb.clicked.connect(self.cmp)
        crow.addWidget(cb)
        lay.addLayout(crow)
        self.out = LogView()
        lay.addWidget(self.out, 1)
        self.reload()

    def reload(self) -> None:
        names = list(self.store.all())
        for c in (self.combo, self.other):
            cur = c.currentText()
            c.clear()
            c.addItems(names)
            if cur in names:
                c.setCurrentText(cur)

    def _cur(self) -> Profile:
        return self.store.all()[self.combo.currentText()]

    def _err(self, exc: Exception) -> None:
        QMessageBox.warning(self, "Профіль", str(exc))

    def apply(self) -> None:
        p = self._cur()
        todo = [s for s in (self.opt.state(t) for t in TWEAKS if t.id in p.tweaks) if not s.is_recommended and not s.tweak.read_only]
        if not todo:
            self.out.setPlainText("Усі параметри вже відповідають профілю.")
            return
        text = "\n".join(f"• {s.tweak.title}: {s.current} → {s.tweak.recommended}" for s in todo)
        if confirm(self, p.name, f"Буде змінено:\n{text}\n\nПочаткові значення збережуться. Продовжити?"):
            for s in todo:
                self.opt.apply(s.tweak)
            self.out.setPlainText(f"Застосовано змін: {len(todo)}. Скасування — у Restore Center.")
            self.on_change()

    def dup(self) -> None:
        n, ok = QInputDialog.getText(self, "Дублювати", "Нова назва:")
        if ok:
            try:
                self.store.duplicate(self.combo.currentText(), n)
                self.reload()
            except (ProfileError, KeyError) as exc:
                self._err(exc)

    def ren(self) -> None:
        n, ok = QInputDialog.getText(self, "Перейменувати", "Нова назва:")
        if ok:
            try:
                self.store.rename(self.combo.currentText(), n)
                self.reload()
            except (ProfileError, KeyError) as exc:
                self._err(exc)

    def rm(self) -> None:
        try:
            if confirm(self, "Видалити", "Видалити профіль?"):
                self.store.delete(self.combo.currentText())
                self.reload()
        except ProfileError as exc:
            self._err(exc)

    def exp(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "Експорт", f"{self.combo.currentText()}.json", "*.json")
        if path:
            Path(path).write_text(export_profile(self._cur()), encoding="utf-8")

    def imp(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Імпорт", "", "*.json")
        if path:
            try:
                self.store.save(import_profile(Path(path).read_text(encoding="utf-8")))
                self.reload()
            except (ProfileError, OSError) as exc:
                self._err(exc)

    def cmp(self) -> None:
        d = compare(self._cur(), self.store.all()[self.other.currentText()])
        self.out.setPlainText(f"Лише в «{self.combo.currentText()}»: {d['only_a']}\nЛише в «{self.other.currentText()}»: {d['only_b']}\nСпільні: {d['common']}")


class CloudPage(QWidget):
    """Privacy-first cloud + NEXUS Update."""

    def __init__(self, settings: Settings) -> None:
        super().__init__()
        self.settings = settings
        self._w: Worker | None = None
        self._url = self._sha = None
        lay = QVBoxLayout(self)
        lay.addWidget(header("NEXUS Cloud та оновлення", "Хмара вимкнена за замовчуванням. Жодної телеметрії, облікових записів чи вивантаження файлів і звітів."))
        self.cloud = QCheckBox("Дозволити хмарні метадані каталогу (потрібен HTTPS-ендпоінт; зараз працює локальний каталог)")
        self.cloud.setChecked(settings.cloud_enabled)
        self.cloud.toggled.connect(self._save)
        self.repo = QLineEdit(settings.update_repo)
        self.repo.setPlaceholderText("GitHub-репозиторій для оновлень: власник/назва")
        lay.addWidget(self.cloud)
        lay.addWidget(self.repo)
        row = QHBoxLayout()
        self.chk = QPushButton("Перевірити оновлення")
        self.dl = QPushButton("Завантажити та перевірити хеш")
        self.dl.setEnabled(False)
        row.addWidget(self.chk)
        row.addWidget(self.dl)
        lay.addLayout(row)
        self.out = LogView()
        lay.addWidget(self.out, 1)
        self.chk.clicked.connect(self._check)
        self.dl.clicked.connect(self._download)
        self.out.appendPlainText(f"Поточна версія: {APP_VERSION}. Встановлення оновлення — вручну після успішної перевірки SHA-256; автоматичного запуску немає.")

    def _save(self) -> None:
        self.settings.cloud_enabled = self.cloud.isChecked()
        self.settings.update_repo = self.repo.text().strip()
        self.settings.save()

    def _check(self) -> None:
        self._save()

        def job(_e: Any) -> tuple[dict[str, Any], str, str | None]:
            rel = updater.latest_release(self.settings.update_repo)
            url, sha = updater.pick_asset(rel)
            return rel, url, sha
        self._w = Worker(job)
        self._w.done.connect(self._checked)
        self._w.failed.connect(lambda m: self.out.appendPlainText(f"Помилка: {m}"))
        self._w.start()

    def _checked(self, r: tuple[dict[str, Any], str, str | None]) -> None:
        rel, self._url, self._sha = r
        tag = str(rel.get("tag_name", ""))
        if updater.is_newer(APP_VERSION, tag):
            self.out.appendPlainText(f"Доступна версія {tag}.\n{str(rel.get('body', ''))[:800]}")
            self.dl.setEnabled(bool(self._sha))
            if not self._sha:
                self.out.appendPlainText("У релізі немає SHA256SUMS.txt — завантаження заблоковано (непідтверджені оновлення не приймаються).")
        else:
            self.out.appendPlainText("У вас остання версія.")

    def _download(self) -> None:
        url, sha = self._url, self._sha
        dest = data_dir() / "updates"
        dest.mkdir(exist_ok=True)
        target = dest / "NEXUS-Portable.zip"

        def job(_e: Any) -> bool:
            updater.download(str(url), target)
            return updater.verify(target, sha)
        self._w = Worker(job)
        self._w.done.connect(lambda ok: self.out.appendPlainText(f"Хеш збігся. Файл: {target}" if ok else "Хеш НЕ збігся — файл відхилено."))
        self._w.failed.connect(lambda m: self.out.appendPlainText(f"Помилка: {m}"))
        self._w.start()

