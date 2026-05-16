"""
Aegis Configuration Module.

Manages configuration for the Aegis daemon including model settings,
workspace paths, and logging preferences.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
import os

import yaml


@dataclass
class ModelConfig:
    """LLM model configuration."""
    default: str = "MiniMax-M2.7-highspeed"
    provider: str = "minimax-cn"
    model: str = ""
    api_key: str = ""
    api_key_env: str = "MINIMAX_API_KEY"
    base_url: str = "https://api.minimaxi.com/v1"
    api_mode: str = "chat_completions"
    max_tokens: int = 8192
    temperature: float = 0.7
    timeout: float = 120.0
    context_length: int = 128000
    reasoning: str = "medium"
    fallback_chain: list[dict[str, Any]] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not self.default and self.model:
            self.default = self.model
        if not self.model:
            self.model = self.default
        self.base_url = self.base_url.rstrip("/")

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary."""
        return {
            "default": self.default,
            "provider": self.provider,
            "model": self.default,
            "api_key": self.api_key,
            "api_key_env": self.api_key_env,
            "base_url": self.base_url,
            "api_mode": self.api_mode,
            "max_tokens": self.max_tokens,
            "temperature": self.temperature,
            "timeout": self.timeout,
            "context_length": self.context_length,
            "reasoning": self.reasoning,
            "fallback_chain": self.fallback_chain,
        }

    def to_public_dict(self) -> dict[str, Any]:
        """Convert to a dictionary safe for UI/API responses."""
        return {
            "default": self.default,
            "model": self.default,
            "provider": self.provider,
            "base_url": self.base_url,
            "api_key_env": self.api_key_env,
            "api_key_set": bool(self.resolved_api_key()),
            "api_mode": self.api_mode,
            "max_tokens": self.max_tokens,
            "temperature": self.temperature,
            "timeout": self.timeout,
            "context_length": self.context_length,
            "reasoning": self.reasoning,
            "fallback_chain": [
                {
                    "provider": str(item.get("provider", "")),
                    "model": str(item.get("model", "")),
                    "base_url": str(item.get("base_url", "")),
                    "api_mode": str(item.get("api_mode", "")),
                }
                for item in self.fallback_chain
                if isinstance(item, dict)
            ],
        }

    def resolved_api_key(self) -> str:
        """Resolve the API key from explicit config or configured env var."""
        if self.api_key:
            return self.api_key
        if self.api_key_env:
            return os.getenv(self.api_key_env, "")
        return ""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ModelConfig":
        """Create from dictionary."""
        default = data.get("default") or data.get("model") or "MiniMax-M2.7-highspeed"
        return cls(
            default=default,
            provider=data.get("provider", "minimax-cn"),
            model=data.get("model", default),
            api_key=data.get("api_key", ""),
            api_key_env=data.get("api_key_env", "MINIMAX_API_KEY"),
            base_url=data.get("base_url", "https://api.minimaxi.com/v1"),
            api_mode=data.get("api_mode", "chat_completions"),
            max_tokens=data.get("max_tokens", 8192),
            temperature=data.get("temperature", 0.7),
            timeout=data.get("timeout", 120.0),
            context_length=data.get("context_length", 128000),
            reasoning=data.get("reasoning", "medium"),
            fallback_chain=data.get("fallback_chain") if isinstance(data.get("fallback_chain"), list) else [],
        )


@dataclass
class ChannelConfig:
    """Messaging channel configuration."""
    id: str
    enabled: bool = False
    token_env: str = ""
    home_channel: str = ""
    pairing_enabled: bool = False
    policy: str = "disabled"
    settings: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary."""
        return {
            "id": self.id,
            "enabled": self.enabled,
            "token_env": self.token_env,
            "home_channel": self.home_channel,
            "pairing_enabled": self.pairing_enabled,
            "policy": self.policy,
            "settings": self.settings,
        }

    def to_public_dict(self) -> dict[str, Any]:
        """Convert to a dictionary safe for UI/API responses."""
        return {
            "id": self.id,
            "enabled": self.enabled,
            "token_env": self.token_env,
            "configured": bool(self.resolved_token()),
            "home_channel": self.home_channel,
            "pairing_enabled": self.pairing_enabled,
            "policy": self.policy,
            "settings": self.settings,
        }

    def resolved_token(self) -> str:
        """Resolve the channel token from the configured env var."""
        if self.token_env:
            return os.getenv(self.token_env, "")
        return ""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ChannelConfig":
        """Create from dictionary."""
        return cls(
            id=data.get("id", ""),
            enabled=bool(data.get("enabled", False)),
            token_env=data.get("token_env", ""),
            home_channel=data.get("home_channel", ""),
            pairing_enabled=bool(data.get("pairing_enabled", False)),
            policy=data.get("policy", "disabled"),
            settings=data.get("settings") if isinstance(data.get("settings"), dict) else {},
        )


@dataclass
class AegisConfig:
    """Main Aegis daemon configuration."""
    model: ModelConfig = field(default_factory=ModelConfig)
    channels: dict[str, ChannelConfig] = field(default_factory=dict)
    workspace_dir: Path = field(default_factory=lambda: Path("~/.aegis/workspace").expanduser())
    skills_dir: Path = field(default_factory=lambda: Path("~/.hermes/skills").expanduser())
    log_level: str = "INFO"
    socket_path: Path = field(init=False)
    db_path: Path = field(init=False)
    heartbeat_interval: int = 60  # seconds

    def __post_init__(self) -> None:
        """Initialize derived paths."""
        self.socket_path = Path("~/.aegis/aegis.sock").expanduser()
        self.db_path = Path("~/.aegis/aegis.db").expanduser()

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for serialization."""
        return {
            "model": self.model.to_dict(),
            "channels": {
                channel_id: channel.to_dict()
                for channel_id, channel in self.channels.items()
            },
            "workspace_dir": str(self.workspace_dir),
            "skills_dir": str(self.skills_dir),
            "log_level": self.log_level,
            "heartbeat_interval": self.heartbeat_interval,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "AegisConfig":
        """Create from dictionary."""
        model_config = ModelConfig.from_dict(data.get("model", {}))
        channels_data = data.get("channels") if isinstance(data.get("channels"), dict) else {}
        channels = {
            channel_id: ChannelConfig.from_dict({"id": channel_id, **(raw or {})})
            for channel_id, raw in channels_data.items()
            if isinstance(raw, dict)
        }
        return cls(
            model=model_config,
            channels=channels,
            workspace_dir=Path(data.get("workspace_dir", "~/.aegis/workspace")).expanduser(),
            skills_dir=Path(data.get("skills_dir", "~/.hermes/skills")).expanduser(),
            log_level=data.get("log_level", "INFO"),
            heartbeat_interval=data.get("heartbeat_interval", 60),
        )

    @classmethod
    def load_from_file(cls, path: Path) -> "AegisConfig":
        """
        Load configuration from a YAML file.

        Args:
            path: Path to the config.yaml file

        Returns:
            AegisConfig instance

        Raises:
            FileNotFoundError: If config file doesn't exist
            yaml.YAMLError: If config file is invalid YAML
        """
        if not path.exists():
            raise FileNotFoundError(f"Config file not found: {path}")

        with open(path) as f:
            data = yaml.safe_load(f)

        if data is None:
            data = {}

        return cls.from_dict(data)

    def save_to_file(self, path: Path) -> None:
        """
        Save configuration to a YAML file.

        Args:
            path: Path to save the config.yaml file
        """
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w") as f:
            yaml.safe_dump(self.to_dict(), f, default_flow_style=False)

    @classmethod
    def create_default(cls, path: Path) -> "AegisConfig":
        """
        Create a default configuration and save it to file.

        Args:
            path: Path to save the config.yaml file

        Returns:
            AegisConfig instance with default values
        """
        config = cls()
        config.save_to_file(path)
        return config
