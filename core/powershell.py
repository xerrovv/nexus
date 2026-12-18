"""PowerShell helper: runs a script without a shell wrapper and parses JSON output."""
from __future__ import annotations

import json
import logging
from typing import Any

from services.command_runner import CommandResult, CommandRunner

log = logging.getLogger(__name__)
_BASE = ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command"]


def run_ps(script: str, timeout: float = 120) -> CommandResult:
    """Execute a fixed PowerShell script (never built from user input)."""
    return CommandRunner().run([*_BASE, script], timeout=timeout)


def ps_json(script: str, timeout: float = 120) -> list[dict[str, Any]]:
    """Run a script that ends in ConvertTo-Json; always return a list of dicts."""
    res = run_ps(f"$ErrorActionPreference='SilentlyContinue'; {script} | ConvertTo-Json -Depth 4 -Compress", timeout)
    text = res.output.strip()
    if not res.ok or not text:
        log.warning("PowerShell returned no data (rc=%s)", res.returncode)
        return []
    try:
        data = json.loads(text)
    except ValueError:
        log.error("Invalid JSON from PowerShell")
        return []
    return data if isinstance(data, list) else [data]
