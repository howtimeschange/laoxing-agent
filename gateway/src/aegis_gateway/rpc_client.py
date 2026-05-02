"""
JSON-RPC Client — connects to Aegis daemon via Unix Domain Socket.
"""

from __future__ import annotations

import asyncio
import json
import logging
from pathlib import Path
from typing import Any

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

    async def _ensure_connected(self) -> None:
        """Lazy connect."""
        if self._writer:
            return
        self._reader, self._writer = await asyncio.wait_for(
            asyncio.open_unix_connection(str(self.socket_path)),
            timeout=self.timeout,
        )

    async def _send_request(
        self, method: str, params: dict | None = None
    ) -> dict:
        """Send a JSON-RPC request and return the result."""
        await self._ensure_connected()

        request = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": method,
            "params": params or {},
        }

        self._writer.write((json.dumps(request) + "\n").encode())
        await asyncio.wait_for(self._writer.drain(), timeout=self.timeout)

        line = await asyncio.wait_for(self._reader.readline(), timeout=self.timeout)
        if not line:
            raise ConnectionError("Daemon closed connection")

        response = json.loads(line.decode())

        if "error" in response:
            err = response["error"]
            raise AegisRPCError(err["code"], err["message"], err.get("data"))

        return response["result"]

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

    # ─── Additional Convenience Methods ───────────────────────────────────────

    async def get_state(self) -> dict:
        return await self._send_request("get_state")

    async def interrupt(self, session_id: str) -> dict:
        return await self._send_request("interrupt", {"session_id": session_id})

    async def memory_query(self, query: str) -> dict:
        return await self._send_request("memory_query", {"query": query})

    async def memory_write(self, key: str, value: str, source: str = "agent") -> dict:
        return await self._send_request("memory_write", {"key": key, "value": value, "source": source})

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


# Alias for backwards compatibility
DaemonRPCClient = AegisRPCClient
DaemonRPCError = AegisRPCError
