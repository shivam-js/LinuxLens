"""Unit tests for tool allow-list registry and strict Pydantic parameter schemas."""

from __future__ import annotations

import pytest

from linuxlens.tools.registry import (
    ALLOW_LISTED_TOOLS,
    list_openai_tool_schemas,
    validate_tool_call,
)


def test_all_seven_catalog_tools_registered() -> None:
    expected = {
        "get_cpu_info",
        "get_memory_summary",
        "get_memory_topology",
        "get_block_devices",
        "get_gpu_info",
        "get_system_identity",
        "get_os_info",
    }
    assert set(ALLOW_LISTED_TOOLS.keys()) == expected
    assert "run_command" not in ALLOW_LISTED_TOOLS


def test_unknown_tool_rejected() -> None:
    with pytest.raises(PermissionError, match="not allow-listed"):
        validate_tool_call("run_command", {"command": "ls -la"})


def test_extra_or_invalid_parameters_rejected() -> None:
    with pytest.raises(ValueError, match="Invalid parameters"):
        validate_tool_call("get_memory_topology", {"include_empty_slots": True, "cmd": "; rm -rf /"})

    with pytest.raises(ValueError, match="Invalid parameters"):
        validate_tool_call("get_block_devices", {"device_type": "nvme; id"})


def test_valid_parameter_schemas_and_openai_export() -> None:
    parsed = validate_tool_call("get_memory_topology", {"include_empty_slots": True})
    assert parsed.include_empty_slots is True  # type: ignore[attr-defined]

    schemas = list_openai_tool_schemas()
    assert len(schemas) == 7
    for item in schemas:
        assert item["type"] == "function"
        assert item["function"]["parameters"]["additionalProperties"] is False
