"""Provider/model runtime resolution for Aegis.

This module borrows Hermes' separation between persisted config and effective
runtime settings, while keeping Aegis' smaller YAML-backed configuration model.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from aegis.config import AegisConfig, ModelConfig
from aegis.model_registry import model_aliases as registry_model_aliases
from aegis.model_registry import provider_defaults


@dataclass(frozen=True)
class RuntimeModelConfig:
    provider: str
    model: str
    base_url: str
    api_key_env: str
    api_key: str
    api_mode: str
    max_tokens: int
    temperature: float
    timeout: float
    context_length: int
    reasoning: str
    fallback_chain: list["RuntimeModelConfig"] = field(default_factory=list)

    def to_public_dict(self) -> dict[str, Any]:
        return {
            "provider": self.provider,
            "model": self.model,
            "base_url": self.base_url,
            "api_key_env": self.api_key_env,
            "api_key_set": bool(self.api_key),
            "api_mode": self.api_mode,
            "max_tokens": self.max_tokens,
            "temperature": self.temperature,
            "timeout": self.timeout,
            "context_length": self.context_length,
            "reasoning": self.reasoning,
            "fallback_chain": [
                {
                    "provider": item.provider,
                    "model": item.model,
                    "base_url": item.base_url,
                    "api_mode": item.api_mode,
                }
                for item in self.fallback_chain
            ],
        }


def model_aliases() -> dict[str, dict[str, str]]:
    """Return configured built-in model aliases."""
    return registry_model_aliases()


def _resolve_alias(model: str, provider: str | None = None) -> tuple[str, str | None]:
    alias = model_aliases().get((model or "").strip().lower())
    if not alias:
        return model, provider
    return alias["model"], provider or alias.get("provider")


def _runtime_from_model_config(model_config: ModelConfig, model_override: str | None = None) -> RuntimeModelConfig:
    model_name = model_override or model_config.default or model_config.model
    provider = model_config.provider
    original_provider = provider
    model_name, alias_provider = _resolve_alias(model_name, None)
    provider = alias_provider or provider
    defaults = provider_defaults(provider)
    provider_changed_by_alias = bool(alias_provider and alias_provider != original_provider)

    base_url = defaults.base_url if provider_changed_by_alias else (model_config.base_url or defaults.base_url)
    api_key_env = defaults.api_key_env if provider_changed_by_alias else (model_config.api_key_env or defaults.api_key_env)
    api_mode = defaults.api_mode if provider_changed_by_alias else (model_config.api_mode or defaults.api_mode)

    fallback_chain: list[RuntimeModelConfig] = []
    for raw in model_config.fallback_chain:
        if not isinstance(raw, dict):
            continue
        fallback_model = raw.get("model") or raw.get("default")
        if not fallback_model:
            continue
        fallback_provider = raw.get("provider")
        resolved_model, alias_fallback_provider = _resolve_alias(str(fallback_model), fallback_provider)
        fallback_provider = alias_fallback_provider or fallback_provider or provider
        fallback_defaults = provider_defaults(fallback_provider)
        fallback_chain.append(
            RuntimeModelConfig(
                provider=fallback_provider,
                model=resolved_model,
                base_url=str(raw.get("base_url") or fallback_defaults.base_url).rstrip("/"),
                api_key_env=str(raw.get("api_key_env") or fallback_defaults.api_key_env),
                api_key="",
                api_mode=str(raw.get("api_mode") or fallback_defaults.api_mode),
                max_tokens=int(raw.get("max_tokens") or model_config.max_tokens),
                temperature=float(raw.get("temperature") or model_config.temperature),
                timeout=float(raw.get("timeout") or model_config.timeout),
                context_length=int(raw.get("context_length") or fallback_defaults.context_length),
                reasoning=str(raw.get("reasoning") or model_config.reasoning),
            )
        )

    return RuntimeModelConfig(
        provider=provider,
        model=model_name,
        base_url=base_url.rstrip("/"),
        api_key_env=api_key_env,
        api_key=model_config.resolved_api_key(),
        api_mode=api_mode,
        max_tokens=int(model_config.max_tokens),
        temperature=float(model_config.temperature),
        timeout=float(model_config.timeout),
        context_length=int(model_config.context_length or defaults.context_length),
        reasoning=model_config.reasoning,
        fallback_chain=fallback_chain,
    )


def resolve_model_config(config: AegisConfig, model_override: str | None = None) -> RuntimeModelConfig:
    """Resolve a persisted Aegis config and optional model override to runtime settings."""
    return _runtime_from_model_config(config.model, model_override)
