"""
Chat Routes — send messages and stream responses via SSE.
"""

from __future__ import annotations

import asyncio
import json
import logging
import uuid
from typing import AsyncGenerator

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from sse_starlette.sse import EventSourceResponse

from ..rpc_client import DaemonRPCClient, DaemonRPCError

log = logging.getLogger(__name__)
router = APIRouter(prefix="/chat", tags=["chat"])


def get_daemon_client(request: Request) -> DaemonRPCClient:
    return request.state.daemon_client


# ─── Streaming Chat ──────────────────────────────────────────────────────────

@router.post("/sessions/{session_id}/messages")
async def send_message(
    session_id: str,
    payload: ChatPayload,
    request: Request,
    daemon: DaemonRPCClient = Depends(get_daemon_client),
) -> ChatResponse:
    """
    Send a message and get a streamed response.
    Returns SSE stream of token deltas.
    """
    event_queue: asyncio.Queue[dict] = asyncio.Queue()

    async def event_generator() -> AsyncGenerator[dict, None]:
        """Yield SSE events from the queue."""
        while True:
            event = await event_queue.get()
            if event.get("type") == "done":
                break
            yield {"event": event.get("type", "message"), "data": json.dumps(event)}

        # Send final done event
        yield {"event": "done", "data": "{}"}

    # Start daemon call in background
    async def call_daemon():
        try:
            result = await daemon.chat(
                message=payload.message,
                session_id=session_id,
                channel=payload.channel or "web",
                user_id=payload.user_id or "web_user",
                model=payload.model or "default",
            )
            await event_queue.put({"type": "done", **result})
        except DaemonRPCError as e:
            await event_queue.put({"type": "error", "error": e.message})
            await event_queue.put({"type": "done"})
        except Exception as e:
            log.exception("chat_error")
            await event_queue.put({"type": "error", "error": str(e)})
            await event_queue.put({"type": "done"})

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


# ─── Interrupt ──────────────────────────────────────────────────────────────

@router.post("/sessions/{session_id}/interrupt")
async def interrupt_session(
    session_id: str,
    daemon: DaemonRPCClient = Depends(get_daemon_client),
):
    """Interrupt the currently running agent in a session."""
    try:
        result = await daemon.interrupt(session_id)
        return result
    except DaemonRPCError as e:
        raise HTTPException(status_code=500, detail=e.message)


# ─── Helpers ─────────────────────────────────────────────────────────────────

from pydantic import BaseModel


class ChatPayload(BaseModel):
    message: str
    channel: str | None = "web"
    user_id: str | None = None
    model: str | None = None


class ChatResponse(BaseModel):
    pass  # Actually returns SSE stream
