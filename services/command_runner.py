"""Safe subprocess execution: no shell, validated args, live output, timeout, cancel."""
from __future__ import annotations

import logging
import subprocess
import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass

log = logging.getLogger(__name__)


class CommandError(Exception):
    """Raised when a command is rejected before execution."""


@dataclass(frozen=True)
class CommandResult:
    """Outcome of a finished command."""

    args: tuple[str, ...]
    returncode: int
    output: str
    timed_out: bool = False
    cancelled: bool = False

    @property
    def ok(self) -> bool:
        return self.returncode == 0 and not self.timed_out and not self.cancelled


def validate_args(args: Sequence[str]) -> list[str]:
    """Ensure args are a non-empty list of clean strings."""
    if isinstance(args, str) or not args:
        raise CommandError("Command must be a non-empty list of arguments")
    clean: list[str] = []
    for arg in args:
        if not isinstance(arg, str) or "\x00" in arg or "\n" in arg or "\r" in arg:
            raise CommandError(f"Invalid argument: {arg!r}")
        clean.append(arg)
    return clean


class CommandRunner:
    """Runs one command at a time, streaming each output line to a callback."""

    def __init__(self) -> None:
        self._proc: subprocess.Popen[str] | None = None
        self._cancel = threading.Event()

    def cancel(self) -> None:
        """Request termination of the running command."""
        self._cancel.set()
        proc = self._proc
        if proc and proc.poll() is None:
            proc.terminate()

    def run(
        self,
        args: Sequence[str],
        timeout: float | None = 600,
        on_line: Callable[[str], None] | None = None,
    ) -> CommandResult:
        """Execute args without a shell and collect combined stdout/stderr."""
        cmd = validate_args(args)
        self._cancel.clear()
        log.info("Running: %s", cmd)
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            proc = subprocess.Popen(  # noqa: S603
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                creationflags=flags,
            )
        except OSError as exc:
            log.error("Cannot start %s: %s", cmd[0], exc)
            return CommandResult(tuple(cmd), -1, f"Cannot start {cmd[0]}: {exc}")
        self._proc = proc
        lines: list[str] = []
        timed_out = False
        deadline = time.monotonic() + timeout if timeout else None

        def watchdog() -> None:
            nonlocal timed_out
            while proc.poll() is None:
                if deadline and time.monotonic() > deadline:
                    timed_out = True
                    proc.kill()
                    return
                time.sleep(0.1)

        threading.Thread(target=watchdog, daemon=True).start()
        assert proc.stdout is not None
        for line in proc.stdout:
            text = line.rstrip("\r\n")
            lines.append(text)
            if on_line:
                on_line(text)
        proc.wait()
        self._proc = None
        result = CommandResult(
            tuple(cmd), proc.returncode, "\n".join(lines), timed_out, self._cancel.is_set()
        )
        log.info("Finished %s rc=%s", cmd[0], result.returncode)
        return result
