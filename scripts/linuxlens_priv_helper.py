#!/usr/bin/env python3
"""Optional Strategy B: Narrowly scoped Unix-socket privilege helper for LinuxLens.

Run this small helper as a dedicated root systemd service on Linux if you prefer
IPC separation over sudoers. It exposes ONLY fixed read-only SMBIOS operations
and never accepts shell commands or arbitrary arguments.
"""

from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
from pathlib import Path

SOCKET_PATH = "/run/linuxlens/priv-helper.sock"

ALLOWED_OPS: dict[str, tuple[str, tuple[str, ...]]] = {
    "get_dmi_memory": ("dmidecode", ("-t", "memory")),
    "get_dmi_system": ("dmidecode", ("-t", "system")),
}


def handle_request(raw_line: bytes) -> dict[str, object]:
    try:
        req = json.loads(raw_line.decode("utf-8"))
        op = req.get("op")
    except (UnicodeDecodeError, json.JSONDecodeError):
        return {"ok": False, "error": "invalid_json"}

    if op not in ALLOWED_OPS:
        return {"ok": False, "error": "operation_not_allowed"}

    binary, args = ALLOWED_OPS[op]
    resolved = shutil.which(binary)
    if not resolved:
        return {"ok": False, "error": f"{binary}_not_installed"}

    proc = subprocess.run(
        [resolved, *args],
        capture_output=True,
        text=True,
        timeout=5,
        shell=False,
        check=False,
    )
    return {
        "ok": proc.returncode == 0,
        "stdout": proc.stdout,
        "error": proc.stderr.strip() if proc.returncode != 0 else None,
    }


def main() -> None:
    if os.name != "posix":
        raise SystemExit("Privilege helper is only supported on POSIX/Linux.")

    sock_file = Path(SOCKET_PATH)
    sock_file.parent.mkdir(parents=True, exist_ok=True)
    if sock_file.exists():
        sock_file.unlink()

    af_unix = getattr(socket, "AF_UNIX")
    with socket.socket(af_unix, socket.SOCK_STREAM) as server:
        server.bind(SOCKET_PATH)
        os.chmod(SOCKET_PATH, 0o660)
        server.listen(8)
        while True:
            conn, _ = server.accept()
            with conn:
                data = conn.recv(4096)
                response = handle_request(data)
                conn.sendall(json.dumps(response).encode("utf-8"))


if __name__ == "__main__":
    main()
