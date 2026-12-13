"""Startup capability detector for binaries, /proc, /sys, and privilege helpers."""

from __future__ import annotations

import os
import shutil
from dataclasses import dataclass, field
from pathlib import Path

from linuxlens.config import AppConfig
from linuxlens.models import CapabilityStatus
from linuxlens.tools.registry import ALLOW_LISTED_TOOLS


INSPECTION_BINARIES = (
    "lscpu",
    "lsblk",
    "free",
    "dmidecode",
    "lspci",
    "inxi",
    "nvidia-smi",
    "uname",
    "sudo",
)

INSPECTION_PATHS = (
    "/proc/cpuinfo",
    "/proc/meminfo",
    "/sys/class/dmi/id",
    "/sys/block",
    "/sys/class/drm",
    "/etc/os-release",
)


@dataclass
class SystemCapabilities:
    """Discovered binaries, kernel interfaces, and usable tools at startup."""

    binaries: dict[str, CapabilityStatus] = field(default_factory=dict)
    paths: dict[str, CapabilityStatus] = field(default_factory=dict)
    priv_helper_available: bool = False
    demo_mode: bool = False

    def has_binary(self, name: str) -> bool:
        status = self.binaries.get(name)
        return bool(status and status.available)

    def has_path(self, path: str) -> bool:
        status = self.paths.get(path)
        return bool(status and status.available)

    def binary_path(self, name: str) -> str | None:
        status = self.binaries.get(name)
        return status.resolved_path if status and status.available else None

    def available_tools(self) -> set[str]:
        """Return allow-listed tool names that have at least one usable data source."""
        if self.demo_mode:
            return set(ALLOW_LISTED_TOOLS.keys())

        usable: set[str] = set()
        for tool_name, defn in ALLOW_LISTED_TOOLS.items():
            has_primary = bool(defn.primary_binary and self.has_binary(defn.primary_binary))
            has_helper = bool(defn.requires_privilege and self.priv_helper_available)
            if defn.requires_primary_binary and not (has_primary or has_helper):
                continue
            has_fallback = any(self.has_path(p) for p in defn.fallback_sources)
            if has_primary or has_helper or has_fallback:
                usable.add(tool_name)
        return usable

    def unavailable_tool_reasons(self) -> dict[str, str]:
        """Explain why any allow-listed tool is unavailable."""
        reasons: dict[str, str] = {}
        available = self.available_tools()
        for tool_name, defn in ALLOW_LISTED_TOOLS.items():
            if tool_name not in available:
                missing_bin = defn.primary_binary or "none"
                if defn.requires_primary_binary:
                    reasons[tool_name] = (
                        f"Required binary '{missing_bin}' is absent (and no privilege helper running); "
                        "tool not offered to LLM. Use get_memory_summary for installed/available RAM."
                    )
                else:
                    fallbacks = ", ".join(defn.fallback_sources) or "none"
                    reasons[tool_name] = (
                        f"Primary binary '{missing_bin}' not found and fallback sources ({fallbacks}) unavailable."
                    )
        return reasons


def discover_capabilities(config: AppConfig) -> SystemCapabilities:
    """Inspect host binaries and /proc or /sys paths at startup without running commands."""
    if config.demo_mode:
        bins = {
            name: CapabilityStatus(
                name=name,
                available=True,
                resolved_path=f"/usr/bin/{name}",
                notes="demo fixture",
            )
            for name in INSPECTION_BINARIES
        }
        paths = {
            p: CapabilityStatus(name=p, available=True, resolved_path=p, notes="demo fixture")
            for p in INSPECTION_PATHS
        }
        return SystemCapabilities(
            binaries=bins,
            paths=paths,
            priv_helper_available=False,
            demo_mode=True,
        )

    binaries: dict[str, CapabilityStatus] = {}
    for binary in INSPECTION_BINARIES:
        resolved = shutil.which(binary)
        binaries[binary] = CapabilityStatus(
            name=binary,
            available=resolved is not None,
            resolved_path=resolved,
            notes="found via PATH" if resolved else "not installed or not in PATH",
        )

    paths: dict[str, CapabilityStatus] = {}
    for raw_path in INSPECTION_PATHS:
        exists = Path(raw_path).exists()
        paths[raw_path] = CapabilityStatus(
            name=raw_path,
            available=exists,
            resolved_path=raw_path if exists else None,
            notes="accessible" if exists else "not present on this system",
        )

    helper_exists = os.path.exists(config.priv_helper_socket) if os.name == "posix" else False
    return SystemCapabilities(
        binaries=binaries,
        paths=paths,
        priv_helper_available=helper_exists,
        demo_mode=False,
    )
