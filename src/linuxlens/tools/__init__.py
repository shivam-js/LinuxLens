"""Allow-listed hardware inspection tools and strict parameter schemas."""

from linuxlens.tools.registry import (
    ALLOW_LISTED_TOOLS,
    ToolDefinition,
    get_tool_definition,
    list_openai_tool_schemas,
    validate_tool_call,
)
from linuxlens.tools.schemas import (
    EmptyParams,
    GetBlockDevicesParams,
    GetCpuInfoParams,
    GetGpuInfoParams,
    GetMemorySummaryParams,
    GetMemoryTopologyParams,
    GetOsInfoParams,
    GetSystemIdentityParams,
)

__all__ = [
    "ALLOW_LISTED_TOOLS",
    "EmptyParams",
    "GetBlockDevicesParams",
    "GetCpuInfoParams",
    "GetGpuInfoParams",
    "GetMemorySummaryParams",
    "GetMemoryTopologyParams",
    "GetOsInfoParams",
    "GetSystemIdentityParams",
    "ToolDefinition",
    "get_tool_definition",
    "list_openai_tool_schemas",
    "validate_tool_call",
]
