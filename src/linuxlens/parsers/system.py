"""OS and system identity parsers (`/etc/os-release`, `uname`, DMI sysfs)."""

from __future__ import annotations

from typing import Any


def parse_os_release(content: str) -> dict[str, Any]:
    """Parse `/etc/os-release` key-value pairs."""
    data: dict[str, str] = {}
    for line in content.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        k, v = stripped.split("=", 1)
        data[k.strip()] = v.strip().strip('"').strip("'")

    return {
        "distro_id": data.get("ID"),
        "distro_name": data.get("NAME"),
        "pretty_name": data.get("PRETTY_NAME"),
        "version": data.get("VERSION_ID") or data.get("VERSION"),
        "version_codename": data.get("VERSION_CODENAME"),
    }


def parse_uname(stdout: str) -> dict[str, Any]:
    """Parse `uname -a` output."""
    parts = stdout.strip().split()
    if len(parts) < 3:
        return {"raw_uname": stdout.strip() or None}
    return {
        "kernel_name": parts[0],
        "kernel_release": parts[2],
        "architecture": parts[-2] if len(parts) >= 4 else None,
    }
