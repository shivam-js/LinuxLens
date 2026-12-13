"""Security & execution tests: shell=False, metacharacter injection, timeouts, root guard."""

from __future__ import annotations

import subprocess
from unittest.mock import patch

import pytest

from linuxlens.config import AppConfig
from linuxlens.execution import RootExecutionError, SafeCommandRunner, ensure_non_root


def test_shell_metacharacters_cannot_execute_second_command() -> None:
    runner = SafeCommandRunner(AppConfig())
    malicious_payloads = [
        ("run_command", {"command": "dmidecode; rm -rf /"}),
        ("get_block_devices", {"device_type": "disk && id"}),
        ("get_cpu_info", {"include_flags": "$(whoami)"}),
        ("get_os_info", {"extra": "| cat /etc/passwd"}),
    ]
    for tool_name, args in malicious_payloads:
        with pytest.raises((PermissionError, ValueError)):
            runner.validate_and_record(tool_name, args)

    assert len(runner.security_events) == 4
    assert runner.security_events[0].event_type == "unknown_tool_blocked"
    assert runner.security_events[1].event_type == "invalid_parameters_blocked"


def test_subprocess_always_uses_shell_false_and_fixed_args() -> None:
    runner = SafeCommandRunner(AppConfig(command_timeout_seconds=5))
    fake_proc = subprocess.CompletedProcess(args=["/usr/bin/free", "-b"], returncode=0, stdout="ok", stderr="")

    with patch("linuxlens.execution.subprocess.run", return_value=fake_proc) as mock_run:
        res = runner.run_fixed("/usr/bin/free", ("-b",))

    assert res.ok is True
    mock_run.assert_called_once()
    call_args, call_kwargs = mock_run.call_args
    assert call_args[0] == ["/usr/bin/free", "-b"]
    assert call_kwargs["shell"] is False
    assert call_kwargs["timeout"] == 5


def test_timeout_and_missing_binary_and_nonzero_exit() -> None:
    runner = SafeCommandRunner(AppConfig(command_timeout_seconds=2))

    with patch("linuxlens.execution.subprocess.run", side_effect=subprocess.TimeoutExpired(cmd=["x"], timeout=2)):
        res = runner.run_fixed("/usr/bin/lscpu", ())
    assert res.ok is False
    assert res.timed_out is True
    assert "timed out" in (res.error_message or "")

    with patch("linuxlens.execution.subprocess.run", side_effect=FileNotFoundError()):
        res = runner.run_fixed("/usr/bin/missing", ())
    assert res.ok is False
    assert res.not_found is True

    perm_proc = subprocess.CompletedProcess(
        args=["/usr/sbin/dmidecode", "-t", "memory"],
        returncode=1,
        stdout="",
        stderr="/dev/mem: Permission denied",
    )
    with patch("linuxlens.execution.subprocess.run", return_value=perm_proc):
        res = runner.run_fixed("/usr/sbin/dmidecode", ("-t", "memory"))
    assert res.ok is False
    assert res.permission_denied is True


def test_refuses_to_run_as_root() -> None:
    with patch("linuxlens.execution.is_running_as_root", return_value=True):
        with pytest.raises(RootExecutionError, match="refuses to run as root"):
            ensure_non_root(AppConfig(allow_root=False))


def test_ansi_and_control_characters_sanitized_from_output() -> None:
    runner = SafeCommandRunner(AppConfig())
    dirty_proc = subprocess.CompletedProcess(
        args=["/usr/bin/lscpu"],
        returncode=0,
        stdout="\x1b[31mModel name:\x1b[0m Intel\x07\n",
        stderr="",
    )
    with patch("linuxlens.execution.subprocess.run", return_value=dirty_proc):
        res = runner.run_fixed("/usr/bin/lscpu", ())
    assert res.stdout == "Model name: Intel\n"
