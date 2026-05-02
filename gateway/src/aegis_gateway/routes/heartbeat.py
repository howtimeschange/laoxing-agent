"""
Heartbeat Routes — ambient background monitoring.
"""

from fastapi import APIRouter, Depends, HTTPException, Request
from ..rpc_client import DaemonRPCClient, DaemonRPCError

router = APIRouter(prefix="/heartbeat", tags=["heartbeat"])


def get_daemon(request: Request) -> DaemonRPCClient:
    return request.state.daemon_client


@router.post("/trigger")
async def heartbeat_trigger(daemon: DaemonRPCClient = Depends(get_daemon)):
    """Manually trigger a heartbeat check cycle."""
    try:
        result = await daemon.heartbeat_trigger()
        return result
    except DaemonRPCError as e:
        raise HTTPException(status_code=500, detail=e.message)


@router.get("/status")
async def heartbeat_status(daemon: DaemonRPCClient = Depends(get_daemon)):
    """Get heartbeat scheduler status."""
    try:
        result = await daemon._send_request("heartbeat_status")
        return result
    except DaemonRPCError as e:
        raise HTTPException(status_code=500, detail=e.message)
