from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from typing import Any

from aegis.config import AegisConfig, ChannelConfig, ModelConfig
from aegis.channel_directory import ChannelDirectory
from aegis.memory.db import Database
from aegis.goal_mode.master import GoalMaster
from aegis.pairing import PairingStore
from aegis.runtime.agent import AegisAgent
from aegis.rpc.server import AegisRPCServer


class StaticAgent:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []
        self.config: Any = None

    async def chat(
        self,
        session_id: str,
        message: str,
        model_override: str | None = None,
    ):
        self.calls.append(
            {
                "session_id": session_id,
                "message": message,
                "model_override": model_override,
            }
        )
        yield "reply "
        yield f"for {session_id} on {model_override}"

    def interrupt(self, session_id: str) -> None:
        return None


class StaticGoalMaster:
    def __init__(self) -> None:
        self.stopped: list[str] = []
        self.evaluated: list[str] = []

    async def run_goal(self, goal_id: str) -> dict[str, Any]:
        return {"goal_id": goal_id, "status": "active"}

    async def check_goal(self, goal_id: str) -> dict[str, Any]:
        return {"goal_id": goal_id, "status": "active"}

    async def stop_goal(self, goal_id: str) -> dict[str, Any]:
        self.stopped.append(goal_id)
        return {"success": True, "goal_id": goal_id, "status": "stopped"}

    async def evaluate_goal(self, goal_id: str) -> dict[str, Any]:
        self.evaluated.append(goal_id)
        return {
            "goal_id": goal_id,
            "status": "active",
            "criteria_results": {"build: npm run build": "pass"},
            "all_met": True,
        }


class MemoryWriter:
    def __init__(self) -> None:
        self.data = b""

    def write(self, data: bytes) -> None:
        self.data += data

    async def drain(self) -> None:
        return None


class DaemonContractTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Database(Path(self.tmp.name) / "aegis.db")
        await self.db.initialize()
        self.server = AegisRPCServer(
            self.db,
            Path(self.tmp.name) / "aegis.sock",
            agent=StaticAgent(),
        )
        self.server.goal_master = StaticGoalMaster()
        self.config_path = Path(self.tmp.name) / "config.yaml"
        self.server.config_path = self.config_path
        self.server.aegis_home = Path(self.tmp.name)
        self.server.channel_directory = ChannelDirectory(Path(self.tmp.name) / "channel_directory.json")
        self.server.pairing_store = PairingStore(Path(self.tmp.name) / "pairing")

    async def asyncTearDown(self) -> None:
        await self.db.close()
        self.tmp.cleanup()

    async def test_database_create_session_accepts_and_returns_title(self) -> None:
        session = await self.db.create_session(
            session_id="s1",
            channel="web",
            user_id="web_user",
            model="default",
            title="New conversation",
        )

        fetched = await self.db.get_session("s1")
        self.assertEqual(session.title, "New conversation")
        self.assertIsNotNone(fetched)
        self.assertEqual(fetched.title, "New conversation")

    async def test_session_create_response_contains_id_session_id_and_title(self) -> None:
        result = await self.server._rpc_session_create(
            {
                "session_id": "s1",
                "title": "New conversation",
                "channel": "web",
                "user_id": "web_user",
                "model": "default",
            }
        )

        self.assertEqual(
            result["session"],
            {
                "id": "s1",
                "session_id": "s1",
                "title": "New conversation",
                "channel": "web",
                "user_id": "web_user",
                "created_at": result["session"]["created_at"],
                "updated_at": result["session"]["updated_at"],
                "model": "default",
            },
        )

    async def test_session_list_and_get_use_frontend_compatible_shape(self) -> None:
        await self.server._rpc_session_create(
            {
                "session_id": "s1",
                "title": "First",
                "channel": "web",
                "user_id": "web_user",
                "model": "default",
            }
        )
        await self.db.add_message("m1", "s1", "user", "hello")

        listed = await self.server._rpc_session_list({"limit": 10, "offset": 0})
        detailed = await self.server._rpc_session_get({"session_id": "s1"})

        self.assertEqual(listed["sessions"][0]["id"], "s1")
        self.assertEqual(listed["sessions"][0]["session_id"], "s1")
        self.assertEqual(listed["sessions"][0]["title"], "First")
        self.assertEqual(detailed["session"]["session_id"], "s1")
        self.assertEqual(detailed["session"]["title"], "First")
        self.assertEqual(detailed["messages"][0]["id"], "m1")

    async def test_session_message_append_persists_local_ui_messages(self) -> None:
        await self.server._rpc_session_create(
            {
                "session_id": "s-local",
                "title": "Local command",
                "channel": "web",
                "user_id": "web_user",
                "model": "default",
            }
        )

        result = await self.server._rpc_session_message_append(
            {
                "session_id": "s-local",
                "message_id": "m-local",
                "role": "assistant",
                "content": "已启动目标 Agent：**G-001**",
            }
        )
        detailed = await self.server._rpc_session_get({"session_id": "s-local"})

        self.assertEqual(result["message"]["id"], "m-local")
        self.assertEqual(detailed["messages"][0]["content"], "已启动目标 Agent：**G-001**")

    async def test_chat_auto_creates_session_with_compatible_shape(self) -> None:
        result = await self.server._rpc_chat(
            {
                "message": "hello",
                "session_id": "s-chat",
                "channel": "web",
                "user_id": "web_user",
                "model": "default",
            }
        )
        session = await self.db.get_session("s-chat")

        self.assertEqual(result["session_id"], "s-chat")
        self.assertEqual(result["response"], "reply for s-chat on default")
        self.assertIsNotNone(session)
        self.assertEqual(
            self.server.agent.calls[-1],
            {
                "session_id": "s-chat",
                "message": "hello",
                "model_override": "default",
            },
        )

    async def test_chat_stream_emits_json_rpc_notifications_without_final_response(self) -> None:
        writer = MemoryWriter()
        self.server._writer = writer

        response = await self.server._dispatch(
            {
                "jsonrpc": "2.0",
                "id": 99,
                "method": "chat_stream",
                "params": {
                    "message": "hello",
                    "session_id": "s-stream",
                    "channel": "web",
                    "user_id": "web_user",
                    "model": "default",
                },
            }
        )

        lines = [line for line in writer.data.decode().splitlines() if line.strip()]
        events = [__import__("json").loads(line) for line in lines]

        self.assertIsNone(response)
        self.assertEqual(events[0]["method"], "chat_stream_event")
        self.assertEqual(events[0]["params"]["type"], "chunk")
        self.assertEqual(events[0]["params"]["content"], "reply ")
        self.assertEqual(events[1]["params"]["content"], "for s-stream on default")
        self.assertEqual(events[-1]["params"]["type"], "done")
        self.assertEqual(events[-1]["params"]["session_id"], "s-stream")

    async def test_memory_list_and_delete_rpc_methods(self) -> None:
        await self.db.memory_write("user.name", "Old Xing", source="user")

        listed = await self.server._rpc_memory_list({"limit": 10})
        deleted = await self.server._rpc_memory_delete({"memory_id": "user.name"})
        listed_after_delete = await self.server._rpc_memory_list({"limit": 10})

        self.assertEqual(listed["memory"][0]["key"], "user.name")
        self.assertEqual(listed["memory"][0]["value"], "Old Xing")
        self.assertEqual(deleted, {"ok": True, "memory_id": "user.name"})
        self.assertEqual(listed_after_delete, {"memory": []})

    async def test_heartbeat_status_rpc_method(self) -> None:
        result = await self.server._rpc_heartbeat_status({})

        self.assertEqual(result["status"], "ok")
        self.assertIn("checked_at", result)

    async def test_goal_stop_delegates_to_goal_master(self) -> None:
        await self.db.goal_create(
            goal_id="G-001",
            title="Stop me",
            goal_text="Stop this goal",
            criteria=[],
        )

        result = await self.server._rpc_goal_stop(
            {"goal_id": "G-001", "reason": "user_stopped"}
        )

        self.assertEqual(result, {"goal_id": "G-001", "status": "stopped"})
        self.assertEqual(self.server.goal_master.stopped, ["G-001"])

    async def test_goal_eval_delegates_to_goal_master(self) -> None:
        result = await self.server._rpc_goal_eval({"goal_id": "G-001"})

        self.assertEqual(
            result,
            {
                "goal_id": "G-001",
                "status": "active",
                "criteria_results": {"build: npm run build": "pass"},
                "all_met": True,
            },
        )
        self.assertEqual(self.server.goal_master.evaluated, ["G-001"])

    async def test_goal_master_does_not_treat_unknown_criteria_as_met(self) -> None:
        goal = await self.db.goal_create(
            goal_id="G-001",
            title="Needs review",
            goal_text="Do something that needs human review",
            criteria=["human-review: approve manually"],
        )
        master = GoalMaster(self.db, self.server.config, self.server.agent)

        result = await master._evaluate_criteria(goal)

        self.assertEqual(
            result,
            {
                "all_met": False,
                "criteria_results": {"human-review: approve manually": "unknown"},
            },
        )

    async def test_goal_master_agent_completion_requires_marker(self) -> None:
        criterion = "agent-complete: 目标 Agent 明确输出 GOAL_COMPLETED: true"
        goal = await self.db.goal_create(
            goal_id="G-agent",
            title="Agent completion",
            goal_text="Do something until done",
            criteria=[criterion],
        )
        master = GoalMaster(self.db, self.server.config, self.server.agent)

        pending = await master._evaluate_criteria(goal)

        self.assertEqual(
            pending,
            {
                "all_met": False,
                "criteria_results": {criterion: "pending"},
            },
        )

        await self.db.goal_checkpoint_save(
            goal_id="G-agent",
            version="v0001",
            checkpoint_name="cp-done",
            state={"response": "已完成\nGOAL_COMPLETED: true", "goal_completed": True},
        )

        completed = await master._evaluate_criteria(goal)

        self.assertEqual(
            completed,
            {
                "all_met": True,
                "criteria_results": {criterion: "pass"},
            },
        )

    async def test_goal_master_test_and_build_criteria_use_configured_workspace(self) -> None:
        workspace = Path(self.tmp.name) / "workspace"
        goal_dir = workspace / "goals" / "G-build"
        (goal_dir / "tests_v0001").mkdir(parents=True)
        (goal_dir / "code_v0001").mkdir(parents=True)
        goal = await self.db.goal_create(
            goal_id="G-build",
            title="Build",
            goal_text="Verify commands",
            criteria=["test: sh pass.sh", "build: sh build.sh"],
        )
        (goal_dir / "tests_v0001" / "pass.sh").write_text("exit 0\n")
        (goal_dir / "code_v0001" / "build.sh").write_text("exit 0\n")
        master = GoalMaster(self.db, AegisConfig(workspace_dir=workspace), self.server.agent)

        result = await master._evaluate_criteria(goal)

        self.assertEqual(result["all_met"], True)
        self.assertEqual(result["criteria_results"]["test: sh pass.sh"], "pass")
        self.assertEqual(result["criteria_results"]["build: sh build.sh"], "pass")

    async def test_goal_master_start_goal_preserves_immediate_stop_signal(self) -> None:
        await self.db.goal_create(
            goal_id="G-stop-race",
            title="Stop race",
            goal_text="Do not run",
            criteria=["agent-complete: done"],
        )
        master = GoalMaster(self.db, self.server.config, self.server.agent)

        async def fake_run(goal_id: str):
            await master._stop_events[goal_id].wait()
            return {"success": False, "goal_id": goal_id, "status": "stopped"}

        master.run_goal = fake_run
        result = await master.start_goal("G-stop-race")
        stop_result = await master.stop_goal("G-stop-race")

        self.assertEqual(result["status"], "started")
        self.assertEqual(stop_result["status"], "stopping")
        await master._running_goals["G-stop-race"]

    async def test_agent_llm_error_logging_does_not_mask_response_error(self) -> None:
        agent = AegisAgent(self.db)

        async def fake_stream(model, messages):
            if False:
                yield ""
            yield "Error: LLM API returned 401"

        agent._call_llm_stream = fake_stream
        chunks = [
            chunk
            async for chunk in agent.chat(
                session_id="s-agent",
                message="hello",
                model_override="default",
            )
        ]

        self.assertEqual(chunks, ["Error: LLM API returned 401"])

    async def test_agent_context_tools_take_precedence_over_global_stub_registry(self) -> None:
        agent = AegisAgent(self.db)

        saved = await agent._execute_tool("memory_save", {"content": "Aegis remembers tools", "target": "agent.tools"})
        searched = await agent._execute_tool("memory_search", {"query": "tools"})
        todos = await agent._execute_tool(
            "todo_write",
            {"todos": [{"id": "1", "content": "Verify tool context", "done": False}]},
        )
        await self.db.create_session("s-agent", "web", "web_user", "default")
        await self.db.add_message("msg-search", "s-agent", "user", "needle from old session")
        session_hit = await agent._execute_tool("session_search", {"query": "needle"})
        created_skill = await agent._execute_tool(
            "skill_manage",
            {
                "action": "create",
                "skill_id": "writer",
                "name": "Writer",
                "description": "Draft docs",
                "content": "# Writer\nDraft concise docs.",
            },
        )
        viewed_skill = await agent._execute_tool("skill_view", {"skill_id": "writer"})

        self.assertIn("Saved to memory", saved)
        self.assertIn("agent.tools", searched)
        self.assertIn("Updated todo list", todos)
        self.assertIn("needle from old session", session_hit)
        self.assertIn("Skill create", created_skill)
        self.assertIn("Draft concise docs", viewed_skill)

    async def test_agent_llm_request_wraps_tools_as_openai_functions(self) -> None:
        captured: dict[str, Any] = {}

        class EmptyContent:
            def __aiter__(self):
                return self

            async def __anext__(self):
                raise StopAsyncIteration

        class FakeResponse:
            status = 200
            content = EmptyContent()

            async def __aenter__(self):
                return self

            async def __aexit__(self, exc_type, exc, tb):
                return None

            async def text(self) -> str:
                return ""

        class FakeSession:
            def __init__(self, *args, **kwargs):
                return None

            async def __aenter__(self):
                return self

            async def __aexit__(self, exc_type, exc, tb):
                return None

            def post(self, url, headers, json):
                captured["payload"] = json
                return FakeResponse()

        import aegis.runtime.agent as agent_module

        original_session = agent_module.aiohttp.ClientSession
        agent_module.aiohttp.ClientSession = FakeSession
        try:
            agent = AegisAgent(self.db)
            chunks = [
                chunk
                async for chunk in agent._call_llm_stream(
                    "MiniMax-M2.7-highspeed",
                    [{"role": "user", "content": "hello"}],
                )
            ]
        finally:
            agent_module.aiohttp.ClientSession = original_session

        self.assertEqual(chunks, [])
        self.assertEqual(captured["payload"]["tools"][0]["type"], "function")
        self.assertEqual(captured["payload"]["tools"][0]["function"]["name"], "terminal")
        self.assertIn("parameters", captured["payload"]["tools"][0]["function"])

    async def test_aegis_config_round_trips_model_center_fields(self) -> None:
        config = AegisConfig(
            model=ModelConfig(
                default="moonshotai/kimi-k2.6",
                provider="openrouter",
                base_url="https://openrouter.ai/api/v1",
                api_key_env="OPENROUTER_API_KEY",
                api_mode="chat_completions",
                max_tokens=12000,
                temperature=0.2,
            )
        )
        config.save_to_file(self.config_path)

        loaded = AegisConfig.load_from_file(self.config_path)

        self.assertEqual(loaded.model.default, "moonshotai/kimi-k2.6")
        self.assertEqual(loaded.model.model, "moonshotai/kimi-k2.6")
        self.assertEqual(loaded.model.provider, "openrouter")
        self.assertEqual(loaded.model.api_key_env, "OPENROUTER_API_KEY")
        self.assertEqual(loaded.model.api_mode, "chat_completions")
        self.assertNotIn("api_key", loaded.model.to_public_dict())

    async def test_aegis_config_round_trips_channel_center_fields(self) -> None:
        config = AegisConfig(
            channels={
                "telegram": ChannelConfig(
                    id="telegram",
                    enabled=True,
                    token_env="TELEGRAM_BOT_TOKEN",
                    home_channel="123456",
                    pairing_enabled=True,
                    policy="pairing",
                )
            }
        )
        config.save_to_file(self.config_path)

        loaded = AegisConfig.load_from_file(self.config_path)

        self.assertEqual(loaded.channels["telegram"].id, "telegram")
        self.assertEqual(loaded.channels["telegram"].home_channel, "123456")
        self.assertEqual(loaded.channels["telegram"].policy, "pairing")
        self.assertEqual(loaded.channels["telegram"].to_public_dict()["configured"], False)

    async def test_config_get_redacts_secret_and_lists_providers(self) -> None:
        self.server.config.model.api_key = "secret-value"
        self.server.config.model.api_key_env = "MINIMAX_API_KEY"

        result = await self.server._rpc_config_get({})

        self.assertEqual(result["model"]["api_key_set"], True)
        self.assertEqual(result["model"]["api_key_env"], "MINIMAX_API_KEY")
        self.assertNotIn("api_key", result["model"])
        self.assertIn("minimax-cn", result["providers"])
        self.assertIn("openrouter", result["providers"])

    async def test_model_update_persists_and_reconfigures_agent(self) -> None:
        result = await self.server._rpc_model_update(
            {
                "default": "anthropic/claude-sonnet-4.6",
                "provider": "openrouter",
                "base_url": "https://openrouter.ai/api/v1/",
                "api_key_env": "OPENROUTER_API_KEY",
                "api_mode": "chat_completions",
                "max_tokens": 16000,
                "temperature": 0.1,
            }
        )

        loaded = AegisConfig.load_from_file(self.config_path)
        self.assertEqual(result["model"]["default"], "anthropic/claude-sonnet-4.6")
        self.assertEqual(loaded.model.provider, "openrouter")
        self.assertEqual(loaded.model.base_url, "https://openrouter.ai/api/v1")
        self.assertEqual(loaded.model.api_key_env, "OPENROUTER_API_KEY")
        self.assertEqual(self.server.agent.config.llm.api_base, "https://openrouter.ai/api/v1")
        self.assertEqual(self.server.agent.config.llm.default_model, "anthropic/claude-sonnet-4.6")

    async def test_model_update_preserves_endpoint_when_provider_is_unchanged(self) -> None:
        self.server.config.model.default = "old-model"
        self.server.config.model.provider = "openrouter"
        self.server.config.model.base_url = "https://proxy.local/v1"
        self.server.config.model.api_key_env = "PROXY_API_KEY"
        self.server.config.model.api_mode = "chat_completions"

        result = await self.server._rpc_model_update({"default": "new-model"})

        self.assertEqual(result["model"]["default"], "new-model")
        self.assertEqual(result["model"]["base_url"], "https://proxy.local/v1")
        self.assertEqual(result["model"]["api_key_env"], "PROXY_API_KEY")

    async def test_models_list_contains_current_and_curated_models(self) -> None:
        self.server.config.model.default = "MiniMax-M2.7-highspeed"
        self.server.config.model.provider = "minimax-cn"

        result = await self.server._rpc_models_list({})

        self.assertEqual(result["current"]["default"], "MiniMax-M2.7-highspeed")
        self.assertTrue(any(m["id"] == "MiniMax-M2.7-highspeed" for m in result["models"]))
        self.assertTrue(any(m["provider"] == "openrouter" for m in result["models"]))
        self.assertIn("minimax", result["aliases"])

    async def test_model_alias_switch_tools_terminal_and_commands_rpc_methods(self) -> None:
        switched = await self.server._rpc_model_switch({"model": "gpt"})
        aliases = await self.server._rpc_model_aliases_list({})
        tools = await self.server._rpc_tools_list({})
        terminal_backends = await self.server._rpc_terminal_backends({})
        terminal_result = await self.server._rpc_terminal_run(
            {"command": "printf rpc", "backend": "local", "workdir": self.tmp.name}
        )
        parsed = await self.server._rpc_command_parse({"input": "/goal agent 写 README"})

        self.assertEqual(switched["model"]["default"], "gpt")
        self.assertIn("gpt", aliases["aliases"])
        self.assertGreaterEqual(len(tools["tools"]), 70)
        self.assertIn("terminal", tools["toolsets"])
        self.assertEqual(terminal_backends["backends"]["local"]["status"], "ready")
        self.assertEqual(terminal_result["stdout"], "rpc")
        self.assertEqual(parsed["command"], "goal agent")
        self.assertEqual(parsed["args"]["goal_text"], "写 README")

    async def test_model_test_uses_config_or_override_without_exposing_secret(self) -> None:
        async def fake_tester(model_config):
            return {
                "ok": True,
                "status": "ok",
                "latency_ms": 12,
                "model": model_config.default,
                "provider": model_config.provider,
                "base_url": model_config.base_url,
            }

        self.server.model_tester = fake_tester
        result = await self.server._rpc_model_test(
            {
                "default": "moonshotai/kimi-k2.6",
                "provider": "openrouter",
                "base_url": "https://openrouter.ai/api/v1",
                "api_key": "not-returned",
            }
        )

        self.assertEqual(result["ok"], True)
        self.assertEqual(result["model"], "moonshotai/kimi-k2.6")
        self.assertNotIn("api_key", result)

    async def test_channels_list_returns_registry_config_directory_and_pairing(self) -> None:
        self.server.config.channels["telegram"] = ChannelConfig(
            id="telegram",
            enabled=True,
            token_env="TELEGRAM_BOT_TOKEN",
            home_channel="123456",
            pairing_enabled=True,
            policy="pairing",
        )
        self.server.channel_directory.record(
            platform="telegram",
            channel_id="123456",
            name="Home",
            channel_type="dm",
        )
        code = self.server.pairing_store.create_request(
            platform="telegram",
            user_id="u1",
            user_name="Old Xing",
        )["code"]

        result = await self.server._rpc_channels_list({})

        telegram = next(channel for channel in result["channels"] if channel["id"] == "telegram")
        self.assertEqual(telegram["enabled"], True)
        self.assertEqual(telegram["home_channel"], "123456")
        self.assertEqual(telegram["directory"][0]["name"], "Home")
        self.assertEqual(result["pairing"]["pending"][0]["code"], code)

    async def test_channel_update_persists_config_and_home_directory_entry(self) -> None:
        result = await self.server._rpc_channel_update(
            {
                "id": "telegram",
                "enabled": True,
                "token_env": "TELEGRAM_BOT_TOKEN",
                "home_channel": "123456",
                "home_channel_name": "Old Xing DM",
                "pairing_enabled": True,
                "policy": "pairing",
                "settings": {"require_mention": False},
            }
        )

        loaded = AegisConfig.load_from_file(self.config_path)
        listed = await self.server._rpc_channels_list({})
        telegram = next(channel for channel in listed["channels"] if channel["id"] == "telegram")

        self.assertEqual(result["channel"]["enabled"], True)
        self.assertEqual(loaded.channels["telegram"].home_channel, "123456")
        self.assertEqual(telegram["directory"][0]["id"], "123456")
        self.assertEqual(telegram["settings"], {"require_mention": False})

    async def test_channel_test_reports_missing_token_or_configured_stub(self) -> None:
        missing = await self.server._rpc_channel_test({"id": "telegram"})
        self.server.config.channels["telegram"] = ChannelConfig(
            id="telegram",
            enabled=True,
            token_env="PATH",
            home_channel="123456",
        )
        configured = await self.server._rpc_channel_test({"id": "telegram"})

        self.assertEqual(missing["ok"], False)
        self.assertEqual(missing["status"], "missing_token")
        self.assertEqual(configured["ok"], True)
        self.assertEqual(configured["status"], "configured")

    async def test_pairing_create_approve_and_list(self) -> None:
        created = await self.server._rpc_pairing_create(
            {
                "platform": "telegram",
                "user_id": "u1",
                "user_name": "Old Xing",
            }
        )
        listed_pending = await self.server._rpc_pairing_list({})
        approved = await self.server._rpc_pairing_approve(
            {
                "platform": "telegram",
                "code": created["code"],
            }
        )
        listed_after = await self.server._rpc_pairing_list({})

        self.assertEqual(len(created["code"]), 8)
        self.assertEqual(listed_pending["pending"][0]["user_id"], "u1")
        self.assertEqual(approved["approved"]["user_id"], "u1")
        self.assertEqual(listed_after["pending"], [])
        self.assertEqual(listed_after["approved"][0]["user_id"], "u1")
