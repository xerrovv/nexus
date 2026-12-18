"""Driver inventory via WMI/PnP and updates via the Windows Update Agent (official source)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from core.powershell import ps_json, run_ps

CATEGORIES = {
    "NVIDIA": "nvidia", "AMD": "amd|advanced micro", "Intel": "intel", "Realtek": "realtek",
    "MediaTek": "mediatek", "Qualcomm": "qualcomm", "Bluetooth": "bluetooth",
    "Wi-Fi": "wi-?fi|wireless|802\\.11", "Ethernet": "ethernet|gbe|lan", "Audio": "audio|sound",
    "USB": "usb", "Storage": "storage|nvme|sata|raid", "Printers": "print",
}


@dataclass(frozen=True)
class DriverInfo:
    name: str
    manufacturer: str
    version: str
    date: str
    hardware_id: str
    device_id: str
    signed: bool


def _s(v: Any) -> str:
    return "" if v is None else str(v)


def parse_drivers(rows: list[dict[str, Any]]) -> list[DriverInfo]:
    out = []
    for r in rows:
        if not r.get("DeviceName"):
            continue
        d = _s(r.get("DriverDate"))
        out.append(DriverInfo(_s(r["DeviceName"]), _s(r.get("Manufacturer")), _s(r.get("DriverVersion")),
                              d[:10], _s(r.get("HardWareID")), _s(r.get("DeviceID")), bool(r.get("IsSigned"))))
    return out


def scan_drivers() -> list[DriverInfo]:
    return parse_drivers(ps_json(
        "Get-CimInstance Win32_PnPSignedDriver | Select-Object DeviceName,Manufacturer,DriverVersion,"
        "@{n='DriverDate';e={if($_.DriverDate){$_.DriverDate.ToString('yyyy-MM-dd')}}},"
        "HardWareID,DeviceID,IsSigned"))


def problem_devices() -> list[dict[str, Any]]:
    """Devices reporting an error code (includes missing drivers)."""
    return ps_json("Get-CimInstance Win32_PnPEntity | Where-Object {$_.ConfigManagerErrorCode -ne 0} | "
                   "Select-Object Name,DeviceID,ConfigManagerErrorCode")


_WU = ("$s=New-Object -ComObject Microsoft.Update.Session;$r=$s.CreateUpdateSearcher()"
       ".Search(\"IsInstalled=0 and Type='Driver'\");")


def search_driver_updates() -> list[dict[str, Any]]:
    """Driver updates offered by Windows Update (nothing is invented)."""
    return ps_json(_WU + "$r.Updates | ForEach-Object {[pscustomobject]@{Title=$_.Title;"
                   "Driver=$_.DriverModel;Version=$_.DriverVerDate;Class=$_.DriverClass;Size=$_.MaxDownloadSize}}",
                   timeout=300)


def create_restore_point() -> bool:
    res = run_ps("Checkpoint-Computer -Description 'NEXUS before driver changes' "
                 "-RestorePointType MODIFY_SETTINGS", timeout=300)
    return res.ok


def install_driver_updates() -> bool:
    """Download and install ALL offered Windows Update drivers (caller must confirm first)."""
    script = (_WU + "if($r.Updates.Count -eq 0){exit 0};$c=New-Object -ComObject Microsoft.Update.UpdateColl;"
              "$r.Updates|%{[void]$c.Add($_)};$d=$s.CreateUpdateDownloader();$d.Updates=$c;[void]$d.Download();"
              "$i=$s.CreateUpdateInstaller();$i.Updates=$c;$x=$i.Install();"
              "Write-Output ('ResultCode='+$x.ResultCode+' RebootRequired='+$x.RebootRequired)")
    return run_ps(script, timeout=3600).ok


def rollback_hint() -> list[str]:
    """Official rollback: Device Manager → device → Driver → Roll Back Driver."""
    return ["mmc.exe", "devmgmt.msc"]
