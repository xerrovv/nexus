"""Operation ledger: every change records its original value so it can be reverted."""
from __future__ import annotations

import json
import logging
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path

log = logging.getLogger(__name__)


@dataclass
class Operation:
    """One reversible change."""

    id: int
    kind: str  # e.g. "registry", "service", "powercfg"
    target: str
    old_value: str | None
    new_value: str | None
    timestamp: str = field(default_factory=lambda: datetime.now(UTC).isoformat())
    reverted: bool = False


class Ledger:
    """JSON-backed history of applied operations."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self._ops: list[Operation] = self._load()

    def _load(self) -> list[Operation]:
        try:
            return [Operation(**item) for item in json.loads(self.path.read_text("utf-8"))]
        except (OSError, ValueError, TypeError):
            return []

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps([asdict(o) for o in self._ops], indent=2), "utf-8")

    def record(self, kind: str, target: str, old: str | None, new: str | None) -> Operation:
        """Store the original value BEFORE the change is applied."""
        op = Operation(len(self._ops) + 1, kind, target, old, new)
        self._ops.append(op)
        self._save()
        log.info("Recorded operation %s %s", op.id, target)
        return op

    def pending(self) -> list[Operation]:
        """Operations that can still be reverted."""
        return [o for o in self._ops if not o.reverted]

    def mark_reverted(self, op_id: int) -> None:
        """Flag an operation as reverted."""
        for op in self._ops:
            if op.id == op_id:
                op.reverted = True
                self._save()
                return
        raise KeyError(op_id)
