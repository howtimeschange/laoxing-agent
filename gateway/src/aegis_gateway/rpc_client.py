"""
JSON-RPC Client — connects to Aegis daemon via Unix Domain Socket.
"""

from __future__ import annotations

import asyncio
import itertools
import json
import logging
from pathlib import Path
from typing import Any, AsyncGenerator

import structlog

log = logging.getLogger(__name__)


class AegisRPCError(Exception):
    def __init__(self, code: int, message: str, data: Any = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.data = data


class AegisRPCClient:
    """
    Client for the Aegis daemon JSON-RPC interface.

    Connects to the daemon via Unix Domain Socket and sends
    JSON-RPC 2.0 requests.
    """

    def __init__(self, socket_path: Path = Path("~/.aegis/aegis.sock").expanduser(), timeout: float = 30.0):
        self.socket_path = socket_path
        self.timeout = timeout
        self._reader: asyncio.StreamReader | None = None
        self._writer: asyncio.StreamWriter | None = None
        self._request_ids = itertools.count(1)
        self._request_lock = asyncio.Lock()

    async def _ensure_connected(self) -> None:
        """Lazy connect."""
        if self._writer and not self._writer.is_closing():
            return
        self._reader, self._writer = await asyncio.wait_for(
            asyncio.open_unix_connection(str(self.socket_path)),
            timeout=self.timeout,
        )

    async def _send_request(
        self, method: str, params: dict | None = None
    ) -> dict:
        """Send a JSON-RPC request and return the result."""
        async with self._request_lock:
            await self._ensure_connected()
            assert self._reader is not None
            assert self._writer is not None

            request_id = next(self._request_ids)
            request = {
                "jsonrpc": "2.0",
                "id": request_id,
                "method": method,
                "params": params or {},
            }

            try:
                self._writer.write((json.dumps(request) + "\n").encode())
                await asyncio.wait_for(self._writer.drain(), timeout=self.timeout)

                line = await asyncio.wait_for(
                    self._reader.readline(),
                    timeout=self.timeout,
                )
            except (BrokenPipeError, ConnectionResetError, OSError, asyncio.TimeoutError):
                await self._reset_connection()
                raise

            if not line:
                await self._reset_connection()
                raise ConnectionError("Daemon closed connection")

            try:
                response = json.loads(line.decode())
            except json.JSONDecodeError as exc:
                await self._reset_connection()
                raise ConnectionError("Daemon returned invalid JSON") from exc

            if response.get("id") != request_id:
                raise ConnectionError(
                    f"Daemon response id mismatch: expected {request_id}, got {response.get('id')}"
                )

            if "error" in response:
                err = response["error"]
                raise AegisRPCError(err["code"], err["message"], err.get("data"))

            if "result" not in response:
                raise ConnectionError("Daemon response missing result")

            return response["result"]

    async def _send_stream_request(
        self,
        method: str,
        params: dict | None = None,
        event_method: str = "chat_stream_event",
    ) -> AsyncGenerator[dict, None]:
        """Send a JSON-RPC request that returns notification events."""
        async with self._request_lock:
            await self._ensure_connected()
            assert self._reader is not None
            assert self._writer is not None

            request_id = next(self._request_ids)
            request = {
                "jsonrpc": "2.0",
                "id": request_id,
                "method": method,
                "params": params or {},
            }

            try:
                self._writer.write((json.dumps(request) + "\n").encode())
                await asyncio.wait_for(self._writer.drain(), timeout=self.timeout)

                while True:
                    line = await asyncio.wait_for(
                        self._reader.readline(),
                        timeout=self.timeout,
                    )
                    if not line:
                        await self._reset_connection()
                        raise ConnectionError("Daemon closed connection")

                    try:
                        response = json.loads(line.decode())
                    except json.JSONDecodeError as exc:
                        await self._reset_connection()
                        raise ConnectionError("Daemon returned invalid JSON") from exc

                    if response.get("id") == request_id and "error" in response:
                        err = response["error"]
                        raise AegisRPCError(err["code"], err["message"], err.get("data"))

                    if response.get("id") == request_id and "result" in response:
                        event = response["result"]
                    elif response.get("method") == event_method:
                        event = response.get("params", {})
                    else:
                        raise ConnectionError(
                            f"Unexpected daemon stream message: {response}"
                        )

                    yield event

                    if event.get("type") == "done":
                        break
            except (BrokenPipeError, ConnectionResetError, OSError, asyncio.TimeoutError):
                await self._reset_connection()
                raise

    async def _reset_connection(self) -> None:
        """Drop a broken socket so the next request reconnects."""
        writer = self._writer
        self._reader = None
        self._writer = None
        if writer and not writer.is_closing():
            writer.close()
            try:
                await writer.wait_closed()
            except OSError:
                pass

    async def close(self) -> None:
        if self._writer:
            self._writer.close()
            await self._writer.wait_closed()
            self._writer = None
            self._reader = None

    # ─── Core RPC Methods ─────────────────────────────────────────────────────

    async def call(self, method: str, params: dict = {}) -> dict:
        """Generic RPC call."""
        return await self._send_request(method, params)

    async def health(self) -> dict:
        """Check daemon health."""
        return await self._send_request("ping")

    # ─── Config / Model Methods ───────────────────────────────────────────────

    async def config_get(self) -> dict:
        """Get redacted daemon configuration."""
        return await self._send_request("config_get")

    async def models_list(self) -> dict:
        """List configured and curated models."""
        return await self._send_request("models_list")

    async def model_update(self, payload: dict[str, Any]) -> dict:
        """Update persisted model configuration."""
        return await self._send_request("model_update", payload)

    async def model_test(self, payload: dict[str, Any] | None = None) -> dict:
        """Test model connectivity with optional overrides."""
        return await self._send_request("model_test", payload or {})

    async def model_aliases_list(self) -> dict:
        """List built-in model aliases."""
        return await self._send_request("model_aliases_list")

    async def model_switch(self, model: str, provider: str | None = None) -> dict:
        """Switch default model."""
        params = {"model": model}
        if provider:
            params["provider"] = provider
        return await self._send_request("model_switch", params)

    async def provider_test(self, payload: dict[str, Any]) -> dict:
        """Test one provider/model configuration."""
        return await self._send_request("provider_test", payload)

    # ─── Tool / Terminal / Command Methods ───────────────────────────────────

    async def tools_list(self) -> dict:
        """List registered tools and toolsets."""
        return await self._send_request("tools_list")

    async def tool_call(self, name: str, arguments: dict[str, Any] | None = None) -> dict:
        """Call one registered tool."""
        return await self._send_request("tool_call", {"name": name, "arguments": arguments or {}})

    async def terminal_backends(self) -> dict:
        """List terminal backends."""
        return await self._send_request("terminal_backends")

    async def terminal_run(
        self,
        command: str,
        backend: str = "local",
        workdir: str | None = None,
        timeout: float = 300,
    ) -> dict:
        """Run a terminal command through the daemon."""
        return await self._send_request(
            "terminal_run",
            {
                "command": command,
                "backend": backend,
                "workdir": workdir,
                "timeout": timeout,
            },
        )

    async def commands_list(self) -> dict:
        """List slash commands."""
        return await self._send_request("commands_list")

    async def command_parse(self, text: str) -> dict:
        """Parse a slash command."""
        return await self._send_request("command_parse", {"input": text})

    # ─── Channel Methods ──────────────────────────────────────────────────────

    async def channels_list(self) -> dict:
        """List channel configs, directory entries, and pairing state."""
        return await self._send_request("channels_list")

    async def channel_update(self, payload: dict[str, Any]) -> dict:
        """Update one channel configuration."""
        return await self._send_request("channel_update", payload)

    async def channel_test(self, payload: dict[str, Any]) -> dict:
        """Test one channel configuration."""
        return await self._send_request("channel_test", payload)

    async def pairing_create(self, payload: dict[str, Any]) -> dict:
        """Create a pairing request/code."""
        return await self._send_request("pairing_create", payload)

    async def pairing_approve(self, payload: dict[str, Any]) -> dict:
        """Approve a pairing code."""
        return await self._send_request("pairing_approve", payload)

    async def pairing_list(self, platform: str | None = None) -> dict:
        """List pending and approved pairing entries."""
        params = {"platform": platform} if platform else {}
        return await self._send_request("pairing_list", params)

    # ─── Session Methods ──────────────────────────────────────────────────────

    async def session_create(
        self,
        session_id: str | None = None,
        title: str | None = None,
        channel: str = "web",
        user_id: str = "web_user",
        model: str = "default",
    ) -> dict:
        """Create a new session."""
        return await self._send_request("session_create", {
            "session_id": session_id,
            "title": title,
            "channel": channel,
            "user_id": user_id,
            "model": model,
        })

    async def session_list(self, limit: int = 50, offset: int = 0) -> dict:
        """List sessions."""
        return await self._send_request("session_list", {"limit": limit, "offset": offset})

    async def session_get(self, session_id: str) -> dict:
        """Get session with messages."""
        return await self._send_request("session_get", {"session_id": session_id})

    async def session_delete(self, session_id: str) -> dict:
        """Delete a session."""
        return await self._send_request("session_delete", {"session_id": session_id})

    async def session_message_append(
        self,
        session_id: str,
        role: str,
        content: str,
        message_id: str | None = None,
        tool_name: str | None = None,
    ) -> dict:
        """Append a non-streamed message to an existing session."""
        return await self._send_request("session_message_append", {
            "session_id": session_id,
            "role": role,
            "content": content,
            "message_id": message_id,
            "tool_name": tool_name,
        })

    async def session_send(
        self,
        message: str,
        session_id: str,
        channel: str = "web",
        user_id: str = "web_user",
        model: str = "default",
    ) -> dict:
        """Send a chat message and get response."""
        return await self._send_request("chat", {
            "message": message,
            "session_id": session_id,
            "channel": channel,
            "user_id": user_id,
            "model": model,
        })

    async def session_stream(
        self,
        message: str,
        session_id: str,
        channel: str = "web",
        user_id: str = "web_user",
        model: str = "default",
    ) -> AsyncGenerator[dict, None]:
        """Send a chat message and yield streaming response events."""
        async for event in self._send_stream_request(
            "chat_stream",
            {
                "message": message,
                "session_id": session_id,
                "channel": channel,
                "user_id": user_id,
                "model": model,
            },
        ):
            yield event

    # ─── Goal Methods ────────────────────────────────────────────────────────

    async def goal_create(
        self,
        goal_text: str,
        title: str | None = None,
        criteria: list[str] | None = None,
    ) -> dict:
        """Create a new goal."""
        return await self._send_request("goal_create", {
            "goal_text": goal_text,
            "title": title,
            "criteria": criteria or [],
        })

    async def goal_list(self, status: str | None = None) -> dict:
        """List goals."""
        return await self._send_request("goal_list", {"status": status})

    async def goal_get(self, goal_id: str) -> dict:
        """Get goal with events."""
        return await self._send_request("goal_get", {"goal_id": goal_id})

    async def goal_stop(self, goal_id: str, reason: str = "user_stopped") -> dict:
        """Stop a goal."""
        return await self._send_request("goal_stop", {"goal_id": goal_id, "reason": reason})

    async def goal_restart(self, goal_id: str) -> dict:
        """Restart a goal."""
        return await self._send_request("goal_restart", {"goal_id": goal_id})

    async def goal_start(self, goal_id: str, reason: str = "api_requested") -> dict:
        """Start a goal in the daemon background loop."""
        return await self._send_request("goal_start", {"goal_id": goal_id, "reason": reason})

    # ─── Additional Convenience Methods ───────────────────────────────────────

    async def get_state(self) -> dict:
        return await self._send_request("get_state")

    async def interrupt(self, session_id: str) -> dict:
        return await self._send_request("interrupt", {"session_id": session_id})

    async def memory_query(self, query: str) -> dict:
        return await self._send_request("memory_query", {"query": query})

    async def memory_list(self, limit: int = 100, category: str | None = None) -> dict:
        return await self._send_request("memory_list", {"limit": limit, "category": category})

    async def memory_write(self, key: str, value: str, source: str = "agent") -> dict:
        return await self._send_request("memory_write", {"key": key, "value": value, "source": source})

    async def memory_delete(self, memory_id: str) -> dict:
        return await self._send_request("memory_delete", {"memory_id": memory_id})

    async def skills_list(self) -> dict:
        return await self._send_request("skills_list")

    async def skills_invoke(self, skill_id: str) -> dict:
        return await self._send_request("skills_invoke", {"skill_id": skill_id})

    async def safety_check(self, command: str) -> dict:
        return await self._send_request("safety_check", {"command": command})

    async def safety_execute(self, command: str, session_id: str | None = None) -> dict:
        return await self._send_request("safety_execute", {"command": command, "session_id": session_id})

    async def audit_recent(self, limit: int = 50, level: str | None = None) -> dict:
        return await self._send_request("audit_recent", {"limit": limit, "level": level})

    async def audit_summary(self, days: int = 7) -> dict:
        return await self._send_request("audit_summary", {"days": days})

    async def heartbeat_trigger(self) -> dict:
        return await self._send_request("heartbeat_trigger")

    async def heartbeat_status(self) -> dict:
        return await self._send_request("heartbeat_status")

    async def goal_check(self, goal_id: str) -> dict:
        return await self._send_request("goal_check", {"goal_id": goal_id})

    async def goal_eval(self, goal_id: str) -> dict:
        return await self._send_request("goal_eval", {"goal_id": goal_id})


# Alias for backwards compatibility
DaemonRPCClient = AegisRPCClient
DaemonRPCError = AegisRPCError
