"""Read-only security status."""
from __future__ import annotations

from typing import Any

from core.powershell import ps_json


def defender() -> dict[str, Any]:
    r = ps_json("Get-MpComputerStatus | Select-Object AntivirusEnabled,RealTimeProtectionEnabled,"
                "AntivirusSignatureAge,AMServiceEnabled")
    return r[0] if r else {}


def firewall() -> list[dict[str, Any]]:
    return ps_json("Get-NetFirewallProfile | Select-Object Name,Enabled")


def secure_boot() -> bool | None:
    r = ps_json("[pscustomobject]@{v=(Confirm-SecureBootUEFI)}")
    return r[0].get("v") if r else None


def tpm() -> dict[str, Any]:
    r = ps_json("Get-Tpm | Select-Object TpmPresent,TpmReady,ManufacturerVersion")
    return r[0] if r else {}


def bitlocker() -> list[dict[str, Any]]:
    """Needs administrator rights; returns [] otherwise."""
    return ps_json("Get-BitLockerVolume | Select-Object MountPoint,ProtectionStatus,VolumeStatus")


def suspicious_startup() -> list[dict[str, Any]]:
    """Startup entries launched from temp/download/appdata locations (a heuristic to review, not a verdict)."""
    return [i for i in ps_json("Get-CimInstance Win32_StartupCommand | Select-Object Name,Command,Location")
            if any(m in str(i.get("Command", "")).lower() for m in ("\\temp\\", "\\downloads\\", "\\appdata\\local\\temp"))]
