"""Slash command registry shared by daemon, gateway, web, and future CLI."""

from .registry import CommandSpec, ParsedCommand, command_registry

__all__ = ["CommandSpec", "ParsedCommand", "command_registry"]
