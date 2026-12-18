"""Rule-based analysis: findings → recommendations and a transparent health score.

Health score (documented): start at 100; each 'error' finding −15, each 'warning' −5; minimum 0.
Only detected conditions affect the score; optional optimizations never do."""
from __future__ import annotations

from dataclasses import dataclass

from core.diagnostics import Finding
from core.optimizer import TweakState

PENALTY = {"error": 15, "warning": 5, "ok": 0}
ADMIN_AREAS = {"Драйвери", "Служби оновлення"}


@dataclass(frozen=True)
class Recommendation:
    title: str
    description: str
    condition: str
    evidence: str
    risk: str  # low | medium | high
    solution: str
    admin_required: bool
    restorable: bool
    kind: str  # problem | optimization


def health_score(findings: list[Finding]) -> int:
    return max(0, 100 - sum(PENALTY.get(f.severity, 0) for f in findings))


def recommendations(findings: list[Finding], states: list[TweakState]) -> list[Recommendation]:
    out = [Recommendation(f.area, f.message, f"{f.area}: {f.severity}", f.message,
                          "medium" if f.severity == "error" else "low", f.recommendation,
                          f.area in ADMIN_AREAS, False, "problem")
           for f in findings if f.severity != "ok"]
    out += [Recommendation(s.tweak.title, s.tweak.description, f"Поточне {s.current}, рекомендоване {s.tweak.recommended}",
                           f"{s.tweak.path}\\{s.tweak.name}={s.current}", "low", "Застосуйте у розділі «Оптимізація».",
                           s.tweak.path.startswith("HKLM"), True, "optimization")
            for s in states if not s.is_recommended and not s.tweak.read_only]
    return out
