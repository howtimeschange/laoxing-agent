"""
Heartbeat Routes — ambient background monitoring.
"""

from fastapi import APIRouter, Depends, HTTPException
from ..rpc_client import DaemonRPCClient, DaemonRPCError
from .deps import get_rpc_client

router = APIRouter(prefix="/heartbeat", tags=["heartbeat"])


@router.post("/trigger")
async def heartbeat_trigger(daemon: DaemonRPCClient = Depends(get_rpc_client)):
    """Manually trigger a heartbeat check cycle."""
    try:
        result = await daemon.heartbeat_trigger()
        return result
    except DaemonRPCError as e:
        raise HTTPException(status_code=500, detail=e.message)


@router.get("/status")
async def heartbeat_status(daemon: DaemonRPCClient = Depends(get_rpc_client)):
    """Get heartbeat scheduler status."""
    try:
        result = await daemon.heartbeat_status()
        return result
    except DaemonRPCError as e:
        raise HTTPException(status_code=500, detail=e.message)
