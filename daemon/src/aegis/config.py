"""
Aegis Configuration Module.

Manages configuration for the Aegis daemon including model settings,
workspace paths, and logging preferences.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


@dataclass
class ModelConfig:
    """LLM model configuration."""
    provider: str = "minimax"
    model: str = "MiniMax-M2.5"
    api_key: str = ""
    base_url: str = "https://api.minimax.chat/v1"
    max_tokens: int = 8192
    temperature: float = 0.7

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary."""
        return {
            "provider": self.provider,
            "model": self.model,
            "api_key": self.api_key,
            "base_url": self.base_url,
            "max_tokens": self.max_tokens,
            "temperature": self.temperature,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ModelConfig":
        """Create from dictionary."""
        return cls(
            provider=data.get("provider", "minimax"),
            model=data.get("model", "MiniMax-M2.5"),
            api_key=data.get("api_key", ""),
            base_url=data.get("base_url", "https://api.minimax.chat/v1"),
            max_tokens=data.get("max_tokens", 8192),
            temperature=data.get("temperature", 0.7),
        )


@dataclass
class AegisConfig:
    """Main Aegis daemon configuration."""
    model: ModelConfig = field(default_factory=ModelConfig)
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
            "workspace_dir": str(self.workspace_dir),
            "skills_dir": str(self.skills_dir),
            "log_level": self.log_level,
            "heartbeat_interval": self.heartbeat_interval,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "AegisConfig":
        """Create from dictionary."""
        model_config = ModelConfig.from_dict(data.get("model", {}))
        return cls(
            model=model_config,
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
