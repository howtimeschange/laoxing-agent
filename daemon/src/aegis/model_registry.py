"""
Curated model/provider registry for the Aegis model configuration center.

This is intentionally small and static for now. It borrows Hermes Agent's
provider-shape ideas: provider id, transport/api mode, base URL, env var, and
curated model ids. Aegis can later replace this with a remote catalog/cache.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ProviderInfo:
    id: str
    name: str
    base_url: str
    api_key_env: str
    api_mode: str = "chat_completions"
    auth_type: str = "api_key"
    context_length: int = 128000

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "base_url": self.base_url,
            "api_key_env": self.api_key_env,
            "api_mode": self.api_mode,
            "auth_type": self.auth_type,
            "context_length": self.context_length,
        }


PROVIDERS: dict[str, ProviderInfo] = {
    "minimax-cn": ProviderInfo(
        id="minimax-cn",
        name="MiniMax China",
        base_url="https://api.minimaxi.com/v1",
        api_key_env="MINIMAX_API_KEY",
    ),
    "minimax": ProviderInfo(
        id="minimax",
        name="MiniMax Global",
        base_url="https://api.minimax.chat/v1",
        api_key_env="MINIMAX_API_KEY",
    ),
    "openrouter": ProviderInfo(
        id="openrouter",
        name="OpenRouter",
        base_url="https://openrouter.ai/api/v1",
        api_key_env="OPENROUTER_API_KEY",
    ),
    "openai": ProviderInfo(
        id="openai",
        name="OpenAI",
        base_url="https://api.openai.com/v1",
        api_key_env="OPENAI_API_KEY",
        api_mode="codex_responses",
        context_length=400000,
    ),
    "anthropic": ProviderInfo(
        id="anthropic",
        name="Anthropic",
        base_url="https://api.anthropic.com",
        api_key_env="ANTHROPIC_API_KEY",
        api_mode="anthropic_messages",
        context_length=200000,
    ),
    "ollama": ProviderInfo(
        id="ollama",
        name="Ollama / Local OpenAI-Compatible",
        base_url="http://127.0.0.1:11434/v1",
        api_key_env="OLLAMA_API_KEY",
        auth_type="optional",
    ),
    "custom": ProviderInfo(
        id="custom",
        name="Custom OpenAI-Compatible",
        base_url="http://127.0.0.1:1234/v1",
        api_key_env="CUSTOM_API_KEY",
    ),
}


MODEL_ALIASES: dict[str, dict[str, str]] = {
    "minimax": {"provider": "minimax-cn", "model": "MiniMax-M2.7-highspeed"},
    "gpt": {"provider": "openai", "model": "gpt-5.4-mini"},
    "codex": {"provider": "openai", "model": "codex-mini-latest"},
    "claude": {"provider": "anthropic", "model": "claude-sonnet-4-6"},
    "gemini": {"provider": "openrouter", "model": "google/gemini-2.5-pro"},
    "kimi": {"provider": "openrouter", "model": "moonshotai/kimi-k2.6"},
    "glm": {"provider": "openrouter", "model": "z-ai/glm-4.6"},
    "qwen": {"provider": "openrouter", "model": "qwen/qwen3-max"},
}


CURATED_MODELS: list[dict[str, str]] = [
    {"id": "MiniMax-M2.7-highspeed", "name": "MiniMax M2.7 Highspeed", "provider": "minimax-cn"},
    {"id": "MiniMax-M2.5", "name": "MiniMax M2.5", "provider": "minimax-cn"},
    {"id": "minimax/minimax-m2.7", "name": "MiniMax M2.7", "provider": "openrouter"},
    {"id": "moonshotai/kimi-k2.6", "name": "Kimi K2.6", "provider": "openrouter"},
    {"id": "anthropic/claude-sonnet-4.6", "name": "Claude Sonnet 4.6", "provider": "openrouter"},
    {"id": "openai/gpt-5.4-mini", "name": "GPT 5.4 Mini", "provider": "openrouter"},
    {"id": "gpt-5.4-mini", "name": "GPT 5.4 Mini", "provider": "openai"},
    {"id": "codex-mini-latest", "name": "Codex Mini Latest", "provider": "openai"},
    {"id": "claude-sonnet-4-6", "name": "Claude Sonnet 4.6", "provider": "anthropic"},
    {"id": "google/gemini-2.5-pro", "name": "Gemini 2.5 Pro", "provider": "openrouter"},
    {"id": "z-ai/glm-4.6", "name": "GLM 4.6", "provider": "openrouter"},
    {"id": "qwen/qwen3-max", "name": "Qwen3 Max", "provider": "openrouter"},
]


def provider_defaults(provider_id: str) -> ProviderInfo:
    return PROVIDERS.get(provider_id, PROVIDERS["custom"])


def provider_dict() -> dict[str, dict[str, Any]]:
    return {provider_id: provider.to_dict() for provider_id, provider in PROVIDERS.items()}


def curated_models() -> list[dict[str, str]]:
    return list(CURATED_MODELS)


def model_aliases() -> dict[str, dict[str, str]]:
    return {name: dict(value) for name, value in MODEL_ALIASES.items()}
