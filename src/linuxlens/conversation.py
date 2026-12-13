"""Conversation state manager with separate trusted hardware fact cache."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from linuxlens.config import AppConfig
from linuxlens.models import HardwareFactEnvelope
from linuxlens.tools.registry import get_tool_definition


class ConversationManager:
    """Maintains recent dialogue history separately from cached normalized hardware facts."""

    def __init__(self, config: AppConfig, max_history_turns: int = 20) -> None:
        self.config = config
        self.max_history_turns = max_history_turns
        self.history: list[dict[str, str]] = []
        self.fact_cache: dict[str, HardwareFactEnvelope] = {}
        self.last_topic: str | None = None

    def add_turn(self, role: str, content: str) -> None:
        """Append a user or assistant turn to dialogue history."""
        if role not in ("user", "assistant"):
            raise ValueError(f"Invalid role: {role}")
        self.history.append({"role": role, "content": content})
        if len(self.history) > self.max_history_turns * 2:
            self.history = self.history[-(self.max_history_turns * 2) :]

    def is_stale(self, envelope: HardwareFactEnvelope, now: datetime | None = None) -> bool:
        """Check whether a cached fact envelope has exceeded its category TTL."""
        defn = get_tool_definition(envelope.tool)
        ttl = (
            self.config.dynamic_cache_ttl_seconds
            if (defn and defn.cache_category == "dynamic")
            else self.config.static_cache_ttl_seconds
        )
        if ttl <= 0:
            return True

        current = now or datetime.now(timezone.utc)
        collected = datetime.fromisoformat(envelope.collected_at)
        if collected.tzinfo is None:
            collected = collected.replace(tzinfo=timezone.utc)
        age_seconds = (current - collected).total_seconds()
        return age_seconds > ttl

    def get_fresh_fact(self, tool_name: str, now: datetime | None = None) -> HardwareFactEnvelope | None:
        """Return cached fact envelope if present and not stale."""
        env = self.fact_cache.get(tool_name)
        if env is None:
            return None
        if self.is_stale(env, now=now):
            return None
        return env

    def store_fact(self, envelope: HardwareFactEnvelope) -> None:
        """Store a normalized hardware fact envelope in the trusted cache."""
        self.fact_cache[envelope.tool] = envelope

    def clear(self) -> None:
        """Reset both conversation history and cached hardware facts."""
        self.history.clear()
        self.fact_cache.clear()
        self.last_topic = None

    def cache_summary(self) -> list[dict[str, Any]]:
        """Return metadata about currently cached hardware facts."""
        now = datetime.now(timezone.utc)
        return [
            {
                "tool": name,
                "status": env.status.value,
                "collected_at": env.collected_at,
                "stale": self.is_stale(env, now=now),
                "sources": env.source,
            }
            for name, env in self.fact_cache.items()
        ]
