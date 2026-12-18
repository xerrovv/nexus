"""Installed programs (Uninstall registry keys) and winget wrapper."""
from __future__ import annotations

import re
import shutil
from typing import Any

from core.powershell import ps_json

_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9.\-_+]{1,127}$")


def installed_programs() -> list[dict[str, Any]]:
    keys = ("HKLM:\\Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\*,"
            "HKLM:\\Software\\WOW6432Node\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\*,"
            "HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\*")
    return ps_json(f"Get-ItemProperty {keys} | Where-Object {{$_.DisplayName -and -not $_.SystemComponent}} | "
                   "Select-Object DisplayName,DisplayVersion,Publisher,InstallDate,EstimatedSize,UninstallString "
                   "| Sort-Object DisplayName")


def startup_items() -> list[dict[str, Any]]:
    return ps_json("Get-CimInstance Win32_StartupCommand | Select-Object Name,Command,Location,User")


def winget_available() -> bool:
    return shutil.which("winget") is not None


def valid_package_id(pkg: str) -> bool:
    return bool(_ID.match(pkg))


def winget_args(action: str, pkg: str | None = None) -> list[str]:
    """Build a validated winget command line."""
    base = ["winget"]
    if action == "upgrades":
        return [*base, "upgrade", "--include-unknown", "--disable-interactivity"]
    if action == "search" and pkg:
        if not re.match(r"^[\w .\-+]{1,64}$", pkg):
            raise ValueError("Invalid search text")
        return [*base, "search", pkg, "--disable-interactivity"]
    if action == "uninstall" and pkg:
        if not valid_package_id(pkg):
            raise ValueError("Invalid package id")
        return [*base, "uninstall", "--id", pkg, "-e", "--disable-interactivity"]
    if action in ("install", "upgrade") and pkg:
        if not valid_package_id(pkg):
            raise ValueError("Invalid package id")
        return [*base, action, "--id", pkg, "-e", "--accept-package-agreements",
                "--accept-source-agreements", "--disable-interactivity"]
    raise ValueError("Unsupported winget action")
