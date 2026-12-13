"""Strict Pydantic parameter schemas for all allow-listed hardware tools."""

from __future__ import annotations

from enum import Enum
from pydantic import BaseModel, ConfigDict, Field


class StrictToolParams(BaseModel):
    """Base schema rejecting any unexpected/unvalidated parameters."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class EmptyParams(StrictToolParams):
    """Schema for tools that accept no arguments."""


class GetCpuInfoParams(StrictToolParams):
    """Parameters for get_cpu_info."""

    include_flags: bool = Field(
        default=False,
        description="Set true to include CPU instruction set flags.",
    )


class GetMemorySummaryParams(StrictToolParams):
    """Parameters for get_memory_summary."""


class GetMemoryTopologyParams(StrictToolParams):
    """Parameters for get_memory_topology (matches Section 5.1 specification)."""

    include_empty_slots: bool = Field(
        default=False,
        description="Set true to return details on unused memory slots.",
    )


class BlockDeviceFilter(str, Enum):
    """Allowed filter values for block devices."""

    ALL = "all"
    DISK = "disk"
    PART = "part"


class GetBlockDevicesParams(StrictToolParams):
    """Parameters for get_block_devices."""

    device_type: BlockDeviceFilter = Field(
        default=BlockDeviceFilter.ALL,
        description="Filter returned block devices: 'all', 'disk', or 'part'.",
    )


class GetGpuInfoParams(StrictToolParams):
    """Parameters for get_gpu_info."""

    include_driver_details: bool = Field(
        default=True,
        description="Set true to query kernel driver and nvidia-smi details when available.",
    )


class GetSystemIdentityParams(StrictToolParams):
    """Parameters for get_system_identity."""

    include_bios: bool = Field(
        default=True,
        description="Set true to include BIOS vendor, version, and release date.",
    )


class GetOsInfoParams(StrictToolParams):
    """Parameters for get_os_info."""
