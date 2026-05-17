"""
JSON-RPC 2.0 Server over Unix Domain Socket.

The daemon exposes a JSON-RPC interface via a Unix domain socket.
Clients (gateway) connect via this socket to send requests and receive responses.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
import uuid
from pathlib import Path
from typing import Any, Callable, Coroutine

import aiohttp
import structlog

from aegis.channel_directory import ChannelDirectory
from aegis.channel_registry import channel_defaults, channel_registry_dict
from aegis.config import AegisConfig
from aegis.pairing import PairingStore
from aegis.memory.db import Database
from aegis.runtime.agent import AegisAgent
from aegis.safety.policy import SafetyPolicy, SafetyLevel
from aegis.goal_mode.master import GoalMaster
from aegis.model_registry import curated_models, model_aliases, provider_defaults, provider_dict
from aegis.terminal.backends import TerminalManager
from aegis.tools.registry import registry as tool_registry

log = structlog.get_logger()


def _session_to_dict(session) -> dict:
    return {
        "id": session.id,
        "session_id": session.id,
        "title": getattr(session, "title", None),
        "channel": session.channel,
        "user_id": session.user_id,
        "created_at": session.created_at,
        "updated_at": session.updated_at,
        "model": session.model,
    }


class JSONRPCError(Exception):
    def __init__(self, code: int, message: str, data: Any = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.data = data

    def to_dict(self) -> dict:
        return {"code": self.code, "message": self.message, "data": self.data}

# JSON-RPC error codes
PARSE_ERROR = -32700
INVALID_REQUEST = -32600
METHOD_NOT_FOUND = -32601
INVALID_PARAMS = -32602
INTERNAL_ERROR = -32603

class AegisRPCServer:
    """
    JSON-RPC 2.0 server using Unix Domain Sockets.
    Handles agent requests from the gateway.
    """

    def __init__(self, db: Database, socket_path: Path, config: AegisConfig | None = None, agent: AegisAgent | None = None):
        self.db = db
        self.socket_path = socket_path
        self.config = config or AegisConfig()
        self.config_path = Path.home() / ".aegis" / "config.yaml"
        self.aegis_home = self.config_path.parent
        self.channel_directory = ChannelDirectory(self.aegis_home / "channel_directory.json")
        self.pairing_store = PairingStore(self.aegis_home / "pairing")
        self.agent = agent or AegisAgent(db, config=self._agent_config_from_aegis_config(self.config))
        self.safety = SafetyPolicy(workspace_path=self.config.workspace_dir)
        self.goal_master = GoalMaster(db, self.config, self.agent)
        self.model_tester = self._test_model_config
        self._running = False
        self._reader: asyncio.StreamReader | None = None
        self._writer: asyncio.StreamWriter | None = None

    @staticmethod
    def _agent_config_from_aegis_config(config: AegisConfig):
        """Convert AegisConfig to AegisAgent config format."""
        from aegis.runtime.agent import AegisConfig as AgentConfig, LLMConfig
        return AgentConfig(
            workspace_path=config.workspace_dir,
            skills_path=config.skills_dir,
            llm=LLMConfig(
                api_base=config.model.base_url,
                api_key=config.model.resolved_api_key(),
                default_model=config.model.default,
                max_tokens=config.model.max_tokens,
                temperature=config.model.temperature,
                timeout=config.model.timeout,
            ),
        )

    def _refresh_agent_config(self) -> None:
        if hasattr(self.agent, "config"):
            self.agent.config = self._agent_config_from_aegis_config(self.config)

    def _persist_config(self) -> None:
        self.config.save_to_file(self.config_path)

    async def serve(self) -> None:
        # Remove existing socket file
        if self.socket_path.exists():
            self.socket_path.unlink()

        server = await asyncio.start_unix_server(
            self._handle_client,
            str(self.socket_path),
        )
        self._running = True
        log.info("rpc_server_started", socket=str(self.socket_path))

        async with server:
            await server.serve_forever()

    async def _handle_client(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        self._reader = reader
        self._writer = writer
        peer = writer.get_extra_info("peername")

        try:
            while self._running:
                line = await reader.readline()
                if not line:
                    break

                try:
                    request = json.loads(line.decode())
                except json.JSONDecodeError:
                    await self._send_error(PARSE_ERROR, "Invalid JSON", None)
                    continue

                response = await self._dispatch(request)
                if response is not None:
                    await self._send_response(response)

        except asyncio.CancelledError:
            pass
        except Exception as e:
            log.error("client_error", peer=peer, error=str(e))
        finally:
            writer.close()
            await writer.wait_closed()

    async def _dispatch(self, request: dict) -> dict | None:
        """Dispatch a JSON-RPC request."""
        request_id = request.get("id")
        method: str = request.get("method", "")
        params: dict = request.get("params", {})

        # Resolve handler
        handler = getattr(self, f"_rpc_{method}", None)
        if not handler:
            return self._error_response(
                request_id, METHOD_NOT_FOUND, f"Method not found: {method}"
            )

        # Execute with error handling
        try:
            result = await handler(params)
            if result is None:
                return None
            return {
                "jsonrpc": "2.0",
                "id": request_id,
                "result": result,
            }
        except JSONRPCError as e:
            return self._error_response(request_id, e.code, e.message, e.data)
        except Exception as e:
            log.error("rpc_method_error", method=method, error=str(e))
            return self._error_response(
                request_id, INTERNAL_ERROR, f"Internal error: {e}"
            )

    async def _send_response(self, response: dict) -> None:
        if self._writer:
            self._writer.write((json.dumps(response) + "\n").encode())
            await self._writer.drain()

    async def _send_error(
        self, code: int, message: str, request_id: Any
    ) -> None:
        await self._send_response(
            {"jsonrpc": "2.0", "id": request_id, "error": {"code": code, "message": message}}
        )

    async def _send_notification(self, method: str, params: dict) -> None:
        await self._send_response(
            {"jsonrpc": "2.0", "method": method, "params": params}
        )

    @staticmethod
    def _error_response(
        request_id: Any, code: int, message: str, data: Any = None
    ) -> dict:
        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "error": {"code": code, "message": message, "data": data},
        }

    # ─── RPC Methods ─────────────────────────────────────────────────────────

    async def _rpc_ping(self, params: dict) -> dict:
        return {"status": "ok", "version": "0.1.0"}

    async def _rpc_get_state(self, params: dict) -> dict:
        return {
            "status": "running",
            "version": "0.1.0",
        }

    async def _rpc_config_get(self, params: dict) -> dict:
        return {
            "model": self.config.model.to_public_dict(),
            "providers": provider_dict(),
            "channels": {
                channel_id: channel.to_public_dict()
                for channel_id, channel in self.config.channels.items()
            },
            "channel_registry": channel_registry_dict(),
        }

    async def _rpc_models_list(self, params: dict) -> dict:
        models = curated_models()
        current_id = self.config.model.default
        if current_id and not any(m["id"] == current_id for m in models):
            models.insert(
                0,
                {
                    "id": current_id,
                    "name": current_id,
                    "provider": self.config.model.provider,
                },
            )
        return {
            "current": self.config.model.to_public_dict(),
            "providers": provider_dict(),
            "models": models,
            "aliases": model_aliases(),
        }

    async def _rpc_model_aliases_list(self, params: dict) -> dict:
        return {"aliases": model_aliases()}

    async def _rpc_model_switch(self, params: dict) -> dict:
        model = params.get("model") or params.get("default")
        if not model:
            raise JSONRPCError(INVALID_PARAMS, "Missing model")
        payload = {"default": model}
        if params.get("provider"):
            payload["provider"] = params["provider"]
        return await self._rpc_model_update(payload)

    async def _rpc_provider_test(self, params: dict) -> dict:
        if "provider" not in params:
            raise JSONRPCError(INVALID_PARAMS, "Missing provider")
        return await self._rpc_model_test(params)

    async def _rpc_model_update(self, params: dict) -> dict:
        from aegis.config import ModelConfig

        provider_id = params.get("provider", self.config.model.provider)
        defaults = provider_defaults(provider_id)
        current = self.config.model.to_dict()
        provider_changed = provider_id != current.get("provider")
        merged = {
            **current,
            "provider": provider_id,
            "default": params.get("default") or params.get("model") or current.get("default"),
            "base_url": params.get("base_url") or (defaults.base_url if provider_changed else current.get("base_url")),
            "api_key_env": params.get("api_key_env") or (defaults.api_key_env if provider_changed else current.get("api_key_env")),
            "api_mode": params.get("api_mode") or (defaults.api_mode if provider_changed else current.get("api_mode")),
            "max_tokens": params.get("max_tokens", current.get("max_tokens", 8192)),
            "temperature": params.get("temperature", current.get("temperature", 0.7)),
            "timeout": params.get("timeout", current.get("timeout", 120.0)),
            "context_length": params.get("context_length", current.get("context_length", defaults.context_length)),
            "reasoning": params.get("reasoning", current.get("reasoning", "medium")),
            "fallback_chain": params.get("fallback_chain", current.get("fallback_chain", [])),
        }
        if "api_key" in params:
            merged["api_key"] = params.get("api_key") or ""

        self.config.model = ModelConfig.from_dict(merged)
        self._refresh_agent_config()
        self._persist_config()
        return {
            "ok": True,
            "model": self.config.model.to_public_dict(),
        }

    async def _rpc_tools_list(self, params: dict) -> dict:
        names = tool_registry.get_all_tool_names()
        definitions = tool_registry.get_definitions(names)
        by_name = {
            definition["function"]["name"]: definition["function"]
            for definition in definitions
            if definition.get("function")
        }
        return {
            "tools": [
                {
                    "name": name,
                    "description": by_name.get(name, {}).get("description", ""),
                    "parameters": by_name.get(name, {}).get("parameters", {}),
                    "risk_level": tool_registry.risk_level(name),
                }
                for name in names
            ],
            "toolsets": tool_registry.get_toolsets(),
        }

    async def _rpc_tool_call(self, params: dict) -> dict:
        name = params.get("name")
        if not name:
            raise JSONRPCError(INVALID_PARAMS, "Missing tool name")
        args = params.get("arguments") or params.get("args") or {}
        if not isinstance(args, dict):
            raise JSONRPCError(INVALID_PARAMS, "Tool arguments must be an object")
        return await tool_registry.dispatch(name, args)

    async def _rpc_terminal_backends(self, params: dict) -> dict:
        manager = TerminalManager(default_cwd=self.config.workspace_dir)
        return {"backends": manager.list_backends(), "default_workdir": str(manager.default_cwd)}

    async def _rpc_terminal_run(self, params: dict) -> dict:
        command = params.get("command")
        if not command:
            raise JSONRPCError(INVALID_PARAMS, "Missing command")
        manager = TerminalManager(default_cwd=self.config.workspace_dir)
        return await manager.run(
            params.get("backend") or "local",
            command,
            workdir=params.get("workdir"),
            timeout=float(params.get("timeout") or 300),
        )

    async def _rpc_commands_list(self, params: dict) -> dict:
        from aegis.commands.registry import command_registry

        return {"commands": command_registry.list_commands()}

    async def _rpc_command_parse(self, params: dict) -> dict:
        from aegis.commands.registry import command_registry

        return command_registry.parse(params.get("input") or params.get("text") or "")

    async def _rpc_model_test(self, params: dict) -> dict:
        from aegis.config import ModelConfig

        if params:
            merged = {**self.config.model.to_dict(), **params}
            model_config = ModelConfig.from_dict(merged)
        else:
            model_config = self.config.model
        return await self.model_tester(model_config)

    def _channel_config_for(self, channel_id: str):
        from aegis.config import ChannelConfig

        current = self.config.channels.get(channel_id)
        if current:
            return current
        defaults = channel_defaults(channel_id)
        return ChannelConfig(
            id=channel_id,
            token_env=defaults.token_env,
            policy="disabled" if not defaults.supports_pairing else "pairing",
            pairing_enabled=defaults.supports_pairing,
        )

    def _channel_response(self, channel_id: str) -> dict[str, Any]:
        defaults = channel_defaults(channel_id)
        config = self._channel_config_for(channel_id)
        return {
            **defaults.to_dict(),
            **config.to_public_dict(),
            "name": defaults.name,
            "home_env": defaults.home_env,
            "supports_pairing": defaults.supports_pairing,
            "supports_directory": defaults.supports_directory,
            "adapter": defaults.adapter,
            "policies": list(defaults.policies),
            "directory": self.channel_directory.entries(channel_id),
        }

    async def _rpc_channels_list(self, params: dict) -> dict:
        channel_ids = set(channel_registry_dict().keys()) | set(self.config.channels.keys())
        return {
            "channels": [
                self._channel_response(channel_id)
                for channel_id in sorted(channel_ids)
            ],
            "registry": channel_registry_dict(),
            "directory": self.channel_directory.load(),
            "pairing": {
                "pending": self.pairing_store.pending(),
                "approved": self.pairing_store.approved(),
            },
        }

    async def _rpc_channel_update(self, params: dict) -> dict:
        from aegis.config import ChannelConfig

        channel_id = params["id"]
        defaults = channel_defaults(channel_id)
        current = self._channel_config_for(channel_id).to_dict()
        settings = params.get("settings", current.get("settings", {}))
        merged = {
            **current,
            "id": channel_id,
            "enabled": params.get("enabled", current.get("enabled", False)),
            "token_env": params.get("token_env") or current.get("token_env") or defaults.token_env,
            "home_channel": params.get("home_channel", current.get("home_channel", "")),
            "pairing_enabled": params.get("pairing_enabled", current.get("pairing_enabled", defaults.supports_pairing)),
            "policy": params.get("policy", current.get("policy", "pairing" if defaults.supports_pairing else "disabled")),
            "settings": settings if isinstance(settings, dict) else {},
        }
        self.config.channels[channel_id] = ChannelConfig.from_dict(merged)
        if merged["home_channel"]:
            self.channel_directory.record(
                platform=channel_id,
                channel_id=merged["home_channel"],
                name=params.get("home_channel_name") or merged["home_channel"],
                channel_type=params.get("home_channel_type", "dm"),
            )
        self._persist_config()
        return {
            "ok": True,
            "channel": self._channel_response(channel_id),
        }

    async def _rpc_channel_test(self, params: dict) -> dict:
        channel_id = params["id"]
        config = self._channel_config_for(channel_id)
        defaults = channel_defaults(channel_id)
        if not config.resolved_token() and config.token_env:
            return {
                "ok": False,
                "status": "missing_token",
                "channel": channel_id,
                "token_env": config.token_env,
            }
        return {
            "ok": bool(config.enabled or defaults.adapter == "builtin"),
            "status": "configured" if (config.enabled or defaults.adapter == "builtin") else "disabled",
            "channel": channel_id,
            "adapter": defaults.adapter,
            "home_channel": config.home_channel,
        }

    async def _rpc_pairing_create(self, params: dict) -> dict:
        created = self.pairing_store.create_request(
            platform=params["platform"],
            user_id=params["user_id"],
            user_name=params.get("user_name", ""),
        )
        return created

    async def _rpc_pairing_approve(self, params: dict) -> dict:
        approved = self.pairing_store.approve(params["platform"], params["code"])
        if approved is None:
            raise JSONRPCError(INVALID_PARAMS, "Invalid or expired pairing code")
        return {"ok": True, "approved": approved}

    async def _rpc_pairing_list(self, params: dict) -> dict:
        platform = params.get("platform")
        return {
            "pending": self.pairing_store.pending(platform),
            "approved": self.pairing_store.approved(platform),
        }

    async def _test_model_config(self, model_config) -> dict:
        api_key = model_config.resolved_api_key()
        if not api_key:
            return {
                "ok": False,
                "status": "missing_api_key",
                "error": f"Missing API key. Set {model_config.api_key_env or 'api_key'}.",
                "model": model_config.default,
                "provider": model_config.provider,
                "base_url": model_config.base_url,
            }

        started = time.perf_counter()
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": model_config.default,
            "messages": [{"role": "user", "content": "ping"}],
            "stream": False,
            "max_tokens": 8,
            "temperature": 0,
        }
        try:
            timeout = aiohttp.ClientTimeout(total=min(float(model_config.timeout or 30), 30.0))
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.post(
                    f"{model_config.base_url.rstrip('/')}/chat/completions",
                    headers=headers,
                    json=payload,
                ) as response:
                    text = await response.text()
                    latency_ms = int((time.perf_counter() - started) * 1000)
                    if 200 <= response.status < 300:
                        return {
                            "ok": True,
                            "status": "ok",
                            "latency_ms": latency_ms,
                            "model": model_config.default,
                            "provider": model_config.provider,
                            "base_url": model_config.base_url,
                        }
                    return {
                        "ok": False,
                        "status": f"http_{response.status}",
                        "latency_ms": latency_ms,
                        "error": text[:500],
                        "model": model_config.default,
                        "provider": model_config.provider,
                        "base_url": model_config.base_url,
                    }
        except Exception as e:
            return {
                "ok": False,
                "status": "connection_error",
                "error": str(e),
                "model": model_config.default,
                "provider": model_config.provider,
                "base_url": model_config.base_url,
            }

    # agent.chat → returns events as they come (simplified: returns final response)
    async def _rpc_chat(self, params: dict) -> dict:
        """
        Send a chat message to the agent.

        Params:
            message: str          — the user's message
            session_id: str       — conversation session ID
            channel: str          — 'cli', 'telegram', 'feishu', etc.
            user_id: str          — user identifier
            model: str            — model to use
        """
        message: str = params["message"]
        session_id: str = params["session_id"]
        channel: str = params.get("channel", "cli")
        user_id: str = params.get("user_id", "local")
        model: str = params.get("model", "default")

        # Ensure session exists
        session = await self.db.get_session(session_id)
        if not session:
            session = await self.db.create_session(
                session_id=session_id,
                channel=channel,
                user_id=user_id,
                model=model,
            )

        # Run agent conversation
        response_chunks = []
        async for chunk in self.agent.chat(
            session_id=session_id,
            message=message,
            model_override=model,
        ):
            if isinstance(chunk, str):
                response_chunks.append(chunk)
        response_text = "".join(response_chunks)

        return {"response": response_text, "session_id": session_id}

    async def _rpc_chat_stream(self, params: dict) -> None:
        """
        Send a chat message and emit JSON-RPC notifications for each chunk.
        """
        message: str = params["message"]
        session_id: str = params["session_id"]
        channel: str = params.get("channel", "cli")
        user_id: str = params.get("user_id", "local")
        model: str = params.get("model", "default")

        session = await self.db.get_session(session_id)
        if not session:
            await self.db.create_session(
                session_id=session_id,
                channel=channel,
                user_id=user_id,
                model=model,
            )

        try:
            async for chunk in self.agent.chat(
                session_id=session_id,
                message=message,
                model_override=model,
            ):
                if isinstance(chunk, dict):
                    event = {**chunk, "session_id": session_id}
                    if "id" not in event and event.get("tool_call_id"):
                        event["id"] = event["tool_call_id"]
                    await self._send_notification("chat_stream_event", event)
                else:
                    await self._send_notification(
                        "chat_stream_event",
                        {
                            "type": "chunk",
                            "content": chunk,
                            "session_id": session_id,
                        },
                    )
            await self._send_notification(
                "chat_stream_event",
                {"type": "done", "session_id": session_id},
            )
        except Exception as e:
            log.error("chat_stream_error", session_id=session_id, error=str(e))
            await self._send_notification(
                "chat_stream_event",
                {"type": "error", "error": str(e), "session_id": session_id},
            )
            await self._send_notification(
                "chat_stream_event",
                {"type": "done", "session_id": session_id},
            )
        return None

    # agent.interrupt → stop current run
    async def _rpc_interrupt(self, params: dict) -> dict:
        session_id: str = params["session_id"]
        self.agent.interrupt(session_id)
        return {"ok": True}

    # memory.query → search memory
    async def _rpc_memory_query(self, params: dict) -> dict:
        query: str = params["query"]
        results = await self.db.memory_search(query)
        return {"results": [{"key": r.key, "value": r.value, "updated_at": r.updated_at} for r in results]}

    # memory.write → store a memory entry
    async def _rpc_memory_write(self, params: dict) -> dict:
        key: str = params["key"]
        value: str = params["value"]
        source: str = params.get("source", "agent")
        await self.db.memory_write(key, value, source=source)
        await self.db.memory_log_event(key, "write")
        return {"ok": True}

    async def _rpc_memory_list(self, params: dict) -> dict:
        limit: int = params.get("limit", 100)
        entries = await self.db.memory_all()
        return {
            "memory": [
                {
                    "key": entry.key,
                    "value": entry.value,
                    "updated_at": entry.updated_at,
                    "source": entry.source,
                    "tags": entry.tags or [],
                }
                for entry in list(entries)[:limit]
            ]
        }

    async def _rpc_memory_delete(self, params: dict) -> dict:
        memory_id: str = params.get("memory_id") or params["key"]
        deleted = await self.db.memory_delete(memory_id)
        if deleted:
            await self.db.memory_log_event(memory_id, "delete")
        return {"ok": deleted, "memory_id": memory_id}

    # skills.list → installed skills
    async def _rpc_skills_list(self, params: dict) -> dict:
        skills = await self.db.skill_list()
        return {
            "skills": [
                {
                    "id": s.id,
                    "name": s.name,
                    "description": s.description,
                    "triggers": s.triggers,
                    "source": s.source,
                    "last_used_at": s.last_used_at,
                }
                for s in skills
            ]
        }

    # skills.invoke → run a skill
    async def _rpc_skills_invoke(self, params: dict) -> dict:
        skill_id: str = params["skill_id"]
        skill = await self.db.skill_get(skill_id)
        if not skill:
            raise JSONRPCError(METHOD_NOT_FOUND, f"Skill not found: {skill_id}")
        await self.db.skill_update_used(skill_id)
        # Skill execution would go here
        return {"ok": True, "skill_id": skill_id}

    # safety.check_command → classify a command
    async def _rpc_safety_check(self, params: dict) -> dict:
        command: str = params["command"]
        level = self.safety.check(command)
        matched_pattern = self.safety.last_matched
        return {
            "level": level.value,
            "pattern": matched_pattern,
            "requires_confirmation": level == SafetyLevel.RED,
        }

    # safety.execute → execute after safety check
    async def _rpc_safety_execute(self, params: dict) -> dict:
        command: str = params["command"]
        session_id: str | None = params.get("session_id")

        level = self.safety.check(command)
        await self.db.audit_log(
            level=level.value,
            command=command,
            action="executed" if level != SafetyLevel.RED else "blocked",
            session_id=session_id,
            pattern_matched=self.safety.last_matched,
        )

        if level == SafetyLevel.RED:
            raise JSONRPCError(
                INTERNAL_ERROR,
                "RED tier commands require explicit user approval",
                {"level": "red", "command": command},
            )

        # For now, just log yellow and execute green
        # Actual command execution would go through the tool system
        return {"ok": True, "level": level.value}

    # heartbeat.trigger → run heartbeat checks now
    async def _rpc_heartbeat_trigger(self, params: dict) -> dict:
        # Would trigger the heartbeat scheduler here
        return {"ok": True}

    async def _rpc_heartbeat_status(self, params: dict) -> dict:
        return {
            "status": "ok",
            "checked_at": self.db._now_ms(),
        }

    # audit.recent → get recent audit events
    async def _rpc_audit_recent(self, params: dict) -> dict:
        limit: int = params.get("limit", 50)
        level: str | None = params.get("level")
        events = await self.db.audit_recent(limit, level)
        return {
            "events": [
                {
                    "id": e.id,
                    "timestamp": e.timestamp,
                    "level": e.level,
                    "command": e.command,
                    "action": e.action,
                    "result": e.result,
                }
                for e in events
            ]
        }

    # audit.summary → audit statistics
    async def _rpc_audit_summary(self, params: dict) -> dict:
        days: int = params.get("days", 7)
        return await self.db.audit_summary(days)

    # session.list → list sessions
    async def _rpc_session_list(self, params: dict) -> dict:
        limit: int = params.get("limit", 50)
        offset: int = params.get("offset", 0)
        sessions = await self.db.list_sessions(limit, offset)
        return {
            "sessions": [
                _session_to_dict(s)
                for s in sessions
            ]
        }

    async def _rpc_session_get(self, params: dict) -> dict:
        session_id: str = params["session_id"]
        session = await self.db.get_session(session_id)
        if not session:
            raise JSONRPCError(METHOD_NOT_FOUND, f"Session not found: {session_id}")
        messages = await self.db.get_messages(session_id)
        return {
            "session": _session_to_dict(session),
            "messages": [
                {
                    "id": m.id,
                    "role": m.role,
                    "content": m.content,
                    "tool_name": m.tool_name,
                    "created_at": m.created_at,
                }
                for m in messages
            ],
        }

    async def _rpc_session_message_append(self, params: dict) -> dict:
        """Append a non-streamed message to an existing session."""
        session_id: str = params["session_id"]
        role: str = params["role"]
        content: str = params["content"]
        tool_name: str | None = params.get("tool_name")
        message_id: str = params.get("message_id") or str(uuid.uuid4())

        if role not in {"user", "assistant", "tool"}:
            raise JSONRPCError(INVALID_PARAMS, f"Invalid message role: {role}")

        session = await self.db.get_session(session_id)
        if not session:
            raise JSONRPCError(METHOD_NOT_FOUND, f"Session not found: {session_id}")

        message = await self.db.add_message(
            message_id=message_id,
            session_id=session_id,
            role=role,
            content=content,
            tool_name=tool_name,
        )
        return {
            "message": {
                "id": message.id,
                "role": message.role,
                "content": message.content,
                "tool_name": message.tool_name,
                "created_at": message.created_at,
            }
        }

    async def _rpc_session_delete(self, params: dict) -> dict:
        session_id: str = params["session_id"]
        await self.db.delete_session(session_id)
        return {"ok": True}

    # ─── Session Management ─────────────────────────────────────────────────

    async def _rpc_session_create(self, params: dict) -> dict:
        session_id = params.get("session_id") or str(uuid.uuid4())
        title = params.get("title")
        channel = params.get("channel", "web")
        user_id = params.get("user_id", "web_user")
        model = params.get("model", "default")

        session = await self.db.create_session(
            session_id=session_id,
            channel=channel,
            user_id=user_id,
            model=model,
            title=title,
        )
        return {"session": _session_to_dict(session)}

    # ─── Goal Mode ─────────────────────────────────────────────────────────

    async def _rpc_goal_create(self, params: dict) -> dict:
        import re
        goal_text = params["goal_text"]
        criteria = params.get("criteria", [])
        title = params.get("title") or goal_text[:60]

        # Generate goal ID
        existing = await self.db.goal_list()
        next_num = len(existing) + 1
        goal_id = f"G-{next_num:03d}"

        goal = await self.db.goal_create(
            goal_id=goal_id,
            title=title,
            goal_text=goal_text,
            criteria=criteria,
        )

        # Create goal directory structure
        goal_dir = Path.home() / ".aegis" / "workspace" / "goals" / goal_id
        (goal_dir).mkdir(parents=True, exist_ok=True)
        (goal_dir / "code_v0001").mkdir(exist_ok=True)
        (goal_dir / "tests_v0001").mkdir(exist_ok=True)
        (goal_dir / "code_v0001" / "SPEC.md").write_text(f"# {title}\n\n{goal_text}\n")
        (goal_dir / "tests_v0001" / "README.md").write_text(f"# Tests for {title}\n")

        # Create GOAL.md file
        # Create GOAL.md file
        import datetime as _dt
        goal_md = goal_dir / "GOAL.md"
        criteria_lines = "\n".join(f"- [ ] {c}" for c in criteria)
        goal_md.write_text(
            f"# {title}\n\n"
            f"**Goal ID:** {goal_id}\n"
            f"**Status:** 🔄 In Progress\n"
            f"**Started:** {_dt.datetime.now().date()}\n\n"
            f"**Goal:**\n{goal_text}\n\n"
            f"**Criteria for success:**\n{criteria_lines}\n\n"
            f"**Progress notes:**\n- (started)\n"
        )

        await self.db.goal_event_log(goal_id, "started", {"title": title})

        return {
            "goal_id": goal_id,
            "title": title,
            "status": "active",
            "current_version": "v0001",
        }

    async def _rpc_goal_list(self, params: dict) -> dict:
        status = params.get("status")
        goals = await self.db.goal_list(status=status)
        return {
            "goals": [
                {
                    "id": g.id,
                    "title": g.title,
                    "goal_text": g.goal_text,
                    "criteria": g.criteria,
                    "status": g.status,
                    "current_version": g.current_version,
                    "subagent_count": g.subagent_count,
                    "total_tokens": g.total_tokens,
                    "created_at": g.created_at,
                    "updated_at": g.updated_at,
                    "completed_at": g.completed_at,
                }
                for g in goals
            ]
        }

    async def _rpc_goal_get(self, params: dict) -> dict:
        goal_id = params["goal_id"]
        goal = await self.db.goal_get(goal_id)
        if not goal:
            raise JSONRPCError(METHOD_NOT_FOUND, f"Goal not found: {goal_id}")
        events = await self.db.goal_events_list(goal_id)
        return {
            "goal": {
                "id": goal.id,
                "title": goal.title,
                "goal_text": goal.goal_text,
                "criteria": goal.criteria,
                "status": goal.status,
                "current_version": goal.current_version,
                "subagent_count": goal.subagent_count,
                "total_tokens": goal.total_tokens,
                "created_at": goal.created_at,
                "updated_at": goal.updated_at,
                "completed_at": goal.completed_at,
            },
            "events": [
                {"event_type": e.event_type, "details": e.details, "created_at": e.created_at}
                for e in events
            ],
        }

    async def _rpc_goal_stop(self, params: dict) -> dict:
        goal_id = params["goal_id"]
        reason = params.get("reason", "user_stopped")
        if hasattr(self.goal_master, "stop_goal"):
            await self.goal_master.stop_goal(goal_id)
        await self.db.goal_update_status(goal_id, "stopped")
        await self.db.goal_event_log(goal_id, "stopped", {"reason": reason})
        return {"goal_id": goal_id, "status": "stopped"}

    async def _rpc_goal_eval(self, params: dict) -> dict:
        """Evaluate goal criteria — called by Master Agent periodically."""
        goal_id = params["goal_id"]
        result = await self.goal_master.evaluate_goal(goal_id)
        if result.get("success") is False:
            raise JSONRPCError(METHOD_NOT_FOUND, f"Goal not found: {goal_id}")
        return result

    # ─── Goal Mode (via GoalMaster) ───────────────────────────────────────────

    async def _rpc_goal_restart(self, params: dict) -> dict:
        """
        Restart a stopped or failed goal by re-running the GoalMaster.

        Args:
            params: dict with 'goal_id'

        Returns:
            Goal execution result
        """
        goal_id = params["goal_id"]

        # Reset goal status to active
        await self.db.goal_update_status(goal_id, "active")
        await self.db.goal_event_log(goal_id, "subagent_restart", {"reason": "user_requested_restart"})

        # Run the goal via GoalMaster
        result = await self.goal_master.run_goal(goal_id)
        return result

    async def _rpc_goal_start(self, params: dict) -> dict:
        """Start a goal in the GoalMaster background loop."""
        goal_id = params["goal_id"]
        reason = params.get("reason", "api_requested")
        if hasattr(self.goal_master, "start_goal"):
            result = await self.goal_master.start_goal(goal_id, reason=reason)
        else:
            result = await self.goal_master.run_goal(goal_id)
        if result.get("success") is False and "not found" in result.get("error", "").lower():
            raise JSONRPCError(METHOD_NOT_FOUND, result["error"])
        return result

    async def _rpc_goal_check(self, params: dict) -> dict:
        """
        Check the current status of a goal without running it.

        Args:
            params: dict with 'goal_id'

        Returns:
            Goal status and progress information
        """
        goal_id = params["goal_id"]
        result = await self.goal_master.check_goal(goal_id)
        return result
