"""Privilege boundary for commands requiring elevated rights (e.g. dmidecode)."""

from __future__ import annotations

import json
import os
import socket
from pathlib import Path

from linuxlens.config import AppConfig
from linuxlens.discovery import SystemCapabilities
from linuxlens.execution import CommandResult, SafeCommandRunner


# Only these fixed operations may ever be requested from the privilege helper.
ALLOWED_HELPER_OPS = frozenset({"get_dmi_memory", "get_dmi_system"})


def read_sysfs_file(path: str) -> str | None:
    """Safely read a single /proc or /sys file as an ordinary user."""
    try:
        return Path(path).read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return None


def query_privilege_helper(socket_path: str, operation: str, timeout: float = 3.0) -> str | None:
    """Strategy B: Query the narrowly scoped Unix-socket privilege helper."""
    if operation not in ALLOWED_HELPER_OPS:
        raise PermissionError(f"Operation '{operation}' is not permitted by privilege boundary.")
    if os.name != "posix" or not os.path.exists(socket_path):
        return None
    af_unix = getattr(socket, "AF_UNIX", None)
    if af_unix is None:
        return None

    try:
        with socket.socket(af_unix, socket.SOCK_STREAM) as sock:
            sock.settimeout(timeout)
            sock.connect(socket_path)
            payload = json.dumps({"op": operation}).encode("utf-8") + b"\n"
            sock.sendall(payload)
            chunks: list[bytes] = []
            while True:
                data = sock.recv(65536)
                if not data:
                    break
                chunks.append(data)
            response = json.loads(b"".join(chunks).decode("utf-8", errors="replace"))
            if response.get("ok"):
                return str(response.get("stdout", ""))
    except (OSError, json.JSONDecodeError, ValueError):
        return None
    return None


def run_dmidecode_memory(
    runner: SafeCommandRunner,
    caps: SystemCapabilities,
    config: AppConfig,
) -> tuple[CommandResult | None, str]:
    """
    Attempt to retrieve `dmidecode -t memory` using approved least-privilege strategies:
    1. Strategy B: Narrow Unix-socket privilege helper (if running).
    2. Strategy A: Non-interactive scoped sudo (`sudo -n <dmidecode> -t memory`).
    3. Strategy C: Direct unprivileged attempt (usually permission denied, triggers /proc fallback).
    Returns (CommandResult | None, mechanism_description).
    """
    if caps.priv_helper_available:
        helper_out = query_privilege_helper(config.priv_helper_socket, "get_dmi_memory")
        if helper_out is not None:
            return (
                CommandResult(ok=True, returncode=0, stdout=helper_out, stderr=""),
                "privilege_helper",
            )

    dmi_path = caps.binary_path("dmidecode")
    if dmi_path is None:
        return None, "dmidecode_not_installed"

    sudo_path = caps.binary_path("sudo")
    if config.use_scoped_sudo and sudo_path is not None:
        res = runner.run_fixed(sudo_path, ("-n", dmi_path, "-t", "memory"))
        if res.ok:
            return res, "scoped_sudo"
        # If sudo -n failed due to missing sudoers rule, fall through cleanly
        if res.permission_denied:
            return res, "sudo_permission_denied"

    direct_res = runner.run_fixed(dmi_path, ("-t", "memory"))
    return direct_res, "direct_unprivileged"
