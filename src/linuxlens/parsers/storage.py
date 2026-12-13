"""Storage block device parsers (`lsblk -J -b` and `/sys/block`)."""

from __future__ import annotations

import json
from typing import Any


def _flatten_lsblk_devices(
    nodes: list[dict[str, Any]],
    device_type_filter: str = "all",
) -> list[dict[str, Any]]:
    flattened: list[dict[str, Any]] = []
    for node in nodes:
        dev_type = node.get("type")
        if device_type_filter == "all" or dev_type == device_type_filter:
            raw_size = node.get("size")
            try:
                size_bytes = int(raw_size) if raw_size is not None else None
            except (TypeError, ValueError):
                size_bytes = None

            rota_raw = node.get("rota")
            rotational = bool(int(rota_raw)) if str(rota_raw) in ("0", "1") else (
                bool(rota_raw) if isinstance(rota_raw, bool) else None
            )

            tran_raw = node.get("tran")
            transport = tran_raw.strip().lower() if isinstance(tran_raw, str) and tran_raw.strip() else None

            model_raw = node.get("model")
            model = model_raw.strip() if isinstance(model_raw, str) and model_raw.strip() else None

            flattened.append(
                {
                    "name": node.get("name"),
                    "type": dev_type,
                    "size_bytes": size_bytes,
                    "mountpoint": node.get("mountpoint"),
                    "model": model,
                    "rotational": rotational,
                    "transport": transport,
                }
            )
        children = node.get("children")
        if isinstance(children, list):
            flattened.extend(_flatten_lsblk_devices(children, device_type_filter=device_type_filter))
    return flattened


def parse_lsblk_json(stdout: str, device_type_filter: str = "all") -> dict[str, Any]:
    """Parse `lsblk -J -b` JSON output into normalized block device records."""
    try:
        payload = json.loads(stdout)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Malformed lsblk JSON: {exc}") from exc

    blockdevices = payload.get("blockdevices")
    if not isinstance(blockdevices, list):
        raise ValueError("lsblk JSON missing 'blockdevices' list")

    devices = _flatten_lsblk_devices(blockdevices, device_type_filter=device_type_filter)
    return {"devices": devices, "count": len(devices)}
