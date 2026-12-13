"""Configuration and privacy settings for LinuxLens."""

from __future__ import annotations

from enum import Enum
from pydantic import BaseModel, Field


class LLMProvider(str, Enum):
    """Supported LLM orchestration backends."""

    OFFLINE_DETERMINISTIC = "offline"
    OLLAMA = "ollama"
    OPENAI_COMPATIBLE = "openai_compatible"
    OPENAI_CLOUD = "openai_cloud"
    ANTHROPIC_CLOUD = "anthropic_cloud"


class AppConfig(BaseModel):
    """Runtime configuration with privacy-first defaults."""

    # Execution safety limits
    command_timeout_seconds: int = Field(default=5, ge=1, le=30)
    max_output_bytes: int = Field(default=1_048_576, ge=4096, le=10_485_760)
    allow_root: bool = Field(
        default=False,
        description="Must remain False in normal operation; app refuses to run as root.",
    )

    # Privilege boundary options
    use_scoped_sudo: bool = Field(default=True)
    priv_helper_socket: str = Field(default="/run/linuxlens/priv-helper.sock")

    # Cache freshness (seconds) per tool category
    static_cache_ttl_seconds: int = Field(default=3600, ge=0)
    dynamic_cache_ttl_seconds: int = Field(default=30, ge=0)

    # Privacy & LLM settings (local-first by default)
    provider: LLMProvider = Field(default=LLMProvider.OLLAMA)
    ollama_base_url: str = Field(default="http://127.0.0.1:11434")
    ollama_model: str = Field(default="llama3.2:3b")
    openai_base_url: str = Field(default="http://127.0.0.1:8000/v1")
    openai_model: str = Field(default="Qwen/Qwen2.5-7B-Instruct")
    openai_cloud_model: str = Field(default="gpt-4o-mini")
    openai_api_key_env: str = Field(default="OPENAI_API_KEY")
    anthropic_cloud_model: str = Field(default="claude-3-5-haiku-latest")
    anthropic_api_key_env: str = Field(default="ANTHROPIC_API_KEY")

    # Explicit cloud consent gate
    cloud_consent_granted: bool = Field(
        default=False,
        description="Must be explicitly True before any data can leave the machine.",
    )
    redact_sensitive_identifiers: bool = Field(
        default=True,
        description="Redact serial numbers, UUIDs, and hostnames by default.",
    )
    demo_mode: bool = Field(
        default=False,
        description="Use built-in realistic Linux laptop fixtures instead of host commands.",
    )
