"""Central registry for Aegis tools.

Tools self-register here so the agent, Gateway, and future CLI can all inspect
the same tool surface. Core tools are functional; optional Hermes-grade tools
are exposed with guarded handlers so missing provider credentials do not crash
the agent.
"""

from __future__ import annotations

import asyncio
import json
import re
import shutil
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Awaitable, Callable

from aegis.terminal.backends import TerminalManager

ToolHandler = Callable[[dict[str, Any]], Awaitable[dict[str, Any]] | dict[str, Any]]


@dataclass
class ToolEntry:
    name: str
    toolset: str
    schema: dict[str, Any]
    handler: ToolHandler
    check_fn: Callable[[], bool] | None = None
    requires_env: list[str] = field(default_factory=list)
    is_async: bool = True
    risk_level: str = "green"
    backend: str = "local"
    max_result_size: int = 12000
    description: str = ""


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, ToolEntry] = {}

    def register(
        self,
        name: str,
        toolset: str,
        schema: dict[str, Any],
        handler: ToolHandler,
        check_fn: Callable[[], bool] | None = None,
        requires_env: list[str] | None = None,
        is_async: bool = True,
        risk_level: str = "green",
        backend: str = "local",
        max_result_size: int = 12000,
        description: str = "",
    ) -> None:
        self._tools[name] = ToolEntry(
            name=name,
            toolset=toolset,
            schema={**schema, "name": name},
            handler=handler,
            check_fn=check_fn,
            requires_env=requires_env or [],
            is_async=is_async,
            risk_level=risk_level,
            backend=backend,
            max_result_size=max_result_size,
            description=description or schema.get("description", ""),
        )

    def get_all_tool_names(self) -> list[str]:
        return sorted(self._tools)

    def get_toolsets(self) -> dict[str, dict[str, Any]]:
        toolsets: dict[str, dict[str, Any]] = {}
        for entry in self._tools.values():
            item = toolsets.setdefault(
                entry.toolset,
                {"id": entry.toolset, "tools": [], "available": True, "requirements": []},
            )
            item["tools"].append(entry.name)
            for env in entry.requires_env:
                if env not in item["requirements"]:
                    item["requirements"].append(env)
        for item in toolsets.values():
            item["tools"].sort()
        return dict(sorted(toolsets.items()))

    def get_definitions(self, tool_names: list[str] | set[str] | None = None) -> list[dict[str, Any]]:
        names = set(tool_names or self.get_all_tool_names())
        definitions = []
        core_order = ["terminal", "read_file", "write_file", "patch", "search_files"]
        ordered_names = [name for name in core_order if name in names]
        ordered_names.extend(sorted(names - set(ordered_names)))
        for name in ordered_names:
            entry = self._tools.get(name)
            if not entry:
                continue
            if entry.check_fn and not entry.check_fn():
                continue
            definitions.append({"type": "function", "function": entry.schema})
        return definitions

    def get_openai_tools(self) -> list[dict[str, Any]]:
        return self.get_definitions()

    def risk_level(self, name: str) -> str:
        entry = self._tools.get(name)
        return entry.risk_level if entry else "red"

    def coerce_args(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        entry = self._tools.get(name)
        if not entry:
            return args
        properties = (entry.schema.get("parameters") or {}).get("properties") or {}
        coerced = dict(args or {})
        for key, value in list(coerced.items()):
            if not isinstance(value, str):
                continue
            expected = (properties.get(key) or {}).get("type")
            if expected == "integer":
                try:
                    coerced[key] = int(value)
                except ValueError:
                    pass
            elif expected == "number":
                try:
                    coerced[key] = float(value)
                except ValueError:
                    pass
            elif expected == "boolean":
                if value.lower() == "true":
                    coerced[key] = True
                elif value.lower() == "false":
                    coerced[key] = False
        return coerced

    async def dispatch(self, name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
        entry = self._tools.get(name)
        if not entry:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        args = self.coerce_args(name, args or {})
        try:
            result = entry.handler(args)
            if asyncio.iscoroutine(result):
                result = await result
            if isinstance(result, dict):
                return self._truncate_result(entry, result)
            return self._truncate_result(entry, {"ok": True, "result": result})
        except Exception as exc:
            return {"ok": False, "error": f"{name} failed: {type(exc).__name__}: {exc}"}

    def _truncate_result(self, entry: ToolEntry, result: dict[str, Any]) -> dict[str, Any]:
        serialized = json.dumps(result, ensure_ascii=False)
        if len(serialized) <= entry.max_result_size:
            return result
        truncated = serialized[: entry.max_result_size]
        return {
            "ok": result.get("ok", True),
            "truncated": True,
            "tool": entry.name,
            "result": truncated,
            "original_size": len(serialized),
        }


registry = ToolRegistry()


def _schema(description: str, properties: dict[str, Any] | None = None, required: list[str] | None = None) -> dict[str, Any]:
    return {
        "description": description,
        "parameters": {
            "type": "object",
            "properties": properties or {},
            "required": required or [],
        },
    }


async def _terminal(args: dict[str, Any]) -> dict[str, Any]:
    manager = TerminalManager()
    return await manager.run(
        args.get("backend") or "local",
        args["command"],
        workdir=args.get("workdir"),
        timeout=float(args.get("timeout") or 300),
    )


async def _read_file(args: dict[str, Any]) -> dict[str, Any]:
    path = Path(args["path"]).expanduser()
    offset = max(1, int(args.get("offset") or 1))
    limit = args.get("limit")
    if not path.exists():
        return {"ok": False, "error": f"File not found: {path}"}
    lines = path.read_text(errors="replace").splitlines()
    start = offset - 1
    end = len(lines) if limit is None else min(len(lines), start + int(limit))
    return {"ok": True, "path": str(path), "content": "\n".join(lines[start:end]), "line_count": len(lines)}


async def _write_file(args: dict[str, Any]) -> dict[str, Any]:
    path = Path(args["path"]).expanduser()
    path.parent.mkdir(parents=True, exist_ok=True)
    content = str(args.get("content", ""))
    path.write_text(content)
    return {"ok": True, "path": str(path), "bytes": len(content.encode())}


async def _patch(args: dict[str, Any]) -> dict[str, Any]:
    path = Path(args["path"]).expanduser()
    if not path.exists():
        return {"ok": False, "error": f"File not found: {path}"}
    content = path.read_text()
    old = args["old_string"]
    if old not in content:
        return {"ok": False, "error": "old_string not found", "path": str(path)}
    content = content.replace(old, args["new_string"], 1)
    path.write_text(content)
    return {"ok": True, "path": str(path)}


async def _search_files(args: dict[str, Any]) -> dict[str, Any]:
    pattern = re.compile(args["pattern"])
    root = Path(args.get("path") or ".").expanduser()
    matches: list[dict[str, Any]] = []
    for path in root.rglob("*"):
        if len(matches) >= int(args.get("limit") or 200):
            break
        if not path.is_file() or any(part in {".git", "node_modules", "__pycache__"} for part in path.parts):
            continue
        try:
            for lineno, line in enumerate(path.read_text(errors="ignore").splitlines(), 1):
                if pattern.search(line):
                    matches.append({"path": str(path), "line": lineno, "text": line})
                    if len(matches) >= int(args.get("limit") or 200):
                        break
        except Exception:
            continue
    return {"ok": True, "matches": matches}


async def _process_list(args: dict[str, Any]) -> dict[str, Any]:
    manager = TerminalManager()
    command = "ps -axo pid,ppid,stat,comm,args | head -n 200"
    return await manager.run("local", command, workdir=args.get("workdir"), timeout=10)


async def _process_start(args: dict[str, Any]) -> dict[str, Any]:
    command = args["command"]
    manager = TerminalManager()
    shell_command = f"nohup {command} >/tmp/aegis-process-{uuid.uuid4().hex[:8]}.log 2>&1 & echo $!"
    result = await manager.run("local", shell_command, workdir=args.get("workdir"), timeout=10)
    if result.get("ok"):
        result["pid"] = result.get("stdout", "").strip()
    return result


async def _process_stop(args: dict[str, Any]) -> dict[str, Any]:
    pid = str(args["pid"]).strip()
    manager = TerminalManager()
    return await manager.run("local", f"kill {pid}", timeout=10)


async def _terminal_backend_list(args: dict[str, Any]) -> dict[str, Any]:
    manager = TerminalManager()
    return {"ok": True, "backends": manager.list_backends(), "default_workdir": str(manager.default_cwd)}


async def _git_status(args: dict[str, Any]) -> dict[str, Any]:
    manager = TerminalManager()
    return await manager.run("local", "git status --short", workdir=args.get("workdir") or ".", timeout=20)


async def _git_diff(args: dict[str, Any]) -> dict[str, Any]:
    manager = TerminalManager()
    command = "git diff --stat && git diff --"
    return await manager.run("local", command, workdir=args.get("workdir") or ".", timeout=20)


async def _test_run(args: dict[str, Any]) -> dict[str, Any]:
    manager = TerminalManager()
    return await manager.run("local", args.get("command") or "pytest -q", workdir=args.get("workdir") or ".", timeout=float(args.get("timeout") or 300))


async def _format_check(args: dict[str, Any]) -> dict[str, Any]:
    manager = TerminalManager()
    command = args.get("command") or "python -m compileall ."
    return await manager.run("local", command, workdir=args.get("workdir") or ".", timeout=float(args.get("timeout") or 120))


async def _dependency_audit(args: dict[str, Any]) -> dict[str, Any]:
    root = Path(args.get("workdir") or ".").expanduser()
    manifests = []
    for name in ("pyproject.toml", "requirements.txt", "package.json", "uv.lock", "package-lock.json"):
        path = root / name
        if path.exists():
            manifests.append(str(path))
    return {
        "ok": True,
        "manifests": manifests,
        "available_scanners": {
            "npm": shutil.which("npm") is not None,
            "pip-audit": shutil.which("pip-audit") is not None,
            "uv": shutil.which("uv") is not None,
        },
    }


async def _todo_file_read(args: dict[str, Any]) -> dict[str, Any]:
    path = Path(args.get("path") or "~/.aegis/todos.json").expanduser()
    if not path.exists():
        return {"ok": True, "todos": [], "path": str(path)}
    try:
        data = json.loads(path.read_text())
    except json.JSONDecodeError:
        return {"ok": False, "error": f"Invalid todo JSON: {path}", "path": str(path)}
    return {"ok": True, "todos": data if isinstance(data, list) else [], "path": str(path)}


async def _todo_file_write(args: dict[str, Any]) -> dict[str, Any]:
    path = Path(args.get("path") or "~/.aegis/todos.json").expanduser()
    path.parent.mkdir(parents=True, exist_ok=True)
    todos = args.get("todos")
    if todos is None and "input" in args:
        todos = [{"id": uuid.uuid4().hex[:8], "content": str(args["input"]), "done": False}]
    if not isinstance(todos, list):
        return {"ok": False, "error": "todos must be a list"}
    path.write_text(json.dumps(todos, ensure_ascii=False, indent=2))
    return {"ok": True, "path": str(path), "count": len(todos)}


async def _web_fetch(args: dict[str, Any]) -> dict[str, Any]:
    import aiohttp

    url = args.get("url") or args.get("input")
    if not url:
        return {"ok": False, "error": "Missing url"}
    timeout = aiohttp.ClientTimeout(total=float(args.get("timeout") or 20))
    async with aiohttp.ClientSession(timeout=timeout) as session:
        async with session.get(str(url)) as response:
            text = await response.text(errors="replace")
            return {
                "ok": 200 <= response.status < 400,
                "status": response.status,
                "url": str(response.url),
                "content_type": response.headers.get("content-type", ""),
                "text": text[: int(args.get("max_chars") or 12000)],
            }


async def _stub(args: dict[str, Any]) -> dict[str, Any]:
    return {"ok": False, "status": "not_configured", "message": "Tool surface is registered; provider/backend configuration is required."}


def _register(name: str, toolset: str, description: str, properties: dict[str, Any] | None, required: list[str] | None, handler, risk_level: str = "green") -> None:
    registry.register(name, toolset, _schema(description, properties, required), handler, risk_level=risk_level)


def _register_core_tools() -> None:
    registry.register(
        "terminal",
        "terminal",
        _schema(
            "Execute a command through a terminal backend.",
            {
                "command": {"type": "string"},
                "workdir": {"type": "string"},
                "backend": {"type": "string", "enum": ["local", "docker", "ssh", "modal", "daytona"]},
                "timeout": {"type": "number"},
            },
            ["command"],
        ),
        _terminal,
        risk_level="yellow",
    )
    registry.register("read_file", "file", _schema("Read a file.", {"path": {"type": "string"}, "offset": {"type": "integer"}, "limit": {"type": "integer"}}, ["path"]), _read_file)
    registry.register("write_file", "file", _schema("Write a file.", {"path": {"type": "string"}, "content": {"type": "string"}}, ["path", "content"]), _write_file, risk_level="yellow")
    registry.register("patch", "file", _schema("Patch a file by exact replacement.", {"path": {"type": "string"}, "old_string": {"type": "string"}, "new_string": {"type": "string"}}, ["path", "old_string", "new_string"]), _patch, risk_level="yellow")
    registry.register("search_files", "file", _schema("Search files with regex.", {"pattern": {"type": "string"}, "path": {"type": "string"}, "limit": {"type": "integer"}}, ["pattern"]), _search_files)

    functional_core = {
        "process_start": ("process", "Start a background process.", {"command": {"type": "string"}, "workdir": {"type": "string"}}, ["command"], _process_start, "yellow"),
        "process_list": ("process", "List background processes.", {"workdir": {"type": "string"}}, [], _process_list, "green"),
        "process_stop": ("process", "Stop a background process.", {"pid": {"type": "string"}}, ["pid"], _process_stop, "yellow"),
        "web_fetch": ("web", "Fetch a URL over HTTP.", {"url": {"type": "string"}, "timeout": {"type": "number"}, "max_chars": {"type": "integer"}}, ["url"], _web_fetch, "green"),
        "todo_read": ("todo", "Read local todo list.", {"path": {"type": "string"}}, [], _todo_file_read, "green"),
        "todo_write": ("todo", "Write local todo list.", {"todos": {"type": "array"}, "path": {"type": "string"}, "input": {"type": "string"}}, [], _todo_file_write, "yellow"),
        "terminal_backend_list": ("terminal", "List terminal backends.", {}, [], _terminal_backend_list, "green"),
        "git_status": ("dev", "Show git status.", {"workdir": {"type": "string"}}, [], _git_status, "green"),
        "git_diff": ("dev", "Show git diff.", {"workdir": {"type": "string"}}, [], _git_diff, "green"),
        "test_run": ("dev", "Run a test command.", {"command": {"type": "string"}, "workdir": {"type": "string"}, "timeout": {"type": "number"}}, [], _test_run, "yellow"),
        "format_check": ("dev", "Run a formatting or syntax check command.", {"command": {"type": "string"}, "workdir": {"type": "string"}, "timeout": {"type": "number"}}, [], _format_check, "yellow"),
        "dependency_audit": ("dev", "Inspect dependency manifests and available scanners.", {"workdir": {"type": "string"}}, [], _dependency_audit, "green"),
    }
    for name, (toolset, description, properties, required, handler, risk_level) in functional_core.items():
        _register(name, toolset, description, properties, required, handler, risk_level)

    core_names = {
        "browser_navigate": "Navigate browser.",
        "browser_snapshot": "Snapshot browser page.",
        "browser_click": "Click browser element.",
        "browser_type": "Type into browser element.",
        "browser_scroll": "Scroll browser page.",
        "browser_press": "Press a key.",
        "web_search": "Search the web.",
        "web_extract": "Extract a web page.",
        "memory_search": "Search memory.",
        "memory_save": "Save memory.",
        "session_search": "Search sessions.",
        "skills_list": "List skills.",
        "skill_view": "View skill content.",
        "delegate_task": "Delegate to a focused subagent.",
        "cronjob_create": "Create a scheduled agent job.",
        "cronjob_list": "List scheduled agent jobs.",
        "cronjob_run": "Run a scheduled agent job now.",
        "send_message": "Send message through a channel.",
        "vision_analyze": "Analyze an image.",
        "tts_speak": "Generate speech.",
        "mcp_list_tools": "List MCP tools.",
        "mcp_call_tool": "Call MCP tool.",
        "execute_code": "Execute sandboxed code.",
        "image_generate": "Generate an image.",
    }
    for name, description in core_names.items():
        if name in registry.get_all_tool_names():
            continue
        registry.register(name, name.split("_", 1)[0], _schema(description, {"input": {"type": "string"}}), _stub)

    registry.register(
        "skill_manage",
        "skills",
        _schema(
            "Create, patch, or delete database-backed skills.",
            {
                "action": {"type": "string", "enum": ["create", "patch", "delete"]},
                "skill_id": {"type": "string"},
                "name": {"type": "string"},
                "description": {"type": "string"},
                "content": {"type": "string"},
                "triggers": {"type": "array", "items": {"type": "string"}},
            },
        ),
        _stub,
        risk_level="yellow",
    )

    optional_toolsets = {
        "browser": [
            "browser_back", "browser_console", "browser_get_images", "browser_vision", "browser_wait",
            "browser_eval", "browser_screenshot", "browser_download", "browser_upload", "browser_select",
        ],
        "web": ["web_summarize", "web_rss", "web_archive", "web_crawl"],
        "memory": ["memory_read", "memory_delete", "memory_list", "memory_profile", "memory_refine"],
        "skills": ["skills_search", "skills_install", "skills_update", "skills_check_updates", "skills_disable", "skills_enable"],
        "mcp": ["mcp_servers", "mcp_connect", "mcp_disconnect", "mcp_reload", "mcp_oauth_start", "mcp_oauth_finish"],
        "media": ["transcribe_audio", "voice_list", "voice_clone", "image_edit", "image_describe", "video_analyze"],
        "automation": ["cronjob_pause", "cronjob_resume", "cronjob_delete", "reminder_create", "heartbeat_create"],
        "terminal": ["terminal_process_status", "terminal_process_output", "terminal_kill"],
        "dev": ["git_commit", "lint_run"],
        "channels": ["channels_list", "channel_update", "channel_test", "pairing_create", "pairing_approve"],
    }
    for toolset, names in optional_toolsets.items():
        for name in names:
            registry.register(name, toolset, _schema(f"{name.replace('_', ' ').title()}."), _stub)


_register_core_tools()
