"""
JSON-RPC 2.0 Server over Unix Domain Socket.

The daemon exposes a JSON-RPC interface via a Unix domain socket.
Clients (gateway) connect via this socket to send requests and receive responses.
"""

from __future__ import annotations

import asyncio
import json
import logging
import uuid
from pathlib import Path
from typing import Any, Callable, Coroutine

import structlog

from aegis.memory.db import Database
from aegis.runtime.agent import AegisAgent
from aegis.safety.policy import SafetyPolicy, SafetyLevel
from aegis.goal_mode.master import GoalMaster
from aegis.config import AegisConfig

log = structlog.get_logger()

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
        self.agent = agent or AegisAgent(db, config=self._agent_config_from_aegis_config(self.config))
        self.safety = SafetyPolicy(workspace_path=self.config.workspace_dir)
        self.goal_master = GoalMaster(db, self.config, self.agent)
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
                api_key=config.model.api_key,
                default_model=config.model.model,
                max_tokens=config.model.max_tokens,
                temperature=config.model.temperature,
            ),
        )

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

        # Add user message
        await self.db.add_message(
            message_id=str(uuid.uuid4()),
            session_id=session_id,
            role="user",
            content=message,
        )

        # Run agent conversation
        response_text = await self.agent.chat(
            session_id=session_id,
            model=model,
        )

        # Add assistant message
        await self.db.add_message(
            message_id=str(uuid.uuid4()),
            session_id=session_id,
            role="assistant",
            content=response_text,
        )

        return {"response": response_text, "session_id": session_id}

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
                {
                    "id": s.id,
                    "channel": s.channel,
                    "user_id": s.user_id,
                    "created_at": s.created_at,
                    "updated_at": s.updated_at,
                    "model": s.model,
                }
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
            "session": {
                "id": session.id,
                "channel": session.channel,
                "user_id": session.user_id,
                "created_at": session.created_at,
                "updated_at": session.updated_at,
                "model": session.model,
            },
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
        return {
            "session": {
                "session_id": session.id,
                "channel": session.channel,
                "user_id": session.user_id,
                "created_at": session.created_at,
                "model": session.model,
            }
        }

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
        await self.db.goal_update_status(goal_id, "stopped")
        await self.db.goal_event_log(goal_id, "stopped", {"reason": reason})
        return {"goal_id": goal_id, "status": "stopped"}

    async def _rpc_goal_eval(self, params: dict) -> dict:
        """Evaluate goal criteria — called by Master Agent periodically."""
        goal_id = params["goal_id"]
        goal = await self.db.goal_get(goal_id)
        if not goal:
            raise JSONRPCError(METHOD_NOT_FOUND, f"Goal not found: {goal_id}")

        # For now, auto-eval: check if criteria are met based on test results
        # This is a placeholder — the actual Master Agent will do smarter evaluation
        criteria_results = {}
        for criterion in goal.criteria:
            # Placeholder: mark as "unknown" — requires actual verification
            criteria_results[criterion] = "unknown"

        return {
            "goal_id": goal_id,
            "status": goal.status,
            "criteria_results": criteria_results,
            "all_met": False,  # Placeholder
        }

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
