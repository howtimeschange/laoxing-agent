from __future__ import annotations

import asyncio
import json
import tempfile
import unittest
from pathlib import Path
from typing import Any

from aegis_gateway.rpc_client import AegisRPCClient, AegisRPCError


class UnixJSONRPCServer:
    def __init__(self, responses: list[dict[str, Any]] | None = None):
        self.responses = responses or []
        self.requests: list[dict[str, Any]] = []
        self.connections = 0
        self._tmp = tempfile.TemporaryDirectory()
        self.socket_path = Path(self._tmp.name) / "aegis.sock"
        self.server: asyncio.AbstractServer | None = None

    async def __aenter__(self) -> "UnixJSONRPCServer":
        self.server = await asyncio.start_unix_server(
            self._handle_client,
            path=str(self.socket_path),
        )
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        if self.server:
            self.server.close()
            await self.server.wait_closed()
        self._tmp.cleanup()

    async def _handle_client(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
    ) -> None:
        self.connections += 1
        try:
            while line := await reader.readline():
                request = json.loads(line.decode())
                self.requests.append(request)
                response = self._next_response(request)
                if response is None:
                    break
                if "__responses__" in response:
                    for item in response["__responses__"]:
                        writer.write((json.dumps(item) + "\n").encode())
                        await writer.drain()
                    continue
                writer.write((json.dumps(response) + "\n").encode())
                await writer.drain()
        finally:
            writer.close()
            await writer.wait_closed()

    def _next_response(self, request: dict[str, Any]) -> dict[str, Any] | None:
        if self.responses:
            response = self.responses.pop(0)
            if response.get("__close__"):
                return None
            if "id" not in response:
                response = {**response, "id": request["id"]}
            return response
        return {
            "jsonrpc": "2.0",
            "id": request["id"],
            "result": {"method": request["method"], "params": request["params"]},
        }


class AegisRPCClientTests(unittest.IsolatedAsyncioTestCase):
    async def test_sends_json_rpc_request_and_returns_result(self) -> None:
        async with UnixJSONRPCServer() as server:
            client = AegisRPCClient(server.socket_path, timeout=1)
            result = await client.call("ping", {"hello": "world"})
            await client.close()

        self.assertEqual(result, {"method": "ping", "params": {"hello": "world"}})
        self.assertEqual(server.requests[0]["jsonrpc"], "2.0")
        self.assertEqual(server.requests[0]["method"], "ping")
        self.assertEqual(server.requests[0]["params"], {"hello": "world"})
        self.assertIsInstance(server.requests[0]["id"], int)

    async def test_raises_rpc_error_from_daemon(self) -> None:
        async with UnixJSONRPCServer(
            responses=[
                {
                    "jsonrpc": "2.0",
                    "error": {
                        "code": -32602,
                        "message": "Invalid params",
                        "data": {"field": "message"},
                    },
                }
            ]
        ) as server:
            client = AegisRPCClient(server.socket_path, timeout=1)
            with self.assertRaises(AegisRPCError) as caught:
                await client.call("chat", {})
            await client.close()

        self.assertEqual(caught.exception.code, -32602)
        self.assertEqual(caught.exception.message, "Invalid params")
        self.assertEqual(caught.exception.data, {"field": "message"})

    async def test_reconnects_after_daemon_closes_connection(self) -> None:
        async with UnixJSONRPCServer(
            responses=[
                {"__close__": True},
                {"jsonrpc": "2.0", "result": {"status": "ok"}},
            ]
        ) as server:
            client = AegisRPCClient(server.socket_path, timeout=1)
            with self.assertRaises(ConnectionError):
                await client.call("first")

            result = await client.call("second")
            await client.close()

        self.assertEqual(result, {"status": "ok"})
        self.assertEqual([r["method"] for r in server.requests], ["first", "second"])
        self.assertEqual(server.connections, 2)

    async def test_serializes_concurrent_calls_on_single_connection(self) -> None:
        async with UnixJSONRPCServer() as server:
            client = AegisRPCClient(server.socket_path, timeout=1)
            results = await asyncio.gather(
                client.call("one", {"n": 1}),
                client.call("two", {"n": 2}),
                client.call("three", {"n": 3}),
            )
            await client.close()

        self.assertEqual(
            results,
            [
                {"method": "one", "params": {"n": 1}},
                {"method": "two", "params": {"n": 2}},
                {"method": "three", "params": {"n": 3}},
            ],
        )
        self.assertEqual(len({request["id"] for request in server.requests}), 3)
        self.assertEqual(server.connections, 1)

    async def test_convenience_methods_cover_daemon_contract(self) -> None:
        async with UnixJSONRPCServer() as server:
            client = AegisRPCClient(server.socket_path, timeout=1)
            await client.memory_list(limit=7, category="profile")
            await client.memory_delete("user.name")
            await client.heartbeat_status()
            await client.goal_check("G-001")
            await client.goal_eval("G-001")
            await client.model_aliases_list()
            await client.model_switch("gpt", provider="openai")
            await client.tools_list()
            await client.terminal_backends()
            await client.commands_list()
            await client.command_parse("/goal agent 写 README")
            await client.close()

        self.assertEqual(
            [(request["method"], request["params"]) for request in server.requests],
            [
                ("memory_list", {"limit": 7, "category": "profile"}),
                ("memory_delete", {"memory_id": "user.name"}),
                ("heartbeat_status", {}),
                ("goal_check", {"goal_id": "G-001"}),
                ("goal_eval", {"goal_id": "G-001"}),
                ("model_aliases_list", {}),
                ("model_switch", {"model": "gpt", "provider": "openai"}),
                ("tools_list", {}),
                ("terminal_backends", {}),
                ("commands_list", {}),
                ("command_parse", {"input": "/goal agent 写 README"}),
            ],
        )

    async def test_session_stream_yields_chat_stream_notifications(self) -> None:
        async with UnixJSONRPCServer(
            responses=[
                {
                    "__responses__": [
                        {
                            "jsonrpc": "2.0",
                            "method": "chat_stream_event",
                            "params": {
                                "type": "chunk",
                                "content": "hello ",
                                "session_id": "s1",
                            },
                        },
                        {
                            "jsonrpc": "2.0",
                            "method": "chat_stream_event",
                            "params": {
                                "type": "chunk",
                                "content": "stream",
                                "session_id": "s1",
                            },
                        },
                        {
                            "jsonrpc": "2.0",
                            "method": "chat_stream_event",
                            "params": {"type": "done", "session_id": "s1"},
                        },
                    ]
                }
            ]
        ) as server:
            client = AegisRPCClient(server.socket_path, timeout=1)
            events = [
                event
                async for event in client.session_stream(
                    message="hi",
                    session_id="s1",
                    channel="web",
                    user_id="web_user",
                    model="default",
                )
            ]
            await client.close()

        self.assertEqual(
            server.requests[0]["method"],
            "chat_stream",
        )
        self.assertEqual(
            server.requests[0]["params"],
            {
                "message": "hi",
                "session_id": "s1",
                "channel": "web",
                "user_id": "web_user",
                "model": "default",
            },
        )
        self.assertEqual(
            events,
            [
                {"type": "chunk", "content": "hello ", "session_id": "s1"},
                {"type": "chunk", "content": "stream", "session_id": "s1"},
                {"type": "done", "session_id": "s1"},
            ],
        )

    async def test_session_stream_drains_done_after_error_event(self) -> None:
        async with UnixJSONRPCServer(
            responses=[
                {
                    "__responses__": [
                        {
                            "jsonrpc": "2.0",
                            "method": "chat_stream_event",
                            "params": {
                                "type": "error",
                                "error": "boom",
                                "session_id": "s1",
                            },
                        },
                        {
                            "jsonrpc": "2.0",
                            "method": "chat_stream_event",
                            "params": {"type": "done", "session_id": "s1"},
                        },
                    ]
                },
                {"jsonrpc": "2.0", "result": {"status": "ok"}},
            ]
        ) as server:
            client = AegisRPCClient(server.socket_path, timeout=1)
            events = [
                event
                async for event in client.session_stream(
                    message="hi",
                    session_id="s1",
                    channel="web",
                    user_id="web_user",
                    model="default",
                )
            ]
            result = await client.call("ping")
            await client.close()

        self.assertEqual(
            events,
            [
                {"type": "error", "error": "boom", "session_id": "s1"},
                {"type": "done", "session_id": "s1"},
            ],
        )
        self.assertEqual(result, {"status": "ok"})
