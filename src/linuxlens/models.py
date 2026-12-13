"""Core data models: versioned normalized hardware envelopes and security events."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).isoformat()


class ToolStatus(str, Enum):
    """Explicit uncertainty and execution status for normalized tool results."""

    KNOWN = "known"
    PARTIAL = "partial"
    UNAVAILABLE = "unavailable"
    PERMISSION_DENIED = "permission_denied"
    UNSUPPORTED = "unsupported"
    PARSE_ERROR = "parse_error"


class HardwareFactEnvelope(BaseModel):
    """Versioned, normalized JSON envelope returned by all inspection tools."""

    schema_version: str = Field(default="1.0")
    tool: str
    status: ToolStatus
    collected_at: str = Field(default_factory=utc_now_iso)
    source: list[str] = Field(default_factory=list)
    data: dict[str, Any] = Field(default_factory=dict)
    unavailable: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    error: str | None = Field(default=None)
    diagnostics: dict[str, Any] | None = Field(
        default=None,
        exclude=True,
        description="Controlled local-only diagnostics (excluded from serialized/outbound JSON).",
    )


class SecurityEvent(BaseModel):
    """Audit record for blocked or invalid tool calls."""

    timestamp: str = Field(default_factory=utc_now_iso)
    event_type: str
    tool_name: str
    reason: str
    raw_arguments: dict[str, Any] = Field(default_factory=dict)


class CapabilityStatus(BaseModel):
    """Startup discovery status for a system inspection binary or sysfs/proc source."""

    name: str
    available: bool
    resolved_path: str | None = None
    notes: str = ""
