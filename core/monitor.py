"""Hardware sampling with history; unavailable sensors are None, never invented."""
from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass

import psutil


@dataclass(frozen=True)
class Sample:
    ts: float
    cpu: float
    ram: float
    cpu_mhz: float | None
    disk_read_bps: float
    disk_write_bps: float
    net_up_bps: float
    net_down_bps: float
    cpu_temp: float | None


class Sampler:
    """Call sample() at a sensible interval (≥1 s); keeps a bounded history."""

    def __init__(self, history: int = 300) -> None:
        self.history: deque[Sample] = deque(maxlen=history)
        self._last_t = time.monotonic()
        self._disk = psutil.disk_io_counters()
        self._net = psutil.net_io_counters()

    def sample(self) -> Sample:
        now = time.monotonic()
        dt = max(now - self._last_t, 1e-6)
        disk, net = psutil.disk_io_counters(), psutil.net_io_counters()
        d_r = (disk.read_bytes - self._disk.read_bytes) / dt if disk and self._disk else 0.0
        d_w = (disk.write_bytes - self._disk.write_bytes) / dt if disk and self._disk else 0.0
        n_u = (net.bytes_sent - self._net.bytes_sent) / dt
        n_d = (net.bytes_recv - self._net.bytes_recv) / dt
        self._last_t, self._disk, self._net = now, disk, net
        freq = psutil.cpu_freq()
        temp = None
        sensors = getattr(psutil, "sensors_temperatures", None)
        if sensors:
            for entries in (sensors() or {}).values():
                if entries:
                    temp = entries[0].current
                    break
        s = Sample(time.time(), psutil.cpu_percent(interval=None), psutil.virtual_memory().percent,
                   freq.current if freq else None, d_r, d_w, n_u, n_d, temp)
        self.history.append(s)
        return s
