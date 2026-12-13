"""CPU output parsers (lscpu and /proc/cpuinfo)."""

from __future__ import annotations

import re
from typing import Any


def _to_int(value: str | None) -> int | None:
    if not value:
        return None
    match = re.search(r"\d+", value)
    return int(match.group(0)) if match else None


def _to_float(value: str | None) -> float | None:
    if not value:
        return None
    match = re.search(r"\d+(?:\.\d+)?", value.replace(",", "."))
    return float(match.group(0)) if match else None


def parse_lscpu(stdout: str, include_flags: bool = False) -> dict[str, Any]:
    """Parse `lscpu` output across distributions into normalized fields."""
    raw: dict[str, str] = {}
    for line in stdout.splitlines():
        if ":" not in line:
            continue
        key, val = line.split(":", 1)
        raw[key.strip().lower()] = val.strip()

    if not raw:
        raise ValueError("lscpu output contained no key-value pairs")

    cores_per_socket = _to_int(raw.get("core(s) per socket"))
    sockets = _to_int(raw.get("socket(s)")) or 1
    physical_cores = (cores_per_socket * sockets) if cores_per_socket is not None else None

    data: dict[str, Any] = {
        "model_name": raw.get("model name") or raw.get("bios model name"),
        "architecture": raw.get("architecture"),
        "vendor_id": raw.get("vendor id"),
        "logical_cpus": _to_int(raw.get("cpu(s)")),
        "physical_cores": physical_cores,
        "threads_per_core": _to_int(raw.get("thread(s) per core")),
        "sockets": sockets,
        "cpu_max_mhz": _to_float(raw.get("cpu max mhz")),
        "cpu_min_mhz": _to_float(raw.get("cpu min mhz")),
        "virtualization": raw.get("virtualization"),
    }
    if include_flags:
        flags_str = raw.get("flags", "")
        data["flags"] = flags_str.split() if flags_str else []
    return data


def parse_proc_cpuinfo(content: str, include_flags: bool = False) -> dict[str, Any]:
    """Fallback parser for `/proc/cpuinfo` when `lscpu` is unavailable."""
    blocks = [b.strip() for b in content.strip().split("\n\n") if b.strip()]
    if not blocks:
        raise ValueError("/proc/cpuinfo contained no processor blocks")

    first: dict[str, str] = {}
    core_ids: set[tuple[str, str]] = set()
    for block in blocks:
        entry: dict[str, str] = {}
        for line in block.splitlines():
            if ":" not in line:
                continue
            k, v = line.split(":", 1)
            entry[k.strip().lower()] = v.strip()
        if not first:
            first = entry
        phys_id = entry.get("physical id", "0")
        core_id = entry.get("core id")
        if core_id is not None:
            core_ids.add((phys_id, core_id))

    data: dict[str, Any] = {
        "model_name": first.get("model name") or first.get("hardware"),
        "architecture": None,
        "vendor_id": first.get("vendor_id"),
        "logical_cpus": len(blocks),
        "physical_cores": len(core_ids) if core_ids else _to_int(first.get("cpu cores")),
        "threads_per_core": None,
        "sockets": None,
        "cpu_max_mhz": None,
        "cpu_min_mhz": None,
        "virtualization": None,
    }
    if include_flags:
        flags_str = first.get("flags") or first.get("features") or ""
        data["flags"] = flags_str.split() if flags_str else []
    return data
