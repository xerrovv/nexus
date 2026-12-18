"""Game detection (Steam) and honest system-metric benchmarks (FPS is NOT measured)."""
from __future__ import annotations

import json
import re
import statistics
import time
from collections.abc import Callable
from pathlib import Path

from core.database import Database
from core.monitor import Sampler

LIMITATION = ("Заміряються лише системні метрики (CPU/RAM/диск) під час вікна вимірювання. "
              "FPS та frametime NEXUS не вимірює.")


def steam_libraries(steam_root: Path) -> list[Path]:
    libs = [steam_root / "steamapps"]
    vdf = steam_root / "steamapps" / "libraryfolders.vdf"
    try:
        for m in re.finditer(r'"path"\s+"([^"]+)"', vdf.read_text(encoding="utf-8", errors="replace")):
            libs.append(Path(m.group(1).replace("\\\\", "\\")) / "steamapps")
    except OSError:
        pass
    return list(dict.fromkeys(libs))


def installed_games(steam_root: Path) -> list[dict[str, str]]:
    games: list[dict[str, str]] = []
    for lib in steam_libraries(steam_root):
        for acf in lib.glob("appmanifest_*.acf"):
            try:
                text = acf.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            f = {k: (re.search(rf'"{k}"\s+"([^"]*)"', text) or [None, ""])[1] for k in ("appid", "name", "installdir")}
            if f["name"]:
                games.append({**f, "library": str(lib)})
    return sorted(games, key=lambda g: g["name"].lower())


def run_benchmark(db: Database, name: str, seconds: int = 30, sampler: Sampler | None = None,
                  progress: Callable[[float], None] | None = None, sleep: Callable[[float], None] = time.sleep) -> dict[str, object]:
    """Sample once per second and store averages with conditions and limitations."""
    s = sampler or Sampler()
    cpu, ram = [], []
    for i in range(seconds):
        sleep(1)
        smp = s.sample()
        cpu.append(smp.cpu)
        ram.append(smp.ram)
        if progress:
            progress((i + 1) / seconds)
    result = {"name": name, "seconds": seconds, "cpu_avg": round(statistics.mean(cpu), 1), "cpu_max": max(cpu),
              "ram_avg": round(statistics.mean(ram), 1), "limitation": LIMITATION}
    db.conn.execute("INSERT INTO benchmark_results(ts,name,data) VALUES(datetime('now'),?,?)", (name, json.dumps(result)))
    return result


def compare(before: dict[str, object], after: dict[str, object]) -> dict[str, float]:
    return {k: round(float(after[k]) - float(before[k]), 1) for k in ("cpu_avg", "cpu_max", "ram_avg")}  # type: ignore[arg-type]
