"""Reusable widgets: confirmation, command panel, table page."""
from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any

from PySide6.QtWidgets import (
    QAbstractItemView, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPlainTextEdit,
    QProgressBar, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from services.command_runner import CommandRunner
from ui.worker import Worker


def confirm(parent: QWidget, title: str, text: str) -> bool:
    """Ask the user to confirm an action, showing exactly what will happen."""
    box = QMessageBox(parent)
    box.setWindowTitle(title)
    box.setText(text)
    box.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel)
    box.setDefaultButton(QMessageBox.StandardButton.Cancel)
    return box.exec() == QMessageBox.StandardButton.Yes


def header(title: str, subtitle: str = "") -> QWidget:
    w = QWidget()
    lay = QVBoxLayout(w)
    lay.setContentsMargins(0, 0, 0, 8)
    t = QLabel(title)
    t.setObjectName("h1")
    lay.addWidget(t)
    if subtitle:
        s = QLabel(subtitle)
        s.setObjectName("muted")
        s.setWordWrap(True)
        lay.addWidget(s)
    return w


class LogView(QPlainTextEdit):
    """Read-only log with a line cap."""

    def __init__(self) -> None:
        super().__init__()
        self.setReadOnly(True)
        self.setMaximumBlockCount(5000)
        self.setStyleSheet("font-family: Consolas, monospace;")


class CommandPanel(QWidget):
    """Buttons that run fixed commands with confirmation, live log and cancel.

    Progress is indeterminate (a moving bar) because most tools expose no percentage."""

    def __init__(self, actions: Sequence[tuple[str, str, Callable[[], list[str]]]],
                 host_input: bool = False) -> None:
        super().__init__()
        self._runner = CommandRunner()
        self._worker: Worker | None = None
        lay = QVBoxLayout(self)
        self._host_mode = host_input
        self.host = QLineEdit()
        self.host.setPlaceholderText("Хост або IP (наприклад, 1.1.1.1)")
        self.host.setVisible(host_input)
        lay.addWidget(self.host)
        row = QHBoxLayout()
        self._buttons: list[QPushButton] = []
        for title, tip, make_args in actions:
            b = QPushButton(title)
            b.setToolTip(tip)
            b.clicked.connect(lambda _=False, t=title, d=tip, m=make_args: self._start(t, d, m))
            row.addWidget(b)
            self._buttons.append(b)
        self.cancel = QPushButton("Скасувати")
        self.cancel.setEnabled(False)
        self.cancel.clicked.connect(self._runner.cancel)
        row.addWidget(self.cancel)
        lay.addLayout(row)
        self.bar = QProgressBar()
        self.bar.setRange(0, 1)
        self.bar.setValue(0)
        lay.addWidget(self.bar)
        self.status = QLabel("")
        self.status.setObjectName("muted")
        lay.addWidget(self.status)
        self.log = LogView()
        lay.addWidget(self.log, 1)

    def _set_busy(self, busy: bool) -> None:
        for b in self._buttons:
            b.setEnabled(not busy)
        self.cancel.setEnabled(busy)
        self.bar.setRange(0, 0 if busy else 1)
        self.bar.setValue(0)

    def _start(self, title: str, desc: str, make_args: Callable[[], list[str]]) -> None:
        try:
            args = make_args() if not self._host_mode else make_args_with_host(make_args, self.host.text().strip())
        except ValueError as exc:
            self.status.setText(f"Помилка: {exc}")
            return
        if not confirm(self, title, f"{desc}\n\nКоманда:\n{' '.join(args)}\n\nВиконати?"):
            return
        self.log.clear()
        self._set_busy(True)
        self.status.setText(f"Виконується: {title}")
        self._worker = Worker(lambda emit: self._runner.run(args, timeout=3600, on_line=emit))
        self._worker.line.connect(self.log.appendPlainText)
        self._worker.done.connect(lambda r: self._finish(title, r))
        self._worker.failed.connect(lambda m: (self._set_busy(False), self.status.setText(f"Помилка: {m}")))
        self._worker.start()

    def _finish(self, title: str, res: Any) -> None:
        self._set_busy(False)
        if res.cancelled:
            self.status.setText(f"{title}: скасовано")
        elif res.timed_out:
            self.status.setText(f"{title}: перевищено час очікування")
        elif res.ok:
            self.status.setText(f"{title}: успішно")
        else:
            self.status.setText(f"{title}: завершено з кодом {res.returncode} (див. лог)")


def make_args_with_host(make_args: Callable[..., list[str]], host: str) -> list[str]:
    """Call an argument builder that takes a host; builders without params are called plain."""
    try:
        return make_args(host)
    except TypeError:
        return make_args()


class TablePage(QWidget):
    """Loads rows in the background into a filterable table."""

    def __init__(self, title: str, subtitle: str, columns: Sequence[tuple[str, str]],
                 loader: Callable[[], list[dict[str, Any]]]) -> None:
        super().__init__()
        self._cols = list(columns)
        self._loader = loader
        self._rows: list[dict[str, Any]] = []
        self._worker: Worker | None = None
        lay = QVBoxLayout(self)
        lay.addWidget(header(title, subtitle))
        top = QHBoxLayout()
        self.refresh = QPushButton("Оновити")
        self.refresh.setObjectName("primary")
        self.refresh.clicked.connect(self.load)
        self.filter = QLineEdit()
        self.filter.setPlaceholderText("Пошук…")
        self.filter.textChanged.connect(self._render)
        top.addWidget(self.refresh)
        top.addWidget(self.filter, 1)
        lay.addLayout(top)
        self.status = QLabel("Натисніть «Оновити», щоб завантажити дані.")
        self.status.setObjectName("muted")
        lay.addWidget(self.status)
        self.table = QTableWidget(0, len(self._cols))
        self.table.setHorizontalHeaderLabels([c[0] for c in self._cols])
        self.table.setAlternatingRowColors(True)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setSortingEnabled(True)
        lay.addWidget(self.table, 1)

    def load(self) -> None:
        self.refresh.setEnabled(False)
        self.status.setText("Завантаження…")
        self._worker = Worker(lambda _emit: self._loader())
        self._worker.done.connect(self._loaded)
        self._worker.failed.connect(lambda m: (self.refresh.setEnabled(True), self.status.setText(f"Помилка: {m}")))
        self._worker.start()

    def _loaded(self, rows: list[dict[str, Any]]) -> None:
        self._rows = rows
        self.refresh.setEnabled(True)
        self._render()
        if not rows:
            self.status.setText("Даних немає (або потрібні права адміністратора).")

    def _render(self) -> None:
        q = self.filter.text().lower()
        rows = [r for r in self._rows if not q or q in " ".join(str(r.get(k, "")) for _, k in self._cols).lower()]
        self.table.setSortingEnabled(False)
        self.table.setRowCount(len(rows))
        for i, r in enumerate(rows):
            for j, (_, key) in enumerate(self._cols):
                self.table.setItem(i, j, QTableWidgetItem("" if r.get(key) is None else str(r.get(key))))
        self.table.setSortingEnabled(True)
        self.table.resizeColumnsToContents()
        if rows:
            self.status.setText(f"Записів: {len(rows)}")
