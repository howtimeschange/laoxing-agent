"""
Audit Routes — safety log review.
"""

from fastapi import APIRouter, Depends, HTTPException
from ..rpc_client import DaemonRPCClient, DaemonRPCError
from .deps import get_rpc_client

router = APIRouter(prefix="/audit", tags=["audit"])


@router.get("/")
async def audit_recent(
    daemon: DaemonRPCClient = Depends(get_rpc_client),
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
    daemon: DaemonRPCClient = Depends(get_rpc_client),
    days: int = 7,
):
    """Safety summary over the last N days."""
    try:
        result = await daemon.audit_summary(days=days)
        return result
    except DaemonRPCError as e:
        raise HTTPException(status_code=500, detail=e.message)
