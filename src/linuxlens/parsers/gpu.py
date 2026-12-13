"""GPU parsers (`lspci -nnk`, optional `nvidia-smi`, and `/sys/class/drm` fallback)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any


_GPU_CLASSES = ("vga compatible controller", "3d controller", "display controller")
_VENDOR_NAMES = {
    "0x1002": "AMD/ATI",
    "0x10de": "NVIDIA",
    "0x8086": "Intel",
}


def parse_sysfs_drm(drm_root: Path = Path("/sys/class/drm")) -> list[dict[str, Any]]:
    """Fallback parser reading `/sys/class/drm/card*/device/{vendor,device,uevent}` without lspci."""
    if not drm_root.exists():
        return []

    gpus: list[dict[str, Any]] = []
    for card_dir in sorted(drm_root.glob("card[0-9]*")):
        if "-" in card_dir.name:
            continue  # Skip connector entries like card0-eDP-1
        dev_dir = card_dir / "device"
        if not dev_dir.exists():
            continue

        uevent_path = dev_dir / "uevent"
        kv: dict[str, str] = {}
        if uevent_path.exists():
            for line in uevent_path.read_text(encoding="utf-8", errors="replace").splitlines():
                if "=" in line:
                    k, v = line.split("=", 1)
                    kv[k.strip()] = v.strip()

        vendor_path = dev_dir / "vendor"
        vendor_hex = vendor_path.read_text(encoding="utf-8", errors="replace").strip().lower() if vendor_path.exists() else ""
        vendor_name = _VENDOR_NAMES.get(vendor_hex, vendor_hex or "Unknown vendor")
        pci_id = kv.get("PCI_ID", "")

        gpus.append(
            {
                "pci_slot": kv.get("PCI_SLOT_NAME") or card_dir.name,
                "device_class": "DRM device",
                "description": f"{vendor_name} GPU ({pci_id})" if pci_id else f"{vendor_name} GPU ({card_dir.name})",
                "kernel_driver": kv.get("DRIVER"),
                "kernel_modules": None,
                "nvidia_smi": None,
            }
        )
    return gpus


def parse_lspci_gpu(stdout: str) -> list[dict[str, Any]]:
    """Parse `lspci -nnk` output and extract GPU/display devices."""
    gpus: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None

    for line in stdout.splitlines():
        if not line.strip():
            continue
        if not line[0].isspace():
            if current is not None:
                gpus.append(current)
                current = None

            match = re.match(r"^([0-9a-fA-F:.]+)\s+([^:]+):\s+(.+)$", line.strip())
            if match:
                slot, dev_class, desc = match.group(1), match.group(2), match.group(3)
                if any(cls in dev_class.lower() for cls in _GPU_CLASSES):
                    current = {
                        "pci_slot": slot,
                        "device_class": dev_class.strip(),
                        "description": desc.strip(),
                        "kernel_driver": None,
                        "kernel_modules": None,
                        "nvidia_smi": None,
                    }
        elif current is not None:
            stripped = line.strip()
            if stripped.startswith("Kernel driver in use:"):
                current["kernel_driver"] = stripped.split(":", 1)[1].strip()
            elif stripped.startswith("Kernel modules:"):
                current["kernel_modules"] = stripped.split(":", 1)[1].strip()

    if current is not None:
        gpus.append(current)
    return gpus


def parse_nvidia_smi(stdout: str) -> list[dict[str, Any]]:
    """Parse `nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv,noheader,nounits`."""
    results: list[dict[str, Any]] = []
    for line in stdout.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        parts = [p.strip() for p in stripped.split(",")]
        if len(parts) < 3:
            continue
        try:
            vram_mib = int(float(parts[2]))
            vram_bytes: int | None = vram_mib * 1024 * 1024
        except ValueError:
            vram_bytes = None
        results.append(
            {
                "name": parts[0],
                "driver_version": parts[1],
                "vram_bytes": vram_bytes,
            }
        )
    return results
