"""
Audit Routes — safety log review.
"""

from fastapi import APIRouter, Depends, HTTPException, Request
from ..rpc_client import DaemonRPCClient, DaemonRPCError

router = APIRouter(prefix="/audit", tags=["audit"])


def get_daemon(request: Request) -> DaemonRPCClient:
    return request.state.daemon_client


@router.get("/")
async def audit_recent(
    daemon: DaemonRPCClient = Depends(get_daemon),
    limit: int = 50,
    level: str | None = None,
):
    """Recent safety audit events."""
    try:
        result = await daemon.audit_recent(limit=limit, level=level)
        return result
    except DaemonRPCError as e:
        raise HTTPException(status_code=500, detail=e.message)


@router.get("/summary")
async def audit_summary(
    daemon: DaemonRPCClient = Depends(get_daemon),
    days: int = 7,
):
    """Safety summary over the last N days."""
    try:
        result = await daemon.audit_summary(days=days)
        return result
    except DaemonRPCError as e:
        raise HTTPException(status_code=500, detail=e.message)
