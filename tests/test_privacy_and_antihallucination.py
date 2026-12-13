"""Anti-hallucination and privacy/offline enforcement tests."""

from __future__ import annotations

from unittest.mock import patch

import pytest

from linuxlens.answer import generate_grounded_answer
from linuxlens.config import AppConfig, LLMProvider
from linuxlens.conversation import ConversationManager
from linuxlens.discovery import discover_capabilities
from linuxlens.models import HardwareFactEnvelope, ToolStatus
from linuxlens.orchestrator import (
    CloudConsentRequiredError,
    HardwareOrchestrator,
    redact_payload_for_outbound,
)
from linuxlens.tool_executor import ToolExecutor


def test_anti_hallucination_when_max_ram_unavailable() -> None:
    summary = HardwareFactEnvelope(
        tool="get_memory_summary",
        status=ToolStatus.KNOWN,
        source=["/proc/meminfo"],
        data={"total_bytes": 16 * 1024**3, "available_bytes": 8 * 1024**3, "used_bytes": 8 * 1024**3},
    )
    topology = HardwareFactEnvelope(
        tool="get_memory_topology",
        status=ToolStatus.PARTIAL,
        source=["/proc/meminfo"],
        data={
            "installed_bytes": 16 * 1024**3,
            "total_slots": None,
            "used_slots": None,
            "free_slots": None,
            "maximum_capacity_bytes": None,
            "modules": [],
        },
        unavailable=["maximum_capacity_bytes: permission denied (dmidecode requires scoped sudo)"],
    )
    answer = generate_grounded_answer("Can I add more RAM?", [summary, topology])
    assert "cannot determine" in answer.lower()
    assert "permission denied" in answer.lower()


def test_cloud_provider_blocked_without_explicit_consent() -> None:
    config = AppConfig(
        demo_mode=True,
        provider=LLMProvider.OPENAI_CLOUD,
        cloud_consent_granted=False,
    )
    caps = discover_capabilities(config)
    orch = HardwareOrchestrator(config, caps, ToolExecutor(config, caps), ConversationManager(config))

    with pytest.raises(CloudConsentRequiredError, match="explicit user consent"):
        orch.handle_question("How much RAM do I have?")


def test_offline_mode_makes_zero_network_calls() -> None:
    config = AppConfig(demo_mode=True, provider=LLMProvider.OFFLINE_DETERMINISTIC)
    caps = discover_capabilities(config)
    orch = HardwareOrchestrator(config, caps, ToolExecutor(config, caps), ConversationManager(config))

    with patch("linuxlens.orchestrator.requests.post", side_effect=AssertionError("Network call attempted!")):
        res = orch.handle_question("Is my SSD NVMe?")

    assert "nvme" in res.answer.lower()
    assert "Samsung SSD 980 PRO 1TB" in res.answer


def test_outbound_redaction_strips_sensitive_identifiers() -> None:
    payload = {
        "tool": "get_system_identity",
        "data": {
            "sys_vendor": "Framework",
            "serial": "ABC-SECRET-123",
            "product_uuid": "0000-1111",
            "raw_output": "sensitive dump",
        },
    }
    redacted = redact_payload_for_outbound(payload)
    assert redacted["data"]["sys_vendor"] == "Framework"
    assert redacted["data"]["serial"] == "[REDACTED]"
    assert redacted["data"]["product_uuid"] == "[REDACTED]"
    assert redacted["data"]["raw_output"] == "[REDACTED]"


def test_openai_compatible_tool_loop_blocks_unknown_tool() -> None:
    from unittest.mock import MagicMock

    config = AppConfig(demo_mode=True, provider=LLMProvider.OPENAI_COMPATIBLE)
    caps = discover_capabilities(config)
    orch = HardwareOrchestrator(config, caps, ToolExecutor(config, caps), ConversationManager(config))

    resp1 = MagicMock()
    resp1.json.return_value = {
        "choices": [
            {
                "message": {
                    "role": "assistant",
                    "tool_calls": [
                        {"id": "call_1", "function": {"name": "run_command", "arguments": '{"command": "id"}'}},
                        {"id": "call_2", "function": {"name": "get_os_info", "arguments": "{}"}},
                    ],
                }
            }
        ]
    }
    resp2 = MagicMock()
    resp2.json.return_value = {
        "choices": [{"message": {"role": "assistant", "content": "Ubuntu 24.04.1 LTS on kernel 6.8.0-45-generic."}}]
    }

    with patch("linuxlens.orchestrator.requests.post", side_effect=[resp1, resp2]) as mock_post:
        res = orch.handle_question("What OS am I running?")

    assert mock_post.call_count == 2
    assert "get_os_info" in res.tools_executed
    assert "run_command" not in res.tools_executed
    assert "Ubuntu 24.04.1 LTS" in res.answer
    assert res.provider_used.startswith("openai-local:")
