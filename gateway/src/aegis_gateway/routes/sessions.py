"""
Sessions Routes — conversation sessions management.
"""

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from ..rpc_client import DaemonRPCClient, DaemonRPCError

router = APIRouter(prefix="/sessions", tags=["sessions"])


def get_daemon(request: Request) -> DaemonRPCClient:
    return request.state.daemon_client


@router.get("/")
async def session_list(
    daemon: DaemonRPCClient = Depends(get_daemon),
    limit: int = 50,
    offset: int = 0,
):
    """List recent sessions."""
    try:
        result = await daemon.session_list(limit=limit, offset=offset)
        return result
    except DaemonRPCError as e:
        raise HTTPException(status_code=500, detail=e.message)


@router.get("/{session_id}")
async def session_get(
    session_id: str,
    daemon: DaemonRPCClient = Depends(get_daemon),
    limit: int = 200,
):
    """Get a session with its messages."""
    try:
        result = await daemon.session_get(session_id)
        return result
    except DaemonRPCError as e:
        raise HTTPException(status_code=500, detail=e.message)


@router.delete("/{session_id}")
async def session_delete(
    session_id: str,
    daemon: DaemonRPCClient = Depends(get_daemon),
):
    """Delete a session and all its messages."""
    try:
        result = await daemon.session_delete(session_id)
        return result
    except DaemonRPCError as e:
        raise HTTPException(status_code=500, detail=e.message)


@router.post("/")
async def session_create(
    daemon: DaemonRPCClient = Depends(get_daemon),
    title: str | None = None,
):
    """Create a new session."""
    try:
        result = await daemon._send_request("session_create", {"title": title})
        return result
    except DaemonRPCError as e:
        raise HTTPException(status_code=500, detail=e.message)
