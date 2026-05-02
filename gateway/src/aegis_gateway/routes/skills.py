"""
Skills Routes — list and invoke agent skills.
"""

from fastapi import APIRouter, Depends, HTTPException, Request
from ..rpc_client import DaemonRPCClient, DaemonRPCError

router = APIRouter(prefix="/skills", tags=["skills"])


def get_daemon(request: Request) -> DaemonRPCClient:
    return request.state.daemon_client


@router.get("/")
async def skills_list(daemon: DaemonRPCClient = Depends(get_daemon)):
    """List all installed skills."""
    try:
        result = await daemon.skills_list()
        return result
    except DaemonRPCError as e:
        raise HTTPException(status_code=500, detail=e.message)


@router.post("/{skill_id}/invoke")
async def skills_invoke(
    skill_id: str,
    daemon: DaemonRPCClient = Depends(get_daemon),
):
    """Invoke a skill by ID."""
    try:
        result = await daemon.skills_invoke(skill_id)
        return result
    except DaemonRPCError as e:
        raise HTTPException(status_code=500, detail=e.message)
