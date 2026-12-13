"""Memory parsers for `free -b`, `/proc/meminfo`, and `dmidecode -t memory`."""

from __future__ import annotations

import re
from typing import Any


_SIZE_UNITS = {
    "b": 1,
    "byte": 1,
    "bytes": 1,
    "kb": 1024,
    "kib": 1024,
    "mb": 1024**2,
    "mib": 1024**2,
    "gb": 1024**3,
    "gib": 1024**3,
    "tb": 1024**4,
    "tib": 1024**4,
}


def parse_size_to_bytes(text: str | None) -> int | None:
    """Convert human-readable size strings like '16 GB' or '16384 MB' to bytes."""
    if not text:
        return None
    lowered = text.strip().lower()
    if any(tok in lowered for tok in ("no module", "unknown", "not specified", "not installed")):
        return None
    match = re.search(r"(\d+(?:\.\d+)?)\s*(bytes?|kib|kb|mib|mb|gib|gb|tib|tb|b)\b", lowered)
    if not match:
        return None
    value = float(match.group(1))
    unit = match.group(2)
    return int(value * _SIZE_UNITS[unit])


def parse_free_bytes(stdout: str) -> dict[str, Any]:
    """Parse `free -b` output into normalized byte counts."""
    mem_data: dict[str, Any] = {}
    for line in stdout.splitlines():
        parts = line.split()
        if not parts:
            continue
        label = parts[0].rstrip(":").lower()
        if label == "mem" and len(parts) >= 4:
            mem_data["total_bytes"] = int(parts[1])
            mem_data["used_bytes"] = int(parts[2])
            mem_data["free_bytes"] = int(parts[3])
            if len(parts) >= 7:
                mem_data["available_bytes"] = int(parts[6])
        elif label == "swap" and len(parts) >= 4:
            mem_data["swap_total_bytes"] = int(parts[1])
            mem_data["swap_used_bytes"] = int(parts[2])
            mem_data["swap_free_bytes"] = int(parts[3])

    if "total_bytes" not in mem_data:
        raise ValueError("Could not locate 'Mem:' row in `free -b` output")
    return mem_data


def parse_proc_meminfo(content: str) -> dict[str, Any]:
    """Fallback parser for `/proc/meminfo` (values in kB -> bytes)."""
    kv: dict[str, int] = {}
    for line in content.splitlines():
        match = re.match(r"^([A-Za-z0-9_()]+):\s+(\d+)\s*kB", line.strip())
        if match:
            kv[match.group(1)] = int(match.group(2)) * 1024

    if "MemTotal" not in kv:
        raise ValueError("Could not locate MemTotal in /proc/meminfo")

    total = kv["MemTotal"]
    free = kv.get("MemFree")
    available = kv.get("MemAvailable")
    used = (total - available) if available is not None else (total - free if free is not None else None)
    swap_total = kv.get("SwapTotal")
    swap_free = kv.get("SwapFree")
    swap_used = (swap_total - swap_free) if (swap_total is not None and swap_free is not None) else None

    return {
        "total_bytes": total,
        "used_bytes": used,
        "free_bytes": free,
        "available_bytes": available,
        "swap_total_bytes": swap_total,
        "swap_used_bytes": swap_used,
        "swap_free_bytes": swap_free,
    }


def _parse_speed_mhz(val: str | None) -> int | None:
    if not val:
        return None
    lowered = val.lower()
    if "unknown" in lowered or "not specified" in lowered:
        return None
    match = re.search(r"(\d+)\s*(?:MT/s|MHz)", val, re.IGNORECASE)
    return int(match.group(1)) if match else None


def parse_dmidecode_memory(stdout: str, include_empty_slots: bool = False) -> dict[str, Any]:
    """Parse `dmidecode -t memory` into normalized DIMM topology & capacity facts."""
    if not stdout.strip():
        raise ValueError("Empty dmidecode -t memory output")

    max_capacity_bytes: int | None = None
    reported_devices: int | None = None

    blocks = re.split(r"\n(?=Handle 0x)", stdout)
    slots: list[dict[str, Any]] = []

    for block in blocks:
        lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
        if not lines:
            continue

        if any(ln == "Physical Memory Array" for ln in lines):
            for ln in lines:
                if ln.startswith("Maximum Capacity:"):
                    max_capacity_bytes = parse_size_to_bytes(ln.split(":", 1)[1])
                elif ln.startswith("Number Of Devices:"):
                    m = re.search(r"\d+", ln.split(":", 1)[1])
                    if m:
                        reported_devices = int(m.group(0))

        elif any(ln == "Memory Device" for ln in lines):
            fields: dict[str, str] = {}
            for ln in lines:
                if ":" in ln:
                    k, v = ln.split(":", 1)
                    fields[k.strip()] = v.strip()

            size_raw = fields.get("Size", "")
            size_bytes = parse_size_to_bytes(size_raw)
            populated = size_bytes is not None and size_bytes > 0

            slot_info = {
                "locator": fields.get("Locator") or fields.get("Bank Locator") or "Unknown",
                "populated": populated,
                "size_bytes": size_bytes,
                "type": None if fields.get("Type") in (None, "Unknown") else fields.get("Type"),
                "form_factor": None
                if fields.get("Form Factor") in (None, "Unknown")
                else fields.get("Form Factor"),
                "speed_mhz": _parse_speed_mhz(fields.get("Speed")),
                "configured_speed_mhz": _parse_speed_mhz(fields.get("Configured Memory Speed")),
                "manufacturer": None
                if fields.get("Manufacturer") in (None, "Unknown", "Not Specified", "NO DIMM")
                else fields.get("Manufacturer"),
            }
            slots.append(slot_info)

    if not slots and max_capacity_bytes is None:
        raise ValueError("No Physical Memory Array or Memory Device records found in dmidecode output")

    used_slots = sum(1 for s in slots if s["populated"])
    total_slots = reported_devices if reported_devices is not None else len(slots)
    free_slots = max(0, total_slots - used_slots)
    installed_bytes = sum(s["size_bytes"] for s in slots if s["size_bytes"])

    visible_slots = slots if include_empty_slots else [s for s in slots if s["populated"]]

    return {
        "installed_bytes": installed_bytes if slots else None,
        "total_slots": total_slots if total_slots > 0 else None,
        "used_slots": used_slots if slots else None,
        "free_slots": free_slots if total_slots > 0 else None,
        "maximum_capacity_bytes": max_capacity_bytes,
        "modules": visible_slots,
    }
