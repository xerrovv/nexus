"""Real system information (psutil + platform; Windows extras are optional)."""
from __future__ import annotations

import ctypes
import platform
import socket
import time
from dataclasses import dataclass

import psutil


@dataclass(frozen=True)
class SystemSnapshot:
    """Point-in-time system metrics."""

    hostname: str
    os_name: str
    os_version: str
    architecture: str
    cpu_model: str
    cpu_percent: float
    ram_total: int
    ram_used: int
    uptime_seconds: float
    disks: dict[str, tuple[int, int]]  # mount -> (free, total)
    network_up: bool


def is_windows() -> bool:
    """True when running on Windows."""
    return platform.system() == "Windows"


def is_admin() -> bool:
    """True if the process has administrator rights (Windows only)."""
    if not is_windows():
        return False
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())  # type: ignore[attr-defined]
    except (AttributeError, OSError):
        return False


def get_snapshot() -> SystemSnapshot:
    """Collect current system metrics."""
    disks: dict[str, tuple[int, int]] = {}
    for part in psutil.disk_partitions(all=False):
        try:
            usage = psutil.disk_usage(part.mountpoint)
        except (PermissionError, OSError):
            continue
        disks[part.mountpoint] = (usage.free, usage.total)
    mem = psutil.virtual_memory()
    stats = psutil.net_if_stats()
    net_up = any(s.isup and not n.lower().startswith("lo") for n, s in stats.items())
    return SystemSnapshot(
        hostname=socket.gethostname(),
        os_name=platform.system(),
        os_version=platform.version(),
        architecture=platform.machine(),
        cpu_model=platform.processor() or "unknown",
        cpu_percent=psutil.cpu_percent(interval=0.2),
        ram_total=mem.total,
        ram_used=mem.used,
        uptime_seconds=time.time() - psutil.boot_time(),
        disks=disks,
        network_up=net_up,
    )
