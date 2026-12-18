"""Background worker so the UI never blocks."""
from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QThread, Signal

log = logging.getLogger(__name__)


class Worker(QThread):
    """Runs fn(emit) in a thread. `emit(str)` streams text lines to the UI."""

    line = Signal(str)
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, fn: Callable[[Callable[[str], None]], Any]) -> None:
        super().__init__()
        self._fn = fn

    def run(self) -> None:  # noqa: D401
        try:
            self.done.emit(self._fn(self.line.emit))
        except Exception as exc:  # noqa: BLE001 - surfaced to the user and logged
            log.exception("Worker failed")
            self.failed.emit(str(exc))
