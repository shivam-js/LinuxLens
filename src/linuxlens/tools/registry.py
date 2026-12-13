"""Allow-list tool registry mapping business-level tool names to fixed commands."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

from pydantic import BaseModel, ValidationError

from linuxlens.tools.schemas import (
    GetBlockDevicesParams,
    GetCpuInfoParams,
    GetGpuInfoParams,
    GetMemorySummaryParams,
    GetMemoryTopologyParams,
    GetOsInfoParams,
    GetSystemIdentityParams,
    StrictToolParams,
)


@dataclass(frozen=True)
class ToolDefinition:
    """Immutable definition of an allow-listed read-only inspection tool."""

    name: str
    description: str
    param_model: type[StrictToolParams]
    primary_binary: str | None
    fixed_args: tuple[str, ...]
    fallback_sources: tuple[str, ...]
    requires_privilege: bool = False
    requires_primary_binary: bool = False
    cache_category: Literal["static", "dynamic"] = "static"

    def to_openai_schema(self) -> dict[str, Any]:
        """Export OpenAI/Ollama-compatible function-calling schema."""
        raw_schema = self.param_model.model_json_schema()
        properties = raw_schema.get("properties", {})
        required = raw_schema.get("required", [])
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": {
                    "type": "object",
                    "properties": properties,
                    "required": required,
                    "additionalProperties": False,
                },
            },
        }


ALLOW_LISTED_TOOLS: dict[str, ToolDefinition] = {
    "get_cpu_info": ToolDefinition(
        name="get_cpu_info",
        description=(
            "Retrieves CPU model, architecture, physical cores, logical threads, "
            "sockets, clock speeds, and optionally instruction flags."
        ),
        param_model=GetCpuInfoParams,
        primary_binary="lscpu",
        fixed_args=(),
        fallback_sources=("/proc/cpuinfo",),
        requires_privilege=False,
        cache_category="static",
    ),
    "get_memory_summary": ToolDefinition(
        name="get_memory_summary",
        description=(
            "Retrieves total installed RAM, currently used, free, and available memory "
            "in bytes, plus swap usage."
        ),
        param_model=GetMemorySummaryParams,
        primary_binary="free",
        fixed_args=("-b",),
        fallback_sources=("/proc/meminfo",),
        requires_privilege=False,
        cache_category="dynamic",
    ),
    "get_memory_topology": ToolDefinition(
        name="get_memory_topology",
        description=(
            "Retrieves physical RAM details including installed capacity, total slots, "
            "available slots, speed, and maximum supported motherboard capacity when exposed."
        ),
        param_model=GetMemoryTopologyParams,
        primary_binary="dmidecode",
        fixed_args=("-t", "memory"),
        fallback_sources=("/proc/meminfo", "/sys/class/dmi/id"),
        requires_privilege=True,
        requires_primary_binary=True,
        cache_category="static",
    ),
    "get_block_devices": ToolDefinition(
        name="get_block_devices",
        description=(
            "Retrieves storage block devices including device names, sizes in bytes, "
            "type, mountpoints, model, rotational status, and transport interface (e.g., nvme, sata)."
        ),
        param_model=GetBlockDevicesParams,
        primary_binary="lsblk",
        fixed_args=("-J", "-b", "-o", "NAME,SIZE,TYPE,MOUNTPOINT,MODEL,ROTA,TRAN"),
        fallback_sources=("/sys/block",),
        requires_privilege=False,
        cache_category="dynamic",
    ),
    "get_gpu_info": ToolDefinition(
        name="get_gpu_info",
        description=(
            "Retrieves GPU vendor, model, PCI slot, kernel driver, and NVIDIA driver/VRAM "
            "details when nvidia-smi is installed."
        ),
        param_model=GetGpuInfoParams,
        primary_binary="lspci",
        fixed_args=("-nnk",),
        fallback_sources=("/sys/class/drm",),
        requires_privilege=False,
        cache_category="static",
    ),
    "get_system_identity": ToolDefinition(
        name="get_system_identity",
        description=(
            "Retrieves laptop vendor, product name, hardware version, and BIOS metadata "
            "from DMI/sysfs where permitted (serials and UUIDs redacted by default)."
        ),
        param_model=GetSystemIdentityParams,
        primary_binary=None,
        fixed_args=(),
        fallback_sources=("/sys/class/dmi/id",),
        requires_privilege=False,
        cache_category="static",
    ),
    "get_os_info": ToolDefinition(
        name="get_os_info",
        description=(
            "Retrieves Linux distribution name, version, kernel release, and machine architecture."
        ),
        param_model=GetOsInfoParams,
        primary_binary="uname",
        fixed_args=("-a",),
        fallback_sources=("/etc/os-release",),
        requires_privilege=False,
        cache_category="static",
    ),
}


def get_tool_definition(tool_name: str) -> ToolDefinition | None:
    """Return the ToolDefinition if allow-listed, otherwise None."""
    return ALLOW_LISTED_TOOLS.get(tool_name)


def validate_tool_call(tool_name: str, raw_args: dict[str, Any] | None) -> BaseModel:
    """Validate that tool_name is allow-listed and arguments conform strictly to its schema."""
    definition = get_tool_definition(tool_name)
    if definition is None:
        raise PermissionError(f"Unauthorized tool execution attempt: '{tool_name}' is not allow-listed.")
    args = raw_args if raw_args is not None else {}
    if not isinstance(args, dict):
        raise ValueError(f"Invalid arguments for '{tool_name}': expected JSON object.")
    try:
        return definition.param_model.model_validate(args)
    except ValidationError as exc:
        raise ValueError(f"Invalid parameters for '{tool_name}': {exc}") from exc


def list_openai_tool_schemas(available_tools: set[str] | None = None) -> list[dict[str, Any]]:
    """Return tool schemas for all (or only discovered/available) allow-listed tools."""
    schemas: list[dict[str, Any]] = []
    for name, definition in ALLOW_LISTED_TOOLS.items():
        if available_tools is not None and name not in available_tools:
            continue
        schemas.append(definition.to_openai_schema())
    return schemas
