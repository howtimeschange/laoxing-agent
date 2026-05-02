"""
Skills Routes — list and invoke agent skills.
"""

from fastapi import APIRouter, Depends, HTTPException
from ..rpc_client import DaemonRPCClient, DaemonRPCError
from .deps import get_rpc_client

router = APIRouter(prefix="/skills", tags=["skills"])


@router.get("/")
async def skills_list(daemon: DaemonRPCClient = Depends(get_rpc_client)):
    """List all installed skills."""
    try:
        result = await daemon.skills_list()
        return result
    except DaemonRPCError as e:
        raise HTTPException(status_code=500, detail=e.message)


@router.post("/{skill_id}/invoke")
@router.post("/{skill_id}/load")
async def skills_invoke(
    skill_id: str,
    daemon: DaemonRPCClient = Depends(get_rpc_client),
):
    """Invoke a skill by ID."""
    try:
        result = await daemon.skills_invoke(skill_id)
        return result
    except DaemonRPCError as e:
        raise HTTPException(status_code=500, detail=e.message)
