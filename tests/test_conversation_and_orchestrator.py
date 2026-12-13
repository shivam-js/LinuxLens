"""Tests for multi-turn conversation, follow-up resolution, and cache TTL."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from linuxlens.config import AppConfig, LLMProvider
from linuxlens.conversation import ConversationManager
from linuxlens.discovery import discover_capabilities
from linuxlens.models import HardwareFactEnvelope, ToolStatus
from linuxlens.orchestrator import HardwareOrchestrator
from linuxlens.tool_executor import ToolExecutor


def test_followup_gpu_and_ram_cache_hit() -> None:
    config = AppConfig(demo_mode=True, provider=LLMProvider.OFFLINE_DETERMINISTIC)
    caps = discover_capabilities(config)
    executor = ToolExecutor(config, caps)
    conv = ConversationManager(config)
    orch = HardwareOrchestrator(config, caps, executor, conv)

    r1 = orch.handle_question("How much RAM do I have?")
    assert "get_memory_summary" in r1.tools_executed
    assert "15.00 GiB" in r1.answer

    # Follow-up about upgrading RAM: summary is cached, topology is executed
    r2 = orch.handle_question("Can I add more RAM?")
    assert "get_memory_summary" in r2.tools_from_cache
    assert "get_memory_topology" in r2.tools_executed
    assert "64.00 GiB" in r2.answer

    # Follow-up changing topic to GPU
    r3 = orch.handle_question("And what about the GPU?")
    assert "get_gpu_info" in r3.tools_executed
    assert "amdgpu" in r3.answer


def test_cache_ttl_invalidation() -> None:
    config = AppConfig(dynamic_cache_ttl_seconds=30, static_cache_ttl_seconds=3600)
    conv = ConversationManager(config)

    old_time = (datetime.now(timezone.utc) - timedelta(seconds=60)).isoformat()
    env = HardwareFactEnvelope(
        tool="get_memory_summary",
        status=ToolStatus.KNOWN,
        collected_at=old_time,
        data={"total_bytes": 1024},
    )
    conv.store_fact(env)
    assert conv.get_fresh_fact("get_memory_summary") is None


def test_topic_switching_across_multi_turn_conversation() -> None:
    config = AppConfig(demo_mode=True, provider=LLMProvider.OFFLINE_DETERMINISTIC)
    caps = discover_capabilities(config)
    orch = HardwareOrchestrator(config, caps, ToolExecutor(config, caps), ConversationManager(config))

    r_ram = orch.handle_question("How much RAM do I have?")
    assert "get_memory_summary" in r_ram.tools_executed

    r_disk = orch.handle_question("Is my SSD NVMe?")
    assert "get_block_devices" in r_disk.tools_executed

    r_os = orch.handle_question("What Linux distro and kernel am I running?")
    assert "get_os_info" in r_os.tools_executed

    r_cpu = orch.handle_question("And what CPU does it have?")
    assert "get_cpu_info" in r_cpu.tools_executed
    assert "Ryzen 7 7840U" in r_cpu.answer
