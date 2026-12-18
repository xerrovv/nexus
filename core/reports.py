"""Scan report export (JSON / HTML). Nothing is uploaded."""
from __future__ import annotations

import html
import json
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path

from core.diagnostics import Finding
from core.intelligence import health_score


def to_dict(findings: list[Finding]) -> dict[str, object]:
    return {"generated": datetime.now(UTC).isoformat(), "health_score": health_score(findings),
            "findings": [asdict(f) for f in findings]}


def export_json(findings: list[Finding], path: Path) -> None:
    path.write_text(json.dumps(to_dict(findings), ensure_ascii=False, indent=2), encoding="utf-8")


def export_html(findings: list[Finding], path: Path) -> None:
    rows = "".join(f"<tr><td>{html.escape(f.area)}</td><td>{html.escape(f.severity)}</td>"
                   f"<td>{html.escape(f.message)}</td><td>{html.escape(f.recommendation)}</td></tr>" for f in findings)
    doc = ("<!doctype html><meta charset='utf-8'><title>NEXUS report</title>"
           "<style>body{font-family:Segoe UI,sans-serif;background:#171B20;color:#F3F6F5;padding:24px}"
           "td,th{border-bottom:1px solid #2f3a42;padding:6px 10px;text-align:left}</style>"
           f"<h1>NEXUS Smart Scan</h1><p>Health score: {health_score(findings)}/100</p>"
           f"<table><tr><th>Area</th><th>Status</th><th>Detail</th><th>Recommendation</th></tr>{rows}</table>")
    path.write_text(doc, encoding="utf-8")
