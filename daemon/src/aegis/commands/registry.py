"""Unified slash command registry.

The registry is intentionally side-effect free: it parses and describes
commands, while API routes and clients decide how to execute the parsed intent.
"""

from __future__ import annotations

import shlex
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class CommandSpec:
    name: str
    summary: str
    usage: str
    target: str
    aliases: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "summary": self.summary,
            "usage": self.usage,
            "target": self.target,
            "aliases": list(self.aliases),
        }


@dataclass(frozen=True)
class ParsedCommand:
    is_command: bool
    command: str | None = None
    target: str | None = None
    args: dict[str, Any] = field(default_factory=dict)
    raw: str = ""
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "is_command": self.is_command,
            "command": self.command,
            "target": self.target,
            "args": self.args,
            "raw": self.raw,
            "error": self.error,
        }


class CommandRegistry:
    def __init__(self) -> None:
        self._commands: dict[str, CommandSpec] = {}
        self._aliases: dict[str, str] = {}
        self._register_defaults()

    def register(self, spec: CommandSpec) -> None:
        self._commands[spec.name] = spec
        for alias in spec.aliases:
            self._aliases[alias] = spec.name

    def list_commands(self) -> list[dict[str, Any]]:
        return [self._commands[name].to_dict() for name in sorted(self._commands)]

    def parse(self, text: str) -> dict[str, Any]:
        raw = text or ""
        stripped = raw.strip()
        if not stripped.startswith("/"):
            return ParsedCommand(False, raw=raw).to_dict()

        try:
            parts = shlex.split(stripped)
        except ValueError as exc:
            return ParsedCommand(True, raw=raw, error=str(exc)).to_dict()

        if not parts:
            return ParsedCommand(False, raw=raw).to_dict()

        command = parts[0][1:].lower()
        rest = parts[1:]
        if command == "goal" and rest and rest[0].lower() == "agent":
            spec_name = "goal agent"
            args_text = stripped.split("agent", 1)[1].strip()
            return self._parsed(spec_name, raw, {"goal_text": args_text})

        spec_name = self._aliases.get(command, command)
        if spec_name not in self._commands:
            return ParsedCommand(True, command=command, raw=raw, error=f"Unknown command: /{command}").to_dict()

        args = self._parse_args(spec_name, rest, stripped)
        return self._parsed(spec_name, raw, args)

    def _parsed(self, spec_name: str, raw: str, args: dict[str, Any]) -> dict[str, Any]:
        spec = self._commands[spec_name]
        return ParsedCommand(
            True,
            command=spec.name,
            target=spec.target,
            args=args,
            raw=raw,
        ).to_dict()

    def _parse_args(self, spec_name: str, rest: list[str], stripped: str) -> dict[str, Any]:
        if spec_name == "model":
            return {"model": rest[0] if rest else "", "provider": rest[1] if len(rest) > 1 else ""}
        if spec_name == "skills":
            return {"query": " ".join(rest)}
        if spec_name == "terminal":
            return {"command": stripped.split(" ", 1)[1] if " " in stripped else ""}
        if spec_name == "tools":
            return {"query": " ".join(rest)}
        if spec_name in {"new", "stop", "compress", "usage", "insights"}:
            return {"text": " ".join(rest)}
        return {"text": " ".join(rest)}

    def _register_defaults(self) -> None:
        specs = [
            CommandSpec("new", "创建一个新会话。", "/new [标题]", "session", aliases=["n"]),
            CommandSpec("model", "切换当前会话或全局模型。", "/model <alias-or-model> [provider]", "model"),
            CommandSpec("skills", "浏览或搜索技能。", "/skills [query]", "skills"),
            CommandSpec("goal agent", "启动自主目标 Agent。", "/goal agent <目标>", "goal"),
            CommandSpec("stop", "停止当前生成或目标。", "/stop", "runtime"),
            CommandSpec("compress", "压缩当前会话上下文。", "/compress", "memory"),
            CommandSpec("usage", "查看模型和工具使用概览。", "/usage", "runtime"),
            CommandSpec("insights", "查看记忆和任务洞察。", "/insights", "memory"),
            CommandSpec("tools", "打开工具中心或搜索工具。", "/tools [query]", "tools"),
            CommandSpec("terminal", "通过终端 backend 运行命令。", "/terminal <command>", "terminal"),
        ]
        for spec in specs:
            self.register(spec)


command_registry = CommandRegistry()
