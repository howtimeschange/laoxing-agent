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
