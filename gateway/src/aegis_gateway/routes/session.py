"""
Session Routes — conversation sessions management.

GET /           → list sessions
POST /          → create session
GET /{session_id} → get session details
DELETE /{session_id} → delete session
POST /{session_id}/messages → send message (streaming SSE)
"""

from __future__ import annotations

import json
from typing import AsyncGenerator

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse

from ..models import (
    ChatMessageRequest,
    MessageAppendRequest,
    SessionCreateRequest,
    SessionDetailResponse,
    SessionListResponse,
)
from ..rpc_client import AegisRPCError
from .deps import get_rpc_client

router = APIRouter(prefix="/sessions", tags=["sessions"])


def _normalize_session(session: dict) -> dict:
    session_id = session.get("session_id") or session.get("id")
    return {
        **session,
        "id": session.get("id") or session_id,
        "session_id": session_id,
        "title": session.get("title"),
    }


def _normalize_session_list(result: dict) -> dict:
    return {
        **result,
        "sessions": [_normalize_session(s) for s in result.get("sessions", [])],
    }


def _normalize_session_detail(result: dict) -> dict:
    if "session" not in result:
        return result
    return {
        **result,
        "session": _normalize_session(result["session"]),
    }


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
        return _normalize_session_list(result)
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
        if "session" in result:
            result = {**result, "session": _normalize_session(result["session"])}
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
        return _normalize_session_detail(result)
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


@router.post("/{session_id}/messages/local", response_model=dict)
async def session_append_local_message(
    request: Request,
    session_id: str,
    payload: MessageAppendRequest,
):
    """Persist a local UI command/status message into the session history."""
    client = get_rpc_client(request)
    try:
        append = getattr(client, "session_message_append", None)
        if not append:
            raise HTTPException(status_code=501, detail="Daemon does not support local message append")
        return await append(
            session_id=session_id,
            role=payload.role,
            content=payload.content,
            message_id=payload.message_id,
            tool_name=payload.tool_name,
        )
    except AegisRPCError as e:
        if e.code == -32601:
            raise HTTPException(status_code=404, detail=f"Session not found: {session_id}")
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

    def encode_sse(event_type: str, event: dict) -> str:
        return f"event: {event_type}\ndata: {json.dumps(event)}\n\n"

    async def event_generator() -> AsyncGenerator[str, None]:
        """Yield SSE events from daemon streaming notifications."""
        try:
            async for event in client.session_stream(
                message=payload.message,
                session_id=session_id,
                channel=payload.channel or "web",
                user_id=payload.user_id or "web_user",
                model=payload.model or "default",
            ):
                event_type = event.get("type", "message")
                yield encode_sse(event_type, event)
                if event_type in ("done", "error"):
                    break
        except AegisRPCError as e:
            yield encode_sse("error", {"type": "error", "error": e.message})
            yield encode_sse("done", {"type": "done", "session_id": session_id})
        except Exception as e:
            yield encode_sse("error", {"type": "error", "error": str(e)})
            yield encode_sse("done", {"type": "done", "session_id": session_id})

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "X-Session-ID": session_id,
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
        },
    )
