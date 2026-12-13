"""Safe subprocess execution service with allow-list enforcement and root guard."""

from __future__ import annotations

import os
import re
import subprocess
from dataclasses import dataclass
from typing import Any

from linuxlens.config import AppConfig
from linuxlens.models import SecurityEvent
from linuxlens.tools.registry import validate_tool_call


class RootExecutionError(RuntimeError):
    """Raised when the application is invoked as root without explicit test override."""


@dataclass(frozen=True)
class CommandResult:
    """Safe, bounded result of a fixed-argument subprocess execution."""

    ok: bool
    returncode: int
    stdout: str
    stderr: str
    timed_out: bool = False
    truncated: bool = False
    permission_denied: bool = False
    not_found: bool = False
    error_message: str | None = None


def is_running_as_root() -> bool:
    """Return True if the current process is running with EUID 0 on POSIX."""
    geteuid = getattr(os, "geteuid", None)
    if geteuid is None:
        return False
    return geteuid() == 0


def ensure_non_root(config: AppConfig) -> None:
    """Enforce Section 6.1 rule: run the application as an ordinary user, not root."""
    if is_running_as_root() and not config.allow_root:
        raise RootExecutionError(
            "LinuxLens refuses to run as root. Run as an ordinary user and use "
            "scoped sudoers or the privilege helper for dmidecode."
        )


_ANSI_ESCAPE_RE = re.compile(r"\x1b\[[0-9;?]*[a-zA-Z]|\x1b\][^\x07]*\x07")
_MAX_STDERR_BYTES = 8192


def _sanitize_terminal_text(text: str) -> str:
    """Strip ANSI escape sequences and non-printable control chars (preserve newlines/tabs)."""
    cleaned = _ANSI_ESCAPE_RE.sub("", text)
    return "".join(ch for ch in cleaned if ch in ("\n", "\t", "\r") or ord(ch) >= 32)


def _is_permission_error(stderr: str, returncode: int) -> bool:
    lowered = stderr.lower()
    return returncode != 0 and (
        "permission denied" in lowered
        or "operation not permitted" in lowered
        or "/dev/mem" in lowered
        or "you must be root" in lowered
        or "a password is required" in lowered
    )


class SafeCommandRunner:
    """Runs only fixed executable paths and fixed argument tuples with shell=False."""

    def __init__(self, config: AppConfig) -> None:
        self.config = config
        self.security_events: list[SecurityEvent] = []

    def validate_and_record(self, tool_name: str, raw_args: dict[str, Any] | None) -> Any:
        """Validate tool call against allow-list and strict parameter schema, logging violations."""
        try:
            return validate_tool_call(tool_name, raw_args)
        except PermissionError as exc:
            self.security_events.append(
                SecurityEvent(
                    event_type="unknown_tool_blocked",
                    tool_name=tool_name,
                    reason=str(exc),
                    raw_arguments=raw_args if isinstance(raw_args, dict) else {},
                )
            )
            raise
        except ValueError as exc:
            self.security_events.append(
                SecurityEvent(
                    event_type="invalid_parameters_blocked",
                    tool_name=tool_name,
                    reason=str(exc),
                    raw_arguments=raw_args if isinstance(raw_args, dict) else {},
                )
            )
            raise

    def run_fixed(
        self,
        executable_path: str,
        fixed_args: tuple[str, ...],
        timeout: int | None = None,
    ) -> CommandResult:
        """Execute a fixed binary with fixed arguments, shell=False, timeout, and output cap."""
        ensure_non_root(self.config)
        effective_timeout = timeout or self.config.command_timeout_seconds
        cmd = [executable_path, *fixed_args]

        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                check=False,
                timeout=effective_timeout,
                shell=False,
            )
        except subprocess.TimeoutExpired:
            return CommandResult(
                ok=False,
                returncode=-1,
                stdout="",
                stderr="",
                timed_out=True,
                error_message=f"Command timed out after {effective_timeout}s.",
            )
        except FileNotFoundError:
            return CommandResult(
                ok=False,
                returncode=-1,
                stdout="",
                stderr="",
                not_found=True,
                error_message=f"Executable not found: {executable_path}",
            )
        except PermissionError:
            return CommandResult(
                ok=False,
                returncode=-1,
                stdout="",
                stderr="",
                permission_denied=True,
                error_message=f"Permission denied executing {executable_path}",
            )
        except OSError as exc:
            return CommandResult(
                ok=False,
                returncode=-1,
                stdout="",
                stderr="",
                error_message=f"OS error executing command: {exc}",
            )

        stdout = _sanitize_terminal_text(proc.stdout or "")
        stderr = _sanitize_terminal_text(proc.stderr or "")
        if len(stderr.encode("utf-8", errors="replace")) > _MAX_STDERR_BYTES:
            stderr = stderr[:_MAX_STDERR_BYTES]
        truncated = False
        max_bytes = self.config.max_output_bytes
        if len(stdout.encode("utf-8", errors="replace")) > max_bytes:
            stdout = stdout[:max_bytes]
            truncated = True

        perm_denied = _is_permission_error(stderr, proc.returncode)
        return CommandResult(
            ok=proc.returncode == 0,
            returncode=proc.returncode,
            stdout=stdout,
            stderr=stderr.strip(),
            truncated=truncated,
            permission_denied=perm_denied,
            error_message=None if proc.returncode == 0 else (stderr.strip() or f"Exit code {proc.returncode}"),
        )
