"""LLM & deterministic offline orchestrator with strict privacy consent gate."""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from typing import Any

import requests

from linuxlens.answer import SYSTEM_INSTRUCTION, generate_grounded_answer
from linuxlens.config import AppConfig, LLMProvider
from linuxlens.conversation import ConversationManager
from linuxlens.discovery import SystemCapabilities
from linuxlens.models import HardwareFactEnvelope, ToolStatus
from linuxlens.tool_executor import ToolExecutor
from linuxlens.tools.registry import list_openai_tool_schemas


class CloudConsentRequiredError(PermissionError):
    """Raised when a cloud LLM provider is selected without explicit user consent."""


_SENSITIVE_KEYS = frozenset({"serial", "product_serial", "board_serial", "uuid", "product_uuid", "hostname", "raw_output"})


def redact_payload_for_outbound(payload: dict[str, Any]) -> dict[str, Any]:
    """Strip device identifiers and raw command output before sending facts to a cloud API."""
    cleaned: dict[str, Any] = {}
    for k, v in payload.items():
        if k.lower() in _SENSITIVE_KEYS:
            cleaned[k] = "[REDACTED]"
        elif isinstance(v, dict):
            cleaned[k] = redact_payload_for_outbound(v)
        elif isinstance(v, list):
            cleaned[k] = [
                redact_payload_for_outbound(item) if isinstance(item, dict) else item
                for item in v
            ]
        else:
            cleaned[k] = v
    return cleaned


@dataclass
class TurnResult:
    """Result of one user turn, including tools called, cache hits, and grounded answer."""

    answer: str
    tools_executed: list[str] = field(default_factory=list)
    tools_from_cache: list[str] = field(default_factory=list)
    envelopes: list[HardwareFactEnvelope] = field(default_factory=list)
    provider_used: str = "offline"


def select_tools_deterministic(
    question: str,
    last_topic: str | None = None,
) -> tuple[list[tuple[str, dict[str, Any]]], str | None]:
    """
    Determine which allow-listed tools and arguments are needed for a natural-language question,
    handling multi-turn follow-ups cleanly.
    """
    q = question.lower().strip()
    selected: list[tuple[str, dict[str, Any]]] = []
    topic: str | None = last_topic

    is_ram = bool(re.search(r"\b(ram|memory|dimm|sodimm|slot|slots|upgrade)\b", q))
    is_gpu = bool(re.search(r"\b(gpu|graphics|vga|nvidia|amdgpu|radeon|vram|display)\b", q))
    is_storage = bool(re.search(r"\b(ssd|hdd|nvme|sata|disk|drive|storage|partition|mount|lsblk)\b", q))
    is_cpu = bool(re.search(r"\b(cpu|processor|core|cores|thread|threads|ryzen|intel|ghz|mhz|arch)\b", q))
    is_os = bool(re.search(r"\b(os|distro|distribution|ubuntu|fedora|arch|kernel|linux|version)\b", q))
    is_identity = bool(re.search(r"\b(laptop|model|vendor|manufacturer|bios|motherboard|product)\b", q))

    if is_ram:
        topic = "ram"
        selected.append(("get_memory_summary", {}))
        if any(w in q for w in ("more", "add", "upgrade", "slot", "slots", "max", "maximum", "capacity", "dimm")):
            selected.append(("get_memory_topology", {"include_empty_slots": True}))
    if is_gpu:
        topic = "gpu"
        selected.append(("get_gpu_info", {"include_driver_details": True}))
    if is_storage:
        topic = "storage"
        selected.append(("get_block_devices", {"device_type": "all"}))
    if is_cpu:
        topic = "cpu"
        selected.append(("get_cpu_info", {"include_flags": "flag" in q}))
    if is_os:
        topic = "os"
        selected.append(("get_os_info", {}))
    if is_identity and not is_ram:
        topic = "identity"
        selected.append(("get_system_identity", {"include_bios": True}))

    # Handle follow-ups like "can I upgrade it?" or "how many slots?" referring to previous topic
    if not selected and last_topic == "ram" and any(w in q for w in ("upgrade", "more", "how much", "slot", "it")):
        topic = "ram"
        selected.append(("get_memory_summary", {}))
        selected.append(("get_memory_topology", {"include_empty_slots": True}))

    # Broad overview query ("tell me about my laptop", "system specs")
    if not selected and any(w in q for w in ("spec", "specs", "hardware", "system", "overview", "laptop")):
        topic = "overview"
        selected = [
            ("get_system_identity", {"include_bios": True}),
            ("get_os_info", {}),
            ("get_cpu_info", {"include_flags": False}),
            ("get_memory_summary", {}),
            ("get_block_devices", {"device_type": "all"}),
            ("get_gpu_info", {"include_driver_details": True}),
        ]

    return selected, topic


class HardwareOrchestrator:
    """Coordinates conversation state, privacy gate, LLM/deterministic tool selection, and execution."""

    def __init__(
        self,
        config: AppConfig,
        capabilities: SystemCapabilities,
        executor: ToolExecutor,
        conversation: ConversationManager,
    ) -> None:
        self.config = config
        self.capabilities = capabilities
        self.executor = executor
        self.conversation = conversation

    def _check_privacy_gate(self) -> None:
        if self.config.provider in (LLMProvider.OPENAI_CLOUD, LLMProvider.ANTHROPIC_CLOUD):
            if not self.config.cloud_consent_granted:
                raise CloudConsentRequiredError(
                    f"Cloud provider '{self.config.provider.value}' requires explicit user consent "
                    "(pass --allow-cloud or grant consent in /privacy) before any hardware facts "
                    "can leave this machine."
                )

    def handle_question(self, question: str) -> TurnResult:
        """Process a user question using Ask -> Gather -> Answer with caching and safety checks."""
        self._check_privacy_gate()
        self.conversation.add_turn("user", question)

        if self.config.provider == LLMProvider.OLLAMA:
            try:
                result = self._run_ollama_loop(question)
                self.conversation.add_turn("assistant", result.answer)
                return result
            except (requests.RequestException, ValueError, KeyError):
                # Graceful fallback to local deterministic orchestrator when Ollama isn't running
                pass
        elif self.config.provider == LLMProvider.OPENAI_COMPATIBLE:
            try:
                result = self._run_openai_loop(
                    question,
                    base_url=self.config.openai_base_url,
                    model=self.config.openai_model,
                    api_key=None,
                    is_cloud=False,
                )
                self.conversation.add_turn("assistant", result.answer)
                return result
            except (requests.RequestException, ValueError, KeyError):
                pass
        elif self.config.provider == LLMProvider.OPENAI_CLOUD:
            api_key = os.environ.get(self.config.openai_api_key_env, "")
            if not api_key:
                raise ValueError(f"Missing environment variable '{self.config.openai_api_key_env}' for OpenAI cloud.")
            result = self._run_openai_loop(
                question,
                base_url="https://api.openai.com/v1",
                model=self.config.openai_cloud_model,
                api_key=api_key,
                is_cloud=True,
            )
            self.conversation.add_turn("assistant", result.answer)
            return result
        elif self.config.provider == LLMProvider.ANTHROPIC_CLOUD:
            api_key = os.environ.get(self.config.anthropic_api_key_env, "")
            if not api_key:
                raise ValueError(
                    f"Missing environment variable '{self.config.anthropic_api_key_env}' for Anthropic cloud."
                )
            result = self._run_anthropic_cloud_loop(question, api_key=api_key)
            self.conversation.add_turn("assistant", result.answer)
            return result

        result = self._run_deterministic(question)
        self.conversation.add_turn("assistant", result.answer)
        return result

    def _gather_tool(self, tool_name: str, args: dict[str, Any]) -> tuple[HardwareFactEnvelope, bool]:
        """Return (envelope, from_cache)."""
        cached = self.conversation.get_fresh_fact(tool_name)
        if cached is not None:
            return cached, True
        env = self.executor.execute(tool_name, args)
        self.conversation.store_fact(env)
        return env, False

    def _run_deterministic(self, question: str) -> TurnResult:
        planned, new_topic = select_tools_deterministic(question, self.conversation.last_topic)
        self.conversation.last_topic = new_topic

        envelopes: list[HardwareFactEnvelope] = []
        executed: list[str] = []
        from_cache: list[str] = []

        available = self.capabilities.available_tools()
        unavail_reasons = self.capabilities.unavailable_tool_reasons()

        for tool_name, args in planned:
            if tool_name not in available:
                envelopes.append(
                    HardwareFactEnvelope(
                        tool=tool_name,
                        status=ToolStatus.UNAVAILABLE,
                        unavailable=[unavail_reasons.get(tool_name, f"{tool_name} is not available on this system")],
                    )
                )
                continue
            env, cached = self._gather_tool(tool_name, args)
            envelopes.append(env)
            if cached:
                from_cache.append(tool_name)
            else:
                executed.append(tool_name)

        answer = generate_grounded_answer(question, envelopes)
        return TurnResult(
            answer=answer,
            tools_executed=executed,
            tools_from_cache=from_cache,
            envelopes=envelopes,
            provider_used="offline-deterministic",
        )

    def _execute_tool_call(
        self,
        name: str,
        raw_args: dict[str, Any] | str,
        executed: list[str],
        from_cache: list[str],
        envelopes: list[HardwareFactEnvelope],
        redact_outbound: bool = False,
    ) -> dict[str, Any]:
        """Shared tool-call validation, caching, execution, and optional cloud redaction."""
        if isinstance(raw_args, str):
            parsed_args = json.loads(raw_args) if raw_args.strip() else {}
        else:
            parsed_args = raw_args or {}

        try:
            env, cached = self._gather_tool(name, parsed_args)
            envelopes.append(env)
            if cached:
                from_cache.append(name)
            else:
                executed.append(name)
            payload = env.model_dump()
            return redact_payload_for_outbound(payload) if redact_outbound else payload
        except (PermissionError, ValueError) as exc:
            return {"error": str(exc), "blocked": True}

    def _run_ollama_loop(self, question: str) -> TurnResult:
        """Run local Ollama tool-calling loop against 127.0.0.1."""
        available = self.capabilities.available_tools()
        tools = list_openai_tool_schemas(available_tools=available)
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": SYSTEM_INSTRUCTION},
            *self.conversation.history[-6:],
        ]

        executed: list[str] = []
        from_cache: list[str] = []
        envelopes: list[HardwareFactEnvelope] = []

        for _ in range(4):
            resp = requests.post(
                f"{self.config.ollama_base_url.rstrip('/')}/api/chat",
                json={
                    "model": self.config.ollama_model,
                    "messages": messages,
                    "tools": tools,
                    "stream": False,
                },
                timeout=30,
            )
            resp.raise_for_status()
            payload = resp.json()
            msg = payload.get("message", {})
            tool_calls = msg.get("tool_calls") or []
            if not tool_calls:
                content = msg.get("content") or generate_grounded_answer(question, envelopes)
                return TurnResult(
                    answer=content,
                    tools_executed=executed,
                    tools_from_cache=from_cache,
                    envelopes=envelopes,
                    provider_used=f"ollama:{self.config.ollama_model}",
                )

            messages.append(msg)
            for tc in tool_calls:
                fn = tc.get("function", {})
                tool_payload = self._execute_tool_call(
                    fn.get("name", ""),
                    fn.get("arguments", {}),
                    executed,
                    from_cache,
                    envelopes,
                    redact_outbound=False,
                )
                messages.append({"role": "tool", "content": json.dumps(tool_payload)})

        answer = generate_grounded_answer(question, envelopes)
        return TurnResult(
            answer=answer,
            tools_executed=executed,
            tools_from_cache=from_cache,
            envelopes=envelopes,
            provider_used=f"ollama:{self.config.ollama_model}",
        )

    def _run_openai_loop(
        self,
        question: str,
        base_url: str,
        model: str,
        api_key: str | None,
        is_cloud: bool,
    ) -> TurnResult:
        """Run OpenAI-compatible tool-calling loop (local vLLM/llama.cpp or consent-gated OpenAI)."""
        available = self.capabilities.available_tools()
        tools = list_openai_tool_schemas(available_tools=available)
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": SYSTEM_INSTRUCTION},
            *self.conversation.history[-6:],
        ]
        headers = {"Content-Type": "application/json"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"

        executed: list[str] = []
        from_cache: list[str] = []
        envelopes: list[HardwareFactEnvelope] = []
        provider_label = f"{'openai-cloud' if is_cloud else 'openai-local'}:{model}"

        for _ in range(4):
            resp = requests.post(
                f"{base_url.rstrip('/')}/chat/completions",
                headers=headers,
                json={"model": model, "messages": messages, "tools": tools},
                timeout=30,
            )
            resp.raise_for_status()
            choice = resp.json()["choices"][0]["message"]
            tool_calls = choice.get("tool_calls") or []
            if not tool_calls:
                content = choice.get("content") or generate_grounded_answer(question, envelopes)
                return TurnResult(
                    answer=content,
                    tools_executed=executed,
                    tools_from_cache=from_cache,
                    envelopes=envelopes,
                    provider_used=provider_label,
                )

            messages.append(choice)
            for tc in tool_calls:
                fn = tc.get("function", {})
                tool_payload = self._execute_tool_call(
                    fn.get("name", ""),
                    fn.get("arguments", {}),
                    executed,
                    from_cache,
                    envelopes,
                    redact_outbound=is_cloud,
                )
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc.get("id", ""),
                        "content": json.dumps(tool_payload),
                    }
                )

        return TurnResult(
            answer=generate_grounded_answer(question, envelopes),
            tools_executed=executed,
            tools_from_cache=from_cache,
            envelopes=envelopes,
            provider_used=provider_label,
        )

    def _run_anthropic_cloud_loop(self, question: str, api_key: str) -> TurnResult:
        """Run consent-gated Anthropic Claude Haiku tool-calling loop with outbound redaction."""
        available = self.capabilities.available_tools()
        openai_tools = list_openai_tool_schemas(available_tools=available)
        anthropic_tools = [
            {
                "name": t["function"]["name"],
                "description": t["function"]["description"],
                "input_schema": t["function"]["parameters"],
            }
            for t in openai_tools
        ]
        messages: list[dict[str, Any]] = [*self.conversation.history[-6:]]
        headers = {
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }

        executed: list[str] = []
        from_cache: list[str] = []
        envelopes: list[HardwareFactEnvelope] = []
        provider_label = f"anthropic-cloud:{self.config.anthropic_cloud_model}"

        for _ in range(4):
            resp = requests.post(
                "https://api.anthropic.com/v1/messages",
                headers=headers,
                json={
                    "model": self.config.anthropic_cloud_model,
                    "max_tokens": 1024,
                    "system": SYSTEM_INSTRUCTION,
                    "messages": messages,
                    "tools": anthropic_tools,
                },
                timeout=30,
            )
            resp.raise_for_status()
            blocks = resp.json().get("content", [])
            tool_uses = [b for b in blocks if b.get("type") == "tool_use"]
            if not tool_uses:
                text_parts = [b.get("text", "") for b in blocks if b.get("type") == "text"]
                content = "\n".join(p for p in text_parts if p).strip() or generate_grounded_answer(
                    question, envelopes
                )
                return TurnResult(
                    answer=content,
                    tools_executed=executed,
                    tools_from_cache=from_cache,
                    envelopes=envelopes,
                    provider_used=provider_label,
                )

            messages.append({"role": "assistant", "content": blocks})
            tool_results = []
            for tu in tool_uses:
                tool_payload = self._execute_tool_call(
                    tu.get("name", ""),
                    tu.get("input", {}),
                    executed,
                    from_cache,
                    envelopes,
                    redact_outbound=True,
                )
                tool_results.append(
                    {
                        "type": "tool_result",
                        "tool_use_id": tu.get("id", ""),
                        "content": json.dumps(tool_payload),
                    }
                )
            messages.append({"role": "user", "content": tool_results})

        return TurnResult(
            answer=generate_grounded_answer(question, envelopes),
            tools_executed=executed,
            tools_from_cache=from_cache,
            envelopes=envelopes,
            provider_used=provider_label,
        )
