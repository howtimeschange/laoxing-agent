"""
Memory Routes — query and write agent memory.
"""

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from ..rpc_client import DaemonRPCClient, DaemonRPCError

router = APIRouter(prefix="/memory", tags=["memory"])


def get_daemon(request: Request) -> DaemonRPCClient:
    return request.state.daemon_client


class MemoryWritePayload(BaseModel):
    key: str
    value: str
    source: str = "user"


class MemoryQueryPayload(BaseModel):
    query: str


@router.get("/")
async def memory_list(
    daemon: DaemonRPCClient = Depends(get_daemon),
    limit: int = 100,
    category: str | None = None,
):
    """List all memory entries, optionally filtered by category."""
    try:
        result = await daemon._send_request("memory_list", {"limit": limit, "category": category})
        return result
    except DaemonRPCError as e:
        raise HTTPException(status_code=500, detail=e.message)


@router.post("/query")
async def memory_query(
    payload: MemoryQueryPayload,
    daemon: DaemonRPCClient = Depends(get_daemon),
):
    """Semantic search over memory."""
    try:
        result = await daemon.memory_query(payload.query)
        return result
    except DaemonRPCError as e:
        raise HTTPException(status_code=500, detail=e.message)


@router.post("/")
async def memory_write(
    payload: MemoryWritePayload,
    daemon: DaemonRPCClient = Depends(get_daemon),
):
    """Write a memory entry."""
    try:
        result = await daemon.memory_write(payload.key, payload.value, payload.source)
        return result
    except DaemonRPCError as e:
        raise HTTPException(status_code=500, detail=e.message)


@router.delete("/{memory_id}")
async def memory_delete(
    memory_id: str,
    daemon: DaemonRPCClient = Depends(get_daemon),
):
    """Delete a memory entry."""
    try:
        result = await daemon._send_request("memory_delete", {"memory_id": memory_id})
        return result
    except DaemonRPCError as e:
        raise HTTPException(status_code=500, detail=e.message)
