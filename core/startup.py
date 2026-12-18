"""Startup Manager: Run-key entries, enable/disable through Windows' own StartupApproved mechanism."""
from __future__ import annotations

import re
from dataclasses import dataclass

from core.backup import Ledger
from core.powershell import ps_json
from core.registry import RegistryBackend

_BASE = "\\Software\\Microsoft\\Windows\\CurrentVersion\\"
SOURCES = [("HKCU", _BASE + "Run", _BASE + "Explorer\\StartupApproved\\Run"),
           ("HKLM", _BASE + "Run", _BASE + "Explorer\\StartupApproved\\Run")]
ENABLED = b"\x02" + b"\x00" * 11
DISABLED = b"\x03" + b"\x00" * 11


@dataclass(frozen=True)
class StartupEntry:
    name: str
    command: str
    hive: str
    run_path: str
    approved_path: str
    enabled: bool
    exe: str

    @property
    def location(self) -> str:
        return f"{self.hive}{self.run_path}"


def exe_from_command(cmd: str) -> str:
    """Extract the executable path from a Run command line."""
    cmd = cmd.strip()
    m = re.match(r'^"([^"]+)"', cmd) or re.match(r"^(\S+\.(?:exe|bat|cmd|lnk))", cmd, re.I)
    return m.group(1) if m else cmd.split(" ")[0]


def list_entries(reg: RegistryBackend) -> list[StartupEntry]:
    out: list[StartupEntry] = []
    for hive, run, approved in SOURCES:
        flags = reg.list_values(hive + approved)
        for name, cmd in reg.list_values(hive + run).items():
            raw = flags.get(name)
            enabled = not (isinstance(raw, (bytes, bytearray)) and raw and raw[0] % 2 == 1)
            out.append(StartupEntry(name, str(cmd), hive, run, approved, enabled, exe_from_command(str(cmd))))
    return out


def set_enabled(reg: RegistryBackend, ledger: Ledger, entry: StartupEntry, enabled: bool) -> int:
    """Toggle an entry (reversible; entries are never deleted). Returns ledger id."""
    old = reg.list_values(entry.hive + entry.approved_path).get(entry.name)
    op = ledger.record("startup", f"{entry.hive}{entry.approved_path}\\{entry.name}",
                       old.hex() if isinstance(old, (bytes, bytearray)) else None,
                       (ENABLED if enabled else DISABLED).hex())
    reg.set_binary(entry.hive + entry.approved_path, entry.name, ENABLED if enabled else DISABLED)
    return op.id


def signature_status(path: str) -> dict[str, str]:
    """Authenticode status and signer of an executable (path validated, passed as a variable)."""
    if not re.match(r"^[A-Za-z]:\\[^<>|\"?*\r\n]+$", path):
        return {"status": "Unknown", "publisher": ""}
    rows = ps_json(f"$s=Get-AuthenticodeSignature -LiteralPath '{path.replace(chr(39), chr(39) * 2)}';"
                   "[pscustomobject]@{status=[string]$s.Status;publisher=$s.SignerCertificate.Subject}")
    return {"status": str(rows[0].get("status", "Unknown")), "publisher": str(rows[0].get("publisher") or "")} if rows else {"status": "Unknown", "publisher": ""}


def scheduled_tasks() -> list[dict[str, object]]:
    """Logon/boot-triggered scheduled tasks (read-only view)."""
    return ps_json("Get-ScheduledTask | Where-Object {$_.Triggers | Where-Object {$_.CimClass.CimClassName -match 'Logon|Boot'}} | "
                   "Select-Object TaskName,TaskPath,@{n='State';e={[string]$_.State}}")
