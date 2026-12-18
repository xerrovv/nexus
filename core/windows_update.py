"""Windows Update status via the official Windows Update Agent."""
from __future__ import annotations

from typing import Any

from core.powershell import ps_json, run_ps

_S = "$s=New-Object -ComObject Microsoft.Update.Session;"


def available_updates() -> list[dict[str, Any]]:
    return ps_json(_S + "$s.CreateUpdateSearcher().Search('IsInstalled=0').Updates | ForEach-Object "
                   "{[pscustomobject]@{Title=$_.Title;KB=($_.KBArticleIDs -join ',');Size=$_.MaxDownloadSize}}",
                   timeout=300)


def history(limit: int = 30) -> list[dict[str, Any]]:
    return ps_json(_S + f"$h=$s.CreateUpdateSearcher();$h.QueryHistory(0,{int(limit)}) | ForEach-Object "
                   "{[pscustomobject]@{Title=$_.Title;Date=$_.Date.ToString('s');ResultCode=$_.ResultCode;"
                   "HResult=$_.HResult}}")


def installed_hotfixes() -> list[dict[str, Any]]:
    return ps_json("Get-HotFix | Select-Object HotFixID,Description,@{n='InstalledOn';e={$_.InstalledOn.ToString('yyyy-MM-dd')}}")


def reboot_pending() -> bool:
    """Check the documented reboot-pending markers."""
    out = run_ps(r"$k=@('HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\WindowsUpdate\Auto Update\RebootRequired',"
                 r"'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Component Based Servicing\RebootPending');"
                 "@($k|Where-Object{Test-Path $_}).Count")
    return out.ok and out.output.strip() not in ("", "0")


def service_status() -> list[dict[str, Any]]:
    return ps_json("Get-Service wuauserv,bits,cryptsvc,UsoSvc | Select-Object Name,Status,StartType")


START_SCAN = ["UsoClient.exe", "StartScan"]
RESET_SERVICES_STOP = ["net.exe", "stop", "wuauserv"]
RESET_SERVICES_START = ["net.exe", "start", "wuauserv"]
