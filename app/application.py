"""Application bootstrap (UI is attached in Stage 2)."""
from __future__ import annotations

import logging

from app.config import Settings, data_dir
from app.constants import APP_FULL_NAME, APP_VERSION
from core.system_info import get_snapshot, is_admin
from services.logging_service import setup_logging

log = logging.getLogger(__name__)


def run() -> int:
    """Initialise settings and logging, then start the UI. Returns exit code."""
    settings = Settings.load()
    log_file = setup_logging(data_dir() / "logs", settings.log_level)
    snap = get_snapshot()
    log.info("%s v%s started; host=%s admin=%s", APP_FULL_NAME, APP_VERSION,
             snap.hostname, is_admin())
    log.info("Log file: %s", log_file)
    from PySide6.QtWidgets import QApplication

    from ui.main_window import MainWindow
    from ui.styles.theme import build_qss

    from app.i18n import Translator
    from core.database import Database

    qt = QApplication.instance() or QApplication([])
    qt.setStyleSheet(build_qss())
    db = Database(data_dir() / "nexus.db")
    window = MainWindow(settings, Translator(settings.language), db)
    window.show()
    return int(qt.exec())
