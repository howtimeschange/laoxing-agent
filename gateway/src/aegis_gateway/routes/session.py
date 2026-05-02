"""
Session Routes — conversation sessions management.

GET /           → list sessions
POST /          → create session
GET /{session_id} → get session details
DELETE /{session_id} → delete session
POST /{session_id}/messages → send message (streaming SSE)
"""

from __future__ import annotations

import asyncio
import json
from typing import AsyncGenerator

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse

from ..models import (
    ChatMessageRequest,
    SessionCreateRequest,
    SessionDetailResponse,
    SessionListResponse,
)
from ..rpc_client import AegisRPCClient, AegisRPCError

router = APIRouter(prefix="/sessions", tags=["sessions"])


def get_rpc_client(request: Request) -> AegisRPCClient:
    """Get RPC client from app state."""
    return request.app.state.rpc_client


@router.get("/", response_model=SessionListResponse)
async def session_list(
    request: Request,
    limit: int = 50,
    offset: int = 0,
):
    """List recent sessions."""
    client = get_rpc_client(request)
    try:
        result = await client.session_list(limit=limit, offset=offset)
        return result
    except AegisRPCError as e:
        raise HTTPException(status_code=500, detail=e.message)


@router.post("/", response_model=dict)
async def session_create(
    request: Request,
    payload: SessionCreateRequest,
):
    """Create a new session."""
    client = get_rpc_client(request)
    try:
        result = await client.session_create(
            session_id=payload.session_id,
            title=payload.title,
            channel=payload.channel or "web",
            user_id=payload.user_id or "web_user",
            model=payload.model or "default",
        )
        return result
    except AegisRPCError as e:
        raise HTTPException(status_code=500, detail=e.message)


@router.get("/{session_id}", response_model=SessionDetailResponse)
async def session_get(
    request: Request,
    session_id: str,
):
    """Get a session with its messages."""
    client = get_rpc_client(request)
    try:
        result = await client.session_get(session_id)
        return result
    except AegisRPCError as e:
        if e.code == -32601:  # METHOD_NOT_FOUND
            raise HTTPException(status_code=404, detail=f"Session not found: {session_id}")
        raise HTTPException(status_code=500, detail=e.message)


@router.delete("/{session_id}")
async def session_delete(
    request: Request,
    session_id: str,
):
    """Delete a session and all its messages."""
    client = get_rpc_client(request)
    try:
        result = await client.session_delete(session_id)
        return result
    except AegisRPCError as e:
        raise HTTPException(status_code=500, detail=e.message)


@router.post("/{session_id}/messages")
async def session_send_message(
    request: Request,
    session_id: str,
    payload: ChatMessageRequest,
):
    """
    Send a message and get a streaming response via SSE.

    Events:
        - type: "chunk" → streaming text delta
        - type: "tool_call" → tool invocation
        - type: "tool_result" → tool result
        - type: "done" → conversation ended
        - type: "error" → error occurred
    """
    client = get_rpc_client(request)
    event_queue: asyncio.Queue[dict] = asyncio.Queue()

    async def event_generator() -> AsyncGenerator[dict, None]:
        """Yield SSE events from the queue."""
        while True:
            try:
                event = await asyncio.wait_for(event_queue.get(), timeout=60.0)
            except asyncio.TimeoutError:
                # Keep-alive ping
                yield {"event": "ping", "data": "{}"}
                continue

            event_type = event.get("type", "message")

            if event_type == "done":
                yield {"event": "done", "data": json.dumps(event)}
                break

            yield {"event": event_type, "data": json.dumps(event)}

    async def call_daemon():
        try:
            result = await client.session_send(
                message=payload.message,
                session_id=session_id,
                channel=payload.channel or "web",
                user_id=payload.user_id or "web_user",
                model=payload.model or "default",
            )
            # Send result as done event
            await event_queue.put({"type": "done", "message_id": result.get("message_id", ""), "response": result.get("response", "")})
        except AegisRPCError as e:
            await event_queue.put({"type": "error", "error": e.message})
            await event_queue.put({"type": "done"})
        except Exception as e:
            await event_queue.put({"type": "error", "error": str(e)})
            await event_queue.put({"type": "done"})

    # Start daemon call in background
    asyncio.create_task(call_daemon())

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "X-Session-ID": session_id,
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
        },
    )
