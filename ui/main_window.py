"""Main window: 17 sections, sidebar, top bar, status bar."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QListWidget, QMainWindow, QStackedWidget, QTabWidget, QVBoxLayout, QWidget,
)

from app.config import Settings, data_dir
from app.constants import APP_FULL_NAME, APP_VERSION
from app.i18n import Translator
from app.paths import is_portable, resource_dir
from core import cloud
from core.backup import Ledger
from core.database import Database
from core.optimizer import Optimizer
from core.profiles import ProfileStore
from core.registry import WinRegistry
from core.system_info import get_snapshot, is_admin
from ui import pages, pages_advanced as adv


def _tabs(*items: tuple[str, QWidget]) -> QWidget:
    t = QTabWidget()
    for name, w in items:
        t.addTab(w, name)
    return t


class MainWindow(QMainWindow):
    def __init__(self, settings: Settings, tr: Translator, db: Database) -> None:
        super().__init__()
        self.tr_, self.db = tr, db
        self.setWindowTitle(f"{APP_FULL_NAME} {APP_VERSION}")
        self.resize(1320, 820)
        opt = Optimizer(WinRegistry(), Ledger(data_dir() / "ledger.json"))
        self.opt_pages: list[pages.OptimizerPage] = []

        def refresh() -> None:
            for p in self.opt_pages:
                p.build()

        def optp(cats: tuple[str, ...]) -> pages.OptimizerPage:
            p = pages.OptimizerPage(opt, cats)
            self.opt_pages.append(p)
            return p

        store = ProfileStore(db)
        client = cloud.CloudClient(db, cloud.LocalProvider(resource_dir() / "catalog" / "software.json"))
        t = tr.t
        entries: list[tuple[str, QWidget]] = [
            (t("nav.dashboard"), pages.DashboardPage()),
            (t("nav.smartscan"), adv.SmartScanPage(opt)),
            (t("nav.optimization"), _tabs(("Налаштування", optp(("Performance", "Privacy", "Storage"))), (t("nav.profiles"), adv.ProfilesPage(store, opt, refresh)))),
            (t("nav.drivers"), pages.DriversPage()),
            (t("nav.gaming"), adv.GamingPage(db, optp(("Gaming",)))),
            (t("nav.hwmonitor"), adv.MonitorPage()),
            (t("nav.setup"), pages.FirstSetupPage(opt, refresh)),
            (t("nav.software"), _tabs(("Каталог", adv.SoftwareHubPage(client)), ("Встановлені / winget", pages.software_page()))),
            (t("nav.disk"), adv.DiskPage()),
            (t("nav.security"), pages.security_page()),
            (t("nav.repair"), _tabs(("Ремонт", pages.repair_page()), ("Windows Update", pages.updates_page()))),
            (t("nav.network"), pages.network_page()),
            (t("nav.startup"), adv.StartupPage(opt)),
            (t("nav.registry"), adv.RegistryPage()),
            (t("nav.restore"), pages.RestorePage(opt, refresh)),
            (t("nav.cloud"), adv.CloudPage(settings)),
            (t("nav.settings"), pages.SettingsPage(settings)),
        ]
        root = QWidget()
        root.setObjectName("root")
        outer = QHBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self.nav = QListWidget()
        self.nav.setObjectName("nav")
        self.stack = QStackedWidget()
        for name, widget in entries:
            self.nav.addItem(name)
            holder = QWidget()
            hl = QVBoxLayout(holder)
            hl.setContentsMargins(24, 20, 24, 12)
            hl.addWidget(widget)
            self.stack.addWidget(holder)
        self.nav.currentRowChanged.connect(self.stack.setCurrentIndex)
        self.nav.setCurrentRow(0)
        outer.addWidget(self.nav)
        right = QVBoxLayout()
        right.setSpacing(0)
        top = QFrame()
        top.setObjectName("topbar")
        tl = QHBoxLayout(top)
        tl.addWidget(QLabel(f"<b>{APP_FULL_NAME}</b> · {t('app.tagline')}"))
        tl.addStretch(1)
        tl.addWidget(QLabel(f"{get_snapshot().hostname} · {'Адміністратор' if is_admin() else 'Звичайний режим'}"))
        right.addWidget(top)
        right.addWidget(self.stack, 1)
        outer.addLayout(right, 1)
        self.setCentralWidget(root)
        mode = "Portable" if is_portable() else "Installed"
        note = " · база відновлена після пошкодження" if db.recovered else ""
        self.statusBar().showMessage(f"v{APP_VERSION} · {mode} · дані: {Path(data_dir())}{note}")
