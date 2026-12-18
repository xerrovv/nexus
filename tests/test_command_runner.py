import sys

import pytest

from services.command_runner import CommandError, CommandRunner, validate_args


def test_rejects_string_and_empty():
    with pytest.raises(CommandError):
        validate_args("dir")
    with pytest.raises(CommandError):
        validate_args([])


def test_rejects_newlines():
    with pytest.raises(CommandError):
        validate_args(["echo", "a\nb"])


def test_streams_output():
    seen: list[str] = []
    res = CommandRunner().run([sys.executable, "-c", "print('hi')"], on_line=seen.append)
    assert res.ok and seen == ["hi"]


def test_timeout():
    res = CommandRunner().run([sys.executable, "-c", "import time; time.sleep(5)"], timeout=0.5)
    assert res.timed_out and not res.ok


def test_missing_binary():
    res = CommandRunner().run(["definitely-not-a-binary-xyz"])
    assert res.returncode == -1
