"""
Static channel/platform registry for Aegis.

This borrows Hermes Agent's shape: a platform has a stable id, display name,
token env var, home-channel env var, supported policies, and pairing support.
Real platform adapters can hang their setup and health checks on this registry.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ChannelInfo:
    id: str
    name: str
    token_env: str
    home_env: str
    supports_pairing: bool = True
    supports_directory: bool = True
    adapter: str = "planned"
    policies: tuple[str, ...] = ("disabled", "allowlist", "pairing", "open")

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "token_env": self.token_env,
            "home_env": self.home_env,
            "supports_pairing": self.supports_pairing,
            "supports_directory": self.supports_directory,
            "adapter": self.adapter,
            "policies": list(self.policies),
        }


CHANNELS: dict[str, ChannelInfo] = {
    "web": ChannelInfo(
        id="web",
        name="Web",
        token_env="",
        home_env="",
        supports_pairing=False,
        adapter="builtin",
        policies=("open", "disabled"),
    ),
    "telegram": ChannelInfo(
        id="telegram",
        name="Telegram",
        token_env="TELEGRAM_BOT_TOKEN",
        home_env="TELEGRAM_HOME_CHANNEL",
    ),
    "discord": ChannelInfo(
        id="discord",
        name="Discord",
        token_env="DISCORD_BOT_TOKEN",
        home_env="DISCORD_HOME_CHANNEL",
    ),
    "slack": ChannelInfo(
        id="slack",
        name="Slack",
        token_env="SLACK_BOT_TOKEN",
        home_env="SLACK_HOME_CHANNEL",
    ),
    "feishu": ChannelInfo(
        id="feishu",
        name="Feishu",
        token_env="FEISHU_APP_SECRET",
        home_env="FEISHU_HOME_CHANNEL",
    ),
    "wecom": ChannelInfo(
        id="wecom",
        name="WeCom",
        token_env="WECOM_SECRET",
        home_env="WECOM_HOME_CHANNEL",
    ),
    "weixin": ChannelInfo(
        id="weixin",
        name="Weixin",
        token_env="WEIXIN_APP_SECRET",
        home_env="WEIXIN_HOME_CHANNEL",
    ),
    "api": ChannelInfo(
        id="api",
        name="API",
        token_env="AEGIS_API_TOKEN",
        home_env="",
        supports_pairing=False,
        adapter="builtin",
        policies=("open", "disabled"),
    ),
}


def channel_defaults(channel_id: str) -> ChannelInfo:
    return CHANNELS.get(
        channel_id,
        ChannelInfo(
            id=channel_id,
            name=channel_id.title(),
            token_env=f"{channel_id.upper()}_TOKEN",
            home_env=f"{channel_id.upper()}_HOME_CHANNEL",
        ),
    )


def channel_registry_dict() -> dict[str, dict[str, Any]]:
    return {channel_id: channel.to_dict() for channel_id, channel in CHANNELS.items()}
