from __future__ import annotations

import asyncio
import json
import unittest
from typing import Any

from aegis_gateway.main import create_app


class FakeRPCClient:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, Any]]] = []

    async def health(self) -> dict[str, Any]:
        self.calls.append(("ping", {}))
        return {"status": "ok", "version": "0.1.0"}

    async def session_list(self, limit: int = 50, offset: int = 0) -> dict[str, Any]:
        self.calls.append(("session_list", {"limit": limit, "offset": offset}))
        return {
            "sessions": [
                {
                    "id": "s1",
                    "session_id": "s1",
                    "title": "First",
                    "channel": "web",
                    "user_id": "web_user",
                    "created_at": 1,
                    "updated_at": 2,
                    "model": "default",
                }
            ]
        }

    async def session_create(
        self,
        session_id: str | None = None,
        title: str | None = None,
        channel: str = "web",
        user_id: str = "web_user",
        model: str = "default",
    ) -> dict[str, Any]:
        self.calls.append(
            (
                "session_create",
                {
                    "session_id": session_id,
                    "title": title,
                    "channel": channel,
                    "user_id": user_id,
                    "model": model,
                },
            )
        )
        return {
            "session": {
                "id": session_id or "s-new",
                "session_id": session_id or "s-new",
                "title": title,
                "channel": channel,
                "user_id": user_id,
                "created_at": 1,
                "updated_at": 1,
                "model": model,
            }
        }

    async def session_send(
        self,
        message: str,
        session_id: str,
        channel: str = "web",
        user_id: str = "web_user",
        model: str = "default",
    ) -> dict[str, Any]:
        self.calls.append(
            (
                "chat",
                {
                    "message": message,
                    "session_id": session_id,
                    "channel": channel,
                    "user_id": user_id,
                    "model": model,
                },
            )
        )
        return {"session_id": session_id, "response": "hello from daemon"}

    async def session_message_append(
        self,
        session_id: str,
        role: str,
        content: str,
        message_id: str | None = None,
        tool_name: str | None = None,
    ) -> dict[str, Any]:
        self.calls.append(
            (
                "session_message_append",
                {
                    "session_id": session_id,
                    "role": role,
                    "content": content,
                    "message_id": message_id,
                    "tool_name": tool_name,
                },
            )
        )
        return {
            "message": {
                "id": message_id or "m-local",
                "role": role,
                "content": content,
                "tool_name": tool_name,
                "created_at": 3,
            }
        }

    async def session_stream(
        self,
        message: str,
        session_id: str,
        channel: str = "web",
        user_id: str = "web_user",
        model: str = "default",
    ):
        self.calls.append(
            (
                "chat_stream",
                {
                    "message": message,
                    "session_id": session_id,
                    "channel": channel,
                    "user_id": user_id,
                    "model": model,
                },
            )
        )
        yield {"type": "chunk", "content": "hello "}
        yield {"type": "chunk", "content": "from daemon"}
        yield {"type": "done", "session_id": session_id}

    async def goal_list(self, status: str | None = None) -> dict[str, Any]:
        self.calls.append(("goal_list", {"status": status}))
        return {"goals": []}

    async def goal_create(
        self,
        goal_text: str,
        title: str | None = None,
        criteria: list[str] | None = None,
    ) -> dict[str, Any]:
        self.calls.append(("goal_create", {"goal_text": goal_text, "title": title, "criteria": criteria or []}))
        return {
            "goal_id": "G-001",
            "title": title or "Goal",
            "status": "active",
            "current_version": "v0001",
        }

    async def goal_start(self, goal_id: str, reason: str = "api_requested") -> dict[str, Any]:
        self.calls.append(("goal_start", {"goal_id": goal_id, "reason": reason}))
        return {"success": True, "goal_id": goal_id, "status": "started"}

    async def goal_restart(self, goal_id: str) -> dict[str, Any]:
        self.calls.append(("goal_restart", {"goal_id": goal_id}))
        return {"success": True, "goal_id": goal_id, "status": "completed"}

    async def goal_check(self, goal_id: str) -> dict[str, Any]:
        self.calls.append(("goal_check", {"goal_id": goal_id}))
        return {
            "success": True,
            "goal": {"id": goal_id, "status": "active"},
            "events": [],
        }

    async def goal_eval(self, goal_id: str) -> dict[str, Any]:
        self.calls.append(("goal_eval", {"goal_id": goal_id}))
        return {
            "goal_id": goal_id,
            "status": "active",
            "criteria_results": {"build: npm run build": "pass"},
            "all_met": True,
        }

    async def skills_list(self) -> dict[str, Any]:
        self.calls.append(("skills_list", {}))
        return {
            "skills": [
                {"id": "writer", "name": "Writer", "description": "Draft things"}
            ]
        }

    async def config_get(self) -> dict[str, Any]:
        self.calls.append(("config_get", {}))
        return {
            "model": {
                "default": "MiniMax-M2.7-highspeed",
                "model": "MiniMax-M2.7-highspeed",
                "provider": "minimax-cn",
                "base_url": "https://api.minimaxi.com/v1",
                "api_key_env": "MINIMAX_API_KEY",
                "api_key_set": False,
                "api_mode": "chat_completions",
                "max_tokens": 8192,
                "temperature": 0.7,
                "timeout": 120.0,
            },
            "providers": {
                "minimax-cn": {
                    "id": "minimax-cn",
                    "name": "MiniMax China",
                    "base_url": "https://api.minimaxi.com/v1",
                    "api_key_env": "MINIMAX_API_KEY",
                    "api_mode": "chat_completions",
                    "auth_type": "api_key",
                },
                "openrouter": {
                    "id": "openrouter",
                    "name": "OpenRouter",
                    "base_url": "https://openrouter.ai/api/v1",
                    "api_key_env": "OPENROUTER_API_KEY",
                    "api_mode": "chat_completions",
                    "auth_type": "api_key",
                },
            },
        }

    async def models_list(self) -> dict[str, Any]:
        self.calls.append(("models_list", {}))
        return {
            "current": {
                "default": "MiniMax-M2.7-highspeed",
                "model": "MiniMax-M2.7-highspeed",
                "provider": "minimax-cn",
                "base_url": "https://api.minimaxi.com/v1",
                "api_key_env": "MINIMAX_API_KEY",
                "api_key_set": False,
                "api_mode": "chat_completions",
                "max_tokens": 8192,
                "temperature": 0.7,
                "timeout": 120.0,
            },
            "providers": {},
            "models": [
                {
                    "id": "MiniMax-M2.7-highspeed",
                    "name": "MiniMax M2.7 Highspeed",
                    "provider": "minimax-cn",
                },
                {
                    "id": "moonshotai/kimi-k2.6",
                    "name": "Kimi K2.6",
                    "provider": "openrouter",
                },
            ],
        }

    async def model_update(self, payload: dict[str, Any]) -> dict[str, Any]:
        self.calls.append(("model_update", payload))
        return {
            "ok": True,
            "model": {
                "default": payload["default"],
                "model": payload["default"],
                "provider": payload["provider"],
                "base_url": payload["base_url"].rstrip("/"),
                "api_key_env": payload["api_key_env"],
                "api_key_set": False,
                "api_mode": payload["api_mode"],
                "max_tokens": payload["max_tokens"],
                "temperature": payload["temperature"],
                "timeout": 120.0,
            },
        }

    async def model_test(self, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        self.calls.append(("model_test", payload or {}))
        return {
            "ok": True,
            "status": "ok",
            "latency_ms": 12,
            "model": (payload or {}).get("default", "MiniMax-M2.7-highspeed"),
            "provider": (payload or {}).get("provider", "minimax-cn"),
            "base_url": (payload or {}).get("base_url", "https://api.minimaxi.com/v1"),
        }

    async def model_aliases_list(self) -> dict[str, Any]:
        self.calls.append(("model_aliases_list", {}))
        return {"aliases": {"gpt": {"provider": "openai", "model": "gpt-5.4-mini"}}}

    async def model_switch(self, model: str, provider: str | None = None) -> dict[str, Any]:
        self.calls.append(("model_switch", {"model": model, "provider": provider}))
        return {
            "ok": True,
            "model": {
                "default": model,
                "model": model,
                "provider": provider or "openai",
                "base_url": "https://api.openai.com/v1",
                "api_key_env": "OPENAI_API_KEY",
                "api_key_set": False,
                "api_mode": "codex_responses",
                "max_tokens": 8192,
                "temperature": 0.7,
                "timeout": 120.0,
            },
        }

    async def provider_test(self, payload: dict[str, Any]) -> dict[str, Any]:
        self.calls.append(("provider_test", payload))
        return {"ok": True, "status": "ok", "model": payload.get("default", "gpt"), "provider": payload["provider"], "base_url": payload["base_url"]}

    async def tools_list(self) -> dict[str, Any]:
        self.calls.append(("tools_list", {}))
        return {
            "tools": [
                {"name": "terminal", "description": "Execute commands", "risk_level": "yellow", "parameters": {}},
                {"name": "read_file", "description": "Read files", "risk_level": "green", "parameters": {}},
            ],
            "toolsets": {"terminal": {"id": "terminal", "tools": ["terminal"], "available": True, "requirements": []}},
        }

    async def tool_call(self, name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
        self.calls.append(("tool_call", {"name": name, "arguments": arguments or {}}))
        return {"ok": True, "tool": name}

    async def terminal_backends(self) -> dict[str, Any]:
        self.calls.append(("terminal_backends", {}))
        return {
            "backends": {
                "local": {"id": "local", "name": "Local Shell", "available": True, "status": "ready", "description": "Local"}
            },
            "default_workdir": "/tmp",
        }

    async def terminal_run(self, command: str, backend: str = "local", workdir: str | None = None, timeout: float = 300) -> dict[str, Any]:
        self.calls.append(("terminal_run", {"command": command, "backend": backend, "workdir": workdir, "timeout": timeout}))
        return {"ok": True, "backend": backend, "status": "completed", "command": command, "workdir": workdir or "/tmp", "stdout": "ok", "stderr": "", "returncode": 0}

    async def commands_list(self) -> dict[str, Any]:
        self.calls.append(("commands_list", {}))
        return {"commands": [{"name": "goal agent", "summary": "Run goal", "usage": "/goal agent <目标>", "target": "goal", "aliases": []}]}

    async def command_parse(self, text: str) -> dict[str, Any]:
        self.calls.append(("command_parse", {"input": text}))
        return {"is_command": True, "command": "goal agent", "target": "goal", "args": {"goal_text": "写 README"}, "raw": text, "error": None}

    async def channels_list(self) -> dict[str, Any]:
        self.calls.append(("channels_list", {}))
        return {
            "channels": [
                {
                    "id": "telegram",
                    "name": "Telegram",
                    "enabled": True,
                    "configured": False,
                    "token_env": "TELEGRAM_BOT_TOKEN",
                    "home_env": "TELEGRAM_HOME_CHANNEL",
                    "home_channel": "123456",
                    "pairing_enabled": True,
                    "policy": "pairing",
                    "settings": {},
                    "directory": [{"id": "123456", "name": "Home", "type": "dm"}],
                    "supports_pairing": True,
                    "supports_directory": True,
                    "adapter": "planned",
                    "policies": ["disabled", "allowlist", "pairing", "open"],
                }
            ],
            "registry": {},
            "directory": {"updated_at": 1, "platforms": {}},
            "pairing": {"pending": [], "approved": []},
        }

    async def channel_update(self, payload: dict[str, Any]) -> dict[str, Any]:
        self.calls.append(("channel_update", payload))
        return {
            "ok": True,
            "channel": {
                "id": payload["id"],
                "name": "Telegram",
                "enabled": payload["enabled"],
                "configured": False,
                "token_env": payload["token_env"],
                "home_env": "TELEGRAM_HOME_CHANNEL",
                "home_channel": payload["home_channel"],
                "pairing_enabled": payload["pairing_enabled"],
                "policy": payload["policy"],
                "settings": payload.get("settings", {}),
                "directory": [{"id": payload["home_channel"], "name": payload["home_channel_name"], "type": "dm"}],
                "supports_pairing": True,
                "supports_directory": True,
                "adapter": "planned",
                "policies": ["disabled", "allowlist", "pairing", "open"],
            },
        }

    async def channel_test(self, payload: dict[str, Any]) -> dict[str, Any]:
        self.calls.append(("channel_test", payload))
        return {"ok": True, "status": "configured", "channel": payload["id"], "adapter": "planned"}

    async def pairing_create(self, payload: dict[str, Any]) -> dict[str, Any]:
        self.calls.append(("pairing_create", payload))
        return {"platform": payload["platform"], "code": "ABCDEFGH", "user_id": payload["user_id"], "user_name": payload.get("user_name", "")}

    async def pairing_approve(self, payload: dict[str, Any]) -> dict[str, Any]:
        self.calls.append(("pairing_approve", payload))
        return {"ok": True, "approved": {"platform": payload["platform"], "user_id": "u1", "user_name": "Old Xing"}}

    async def pairing_list(self, platform: str | None = None) -> dict[str, Any]:
        self.calls.append(("pairing_list", {"platform": platform}))
        return {
            "pending": [{"platform": platform or "telegram", "code": "ABCDEFGH", "user_id": "u1", "user_name": "Old Xing"}],
            "approved": [],
        }

    async def close(self) -> None:
        self.calls.append(("close", {}))


class ASGIResponse:
    def __init__(self, status: int, headers: dict[str, str], body: bytes):
        self.status = status
        self.headers = headers
        self.body = body

    def json(self) -> Any:
        return json.loads(self.body.decode())

    @property
    def text(self) -> str:
        return self.body.decode()


async def asgi_request(
    app,
    method: str,
    path: str,
    body: dict[str, Any] | None = None,
) -> ASGIResponse:
    raw_body = b"" if body is None else json.dumps(body).encode()
    messages = [
        {
            "type": "http.request",
            "body": raw_body,
            "more_body": False,
        }
    ]
    sent: list[dict[str, Any]] = []

    async def receive() -> dict[str, Any]:
        if messages:
            return messages.pop(0)
        await asyncio.sleep(0)
        return {"type": "http.disconnect"}

    async def send(message: dict[str, Any]) -> None:
        sent.append(message)

    query = b""
    path_only = path
    if "?" in path:
        path_only, query_text = path.split("?", 1)
        query = query_text.encode()

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method,
        "scheme": "http",
        "path": path_only,
        "raw_path": path_only.encode(),
        "query_string": query,
        "headers": [
            (b"host", b"testserver"),
            (b"content-type", b"application/json"),
        ],
        "client": ("127.0.0.1", 1234),
        "server": ("testserver", 80),
    }

    await app(scope, receive, send)

    start = next(message for message in sent if message["type"] == "http.response.start")
    body_bytes = b"".join(
        message.get("body", b"")
        for message in sent
        if message["type"] == "http.response.body"
    )
    headers = {
        key.decode().lower(): value.decode()
        for key, value in start.get("headers", [])
    }
    return ASGIResponse(start["status"], headers, body_bytes)


class GatewayRouteTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.client = FakeRPCClient()
        self.app = create_app(rpc_client_factory=lambda: self.client)

    async def test_health_route_lives_under_api(self) -> None:
        response = await asgi_request(self.app, "GET", "/api/health")

        self.assertEqual(response.status, 200)
        self.assertEqual(
            response.json(),
            {
                "status": "ok",
                "daemon": "connected",
                "gateway": "0.1.0",
                "daemon_version": "0.1.0",
            },
        )

    async def test_sessions_route_uses_single_sessions_prefix(self) -> None:
        response = await asgi_request(self.app, "GET", "/api/sessions/?limit=5&offset=1")

        self.assertEqual(response.status, 200)
        self.assertEqual(response.json()["sessions"][0]["session_id"], "s1")
        self.assertEqual(
            self.client.calls[-1],
            ("session_list", {"limit": 5, "offset": 1}),
        )

    async def test_session_create_defaults_for_web(self) -> None:
        response = await asgi_request(
            self.app,
            "POST",
            "/api/sessions/",
            {"title": "New conversation"},
        )

        self.assertEqual(response.status, 200)
        self.assertEqual(response.json()["session"]["session_id"], "s-new")
        self.assertEqual(
            self.client.calls[-1],
            (
                "session_create",
                {
                    "session_id": None,
                    "title": "New conversation",
                    "channel": "web",
                    "user_id": "web_user",
                    "model": "default",
                },
            ),
        )

    async def test_session_message_route_streams_chunk_and_done(self) -> None:
        response = await asgi_request(
            self.app,
            "POST",
            "/api/sessions/s1/messages",
            {"message": "hi", "model": "default"},
        )

        self.assertEqual(response.status, 200)
        self.assertEqual(response.headers["content-type"].split(";")[0], "text/event-stream")
        self.assertIn("event: chunk", response.text)
        self.assertIn('"content": "hello "', response.text)
        self.assertIn('"content": "from daemon"', response.text)
        self.assertIn("event: done", response.text)
        self.assertEqual(self.client.calls[-1][0], "chat_stream")

    async def test_session_local_message_route_persists_ui_command_messages(self) -> None:
        payload = {"role": "assistant", "content": "已启动目标 Agent：**G-001**", "message_id": "m1"}

        response = await asgi_request(self.app, "POST", "/api/sessions/s1/messages/local", payload)

        self.assertEqual(response.status, 200)
        self.assertEqual(response.json()["message"]["id"], "m1")
        self.assertEqual(
            self.client.calls[-1],
            (
                "session_message_append",
                {
                    "session_id": "s1",
                    "role": "assistant",
                    "content": "已启动目标 Agent：**G-001**",
                    "message_id": "m1",
                    "tool_name": None,
                },
            ),
        )

    async def test_goals_and_skills_routes_are_mounted(self) -> None:
        goals = await asgi_request(self.app, "GET", "/api/goals/")
        skills = await asgi_request(self.app, "GET", "/api/skills/")

        self.assertEqual(goals.status, 200)
        self.assertEqual(goals.json(), {"goals": []})
        self.assertEqual(skills.status, 200)
        self.assertEqual(skills.json()["skills"][0]["id"], "writer")

    async def test_goal_agent_route_creates_and_starts_goal_without_restart_blocking(self) -> None:
        payload = {
            "title": "写一份计划",
            "goal_text": "写一份 Aegis 目标执行计划",
            "criteria": ["agent-complete: 目标 Agent 明确输出 GOAL_COMPLETED: true"],
        }

        response = await asgi_request(self.app, "POST", "/api/goals/agent", payload)

        self.assertEqual(response.status, 200)
        self.assertEqual(response.json()["ok"], True)
        self.assertEqual(response.json()["goal_id"], "G-001")
        self.assertEqual(
            self.client.calls[-2:],
            [
                ("goal_create", payload),
                ("goal_start", {"goal_id": "G-001", "reason": "goal_agent_command"}),
            ],
        )

    async def test_goal_check_and_eval_routes_forward_to_daemon(self) -> None:
        checked = await asgi_request(self.app, "POST", "/api/goals/G-001/check")
        evaluated = await asgi_request(self.app, "POST", "/api/goals/G-001/eval")

        self.assertEqual(checked.status, 200)
        self.assertEqual(checked.json()["goal"]["id"], "G-001")
        self.assertEqual(evaluated.status, 200)
        self.assertEqual(evaluated.json()["all_met"], True)
        self.assertEqual(
            self.client.calls[-2:],
            [
                ("goal_check", {"goal_id": "G-001"}),
                ("goal_eval", {"goal_id": "G-001"}),
            ],
        )

    async def test_capabilities_route_is_not_double_prefixed(self) -> None:
        response = await asgi_request(self.app, "POST", "/api/capabilities")

        self.assertEqual(response.status, 200)
        self.assertTrue(response.json()["streaming"])
        self.assertEqual(response.json()["skills"][0]["name"], "Writer")

    async def test_config_route_forwards_to_daemon_and_redacts_secret(self) -> None:
        response = await asgi_request(self.app, "GET", "/api/config")

        self.assertEqual(response.status, 200)
        self.assertEqual(response.json()["model"]["provider"], "minimax-cn")
        self.assertNotIn("api_key", response.json()["model"])
        self.assertIn("openrouter", response.json()["providers"])
        self.assertEqual(self.client.calls[-1], ("config_get", {}))

    async def test_models_route_uses_daemon_catalog(self) -> None:
        response = await asgi_request(self.app, "GET", "/api/models")

        self.assertEqual(response.status, 200)
        self.assertEqual(response.json()["current"]["default"], "MiniMax-M2.7-highspeed")
        self.assertEqual(response.json()["models"][1]["id"], "moonshotai/kimi-k2.6")
        self.assertEqual(self.client.calls[-1], ("models_list", {}))

    async def test_model_update_route_forwards_patch_payload(self) -> None:
        payload = {
            "default": "moonshotai/kimi-k2.6",
            "provider": "openrouter",
            "base_url": "https://openrouter.ai/api/v1/",
            "api_key_env": "OPENROUTER_API_KEY",
            "api_mode": "chat_completions",
            "max_tokens": 16000,
            "temperature": 0.2,
        }

        response = await asgi_request(self.app, "PATCH", "/api/model", payload)

        self.assertEqual(response.status, 200)
        self.assertEqual(response.json()["model"]["default"], "moonshotai/kimi-k2.6")
        self.assertEqual(self.client.calls[-1], ("model_update", payload))

    async def test_model_test_route_forwards_optional_override(self) -> None:
        payload = {
            "default": "moonshotai/kimi-k2.6",
            "provider": "openrouter",
            "base_url": "https://openrouter.ai/api/v1",
        }

        response = await asgi_request(self.app, "POST", "/api/model/test", payload)

        self.assertEqual(response.status, 200)
        self.assertEqual(response.json()["ok"], True)
        self.assertEqual(response.json()["model"], "moonshotai/kimi-k2.6")
        self.assertEqual(self.client.calls[-1], ("model_test", payload))

    async def test_model_alias_switch_provider_tools_terminal_and_commands_routes(self) -> None:
        aliases = await asgi_request(self.app, "GET", "/api/model/aliases")
        switched = await asgi_request(self.app, "POST", "/api/model/switch", {"model": "gpt", "provider": "openai"})
        provider = await asgi_request(self.app, "POST", "/api/provider/test", {"provider": "openai", "base_url": "https://api.openai.com/v1"})
        tools = await asgi_request(self.app, "GET", "/api/tools")
        tool_call = await asgi_request(self.app, "POST", "/api/tools/terminal/call", {"arguments": {"command": "printf ok"}})
        backends = await asgi_request(self.app, "GET", "/api/terminal/backends")
        run = await asgi_request(self.app, "POST", "/api/terminal/run", {"command": "printf ok", "backend": "local", "timeout": 3})
        commands = await asgi_request(self.app, "GET", "/api/commands")
        parsed = await asgi_request(self.app, "POST", "/api/commands/parse", {"input": "/goal agent 写 README"})

        self.assertEqual(aliases.status, 200)
        self.assertIn("gpt", aliases.json()["aliases"])
        self.assertEqual(switched.json()["model"]["default"], "gpt")
        self.assertEqual(provider.json()["provider"], "openai")
        self.assertEqual(tools.json()["tools"][0]["name"], "terminal")
        self.assertEqual(tool_call.json()["tool"], "terminal")
        self.assertEqual(backends.json()["backends"]["local"]["status"], "ready")
        self.assertEqual(run.json()["stdout"], "ok")
        self.assertEqual(commands.json()["commands"][0]["name"], "goal agent")
        self.assertEqual(parsed.json()["command"], "goal agent")

    async def test_channels_route_forwards_to_daemon(self) -> None:
        response = await asgi_request(self.app, "GET", "/api/channels")

        self.assertEqual(response.status, 200)
        self.assertEqual(response.json()["channels"][0]["id"], "telegram")
        self.assertEqual(response.json()["channels"][0]["directory"][0]["name"], "Home")
        self.assertEqual(self.client.calls[-1], ("channels_list", {}))

    async def test_channel_update_route_injects_channel_id(self) -> None:
        payload = {
            "enabled": True,
            "token_env": "TELEGRAM_BOT_TOKEN",
            "home_channel": "123456",
            "home_channel_name": "Old Xing DM",
            "pairing_enabled": True,
            "policy": "pairing",
            "settings": {"require_mention": False},
        }

        response = await asgi_request(self.app, "PATCH", "/api/channels/telegram", payload)

        self.assertEqual(response.status, 200)
        self.assertEqual(response.json()["channel"]["id"], "telegram")
        self.assertEqual(self.client.calls[-1], ("channel_update", {"id": "telegram", **payload}))

    async def test_channel_test_route_forwards_channel_id(self) -> None:
        response = await asgi_request(self.app, "POST", "/api/channels/telegram/test")

        self.assertEqual(response.status, 200)
        self.assertEqual(response.json()["status"], "configured")
        self.assertEqual(self.client.calls[-1], ("channel_test", {"id": "telegram"}))

    async def test_pairing_create_route_forwards_channel_id(self) -> None:
        payload = {"user_id": "u1", "user_name": "Old Xing"}

        response = await asgi_request(self.app, "POST", "/api/channels/telegram/pairing", payload)

        self.assertEqual(response.status, 200)
        self.assertEqual(response.json()["code"], "ABCDEFGH")
        self.assertEqual(self.client.calls[-1], ("pairing_create", {"platform": "telegram", **payload}))

    async def test_pairing_approve_route_forwards_payload(self) -> None:
        payload = {"platform": "telegram", "code": "ABCDEFGH"}

        response = await asgi_request(self.app, "POST", "/api/pairing/approve", payload)

        self.assertEqual(response.status, 200)
        self.assertEqual(response.json()["approved"]["user_id"], "u1")
        self.assertEqual(self.client.calls[-1], ("pairing_approve", payload))

    async def test_pairing_list_route_allows_platform_filter(self) -> None:
        response = await asgi_request(self.app, "GET", "/api/pairing?platform=telegram")

        self.assertEqual(response.status, 200)
        self.assertEqual(response.json()["pending"][0]["platform"], "telegram")
        self.assertEqual(self.client.calls[-1], ("pairing_list", {"platform": "telegram"}))
