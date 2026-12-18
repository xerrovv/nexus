"""Network tools. Speed test performs a real download measurement."""
from __future__ import annotations

import re
import socket
import time
from collections.abc import Callable

import requests

_HOST = re.compile(r"^(?=.{1,253}$)([A-Za-z0-9]([A-Za-z0-9\-]{0,61}[A-Za-z0-9])?\.)*[A-Za-z0-9\-]{1,63}$")
SPEED_URL = "https://speed.cloudflare.com/__down?bytes=25000000"


def valid_host(host: str) -> bool:
    if _HOST.match(host):
        return True
    try:
        socket.inet_pton(socket.AF_INET6 if ":" in host else socket.AF_INET, host)
        return True
    except OSError:
        return False


def _checked(host: str) -> str:
    if not valid_host(host):
        raise ValueError("Invalid host name or IP address")
    return host


def ping_args(host: str) -> list[str]:
    return ["ping.exe", "-n", "4", _checked(host)]


def traceroute_args(host: str) -> list[str]:
    return ["tracert.exe", "-d", "-h", "30", _checked(host)]


def nslookup_args(host: str) -> list[str]:
    return ["nslookup.exe", _checked(host)]


IPCONFIG_ARGS = ["ipconfig.exe", "/all"]
FLUSH_DNS_ARGS = ["ipconfig.exe", "/flushdns"]
CONNECTIONS_ARGS = ["netstat.exe", "-ano"]


def internet_available(timeout: float = 3.0) -> bool:
    try:
        socket.create_connection(("1.1.1.1", 443), timeout=timeout).close()
        return True
    except OSError:
        return False


def speed_test(progress: Callable[[int, float], None] | None = None) -> tuple[float, float]:
    """Download ~25 MB and return (Mbit/s, seconds). Raises on network failure."""
    start = time.monotonic()
    got = 0
    with requests.get(SPEED_URL, stream=True, timeout=15) as r:
        r.raise_for_status()
        for chunk in r.iter_content(65536):
            got += len(chunk)
            if progress:
                progress(got, time.monotonic() - start)
    elapsed = max(time.monotonic() - start, 1e-6)
    return got * 8 / elapsed / 1e6, elapsed
