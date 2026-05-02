"""
Memory Routes — query and write agent memory.
"""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from ..rpc_client import DaemonRPCClient, DaemonRPCError
from .deps import get_rpc_client

router = APIRouter(prefix="/memory", tags=["memory"])


class MemoryWritePayload(BaseModel):
    key: str
    value: str
    source: str = "user"


class MemoryQueryPayload(BaseModel):
    query: str


@router.get("/")
async def memory_list(
    daemon: DaemonRPCClient = Depends(get_rpc_client),
    limit: int = 100,
    category: str | None = None,
):
    """List all memory entries, optionally filtered by category."""
    try:
        result = await daemon.memory_list(limit=limit, category=category)
        return result
    except DaemonRPCError as e:
        raise HTTPException(status_code=500, detail=e.message)


@router.post("/query")
async def memory_query(
    payload: MemoryQueryPayload,
    daemon: DaemonRPCClient = Depends(get_rpc_client),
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
    daemon: DaemonRPCClient = Depends(get_rpc_client),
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
    daemon: DaemonRPCClient = Depends(get_rpc_client),
):
    """Delete a memory entry."""
    try:
        result = await daemon.memory_delete(memory_id)
        return result
    except DaemonRPCError as e:
        raise HTTPException(status_code=500, detail=e.message)
