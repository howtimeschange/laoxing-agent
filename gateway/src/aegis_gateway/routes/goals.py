"""
Goal Routes — Goal Mode management.

GET /           → list goals
POST /          → create goal
GET /{goal_id}  → get goal with events
POST /{goal_id}/stop → stop goal
POST /{goal_id}/restart → restart goal
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request

from ..models import (
    GoalCreateRequest,
    GoalDetailResponse,
    GoalListResponse,
    GoalStopResponse,
)
from ..rpc_client import AegisRPCError
from .deps import get_rpc_client

router = APIRouter(prefix="/goals", tags=["goals"])


@router.get("/", response_model=GoalListResponse)
async def goal_list(
    request: Request,
    status: str | None = None,
):
    """List goals, optionally filtered by status."""
    client = get_rpc_client(request)
    try:
        result = await client.goal_list(status=status)
        return result
    except AegisRPCError as e:
        raise HTTPException(status_code=500, detail=e.message)


@router.post("/", response_model=dict)
async def goal_create(
    request: Request,
    payload: GoalCreateRequest,
):
    """Create a new goal."""
    client = get_rpc_client(request)
    try:
        result = await client.goal_create(
            goal_text=payload.goal_text,
            title=payload.title,
            criteria=payload.criteria,
        )
        return result
    except AegisRPCError as e:
        raise HTTPException(status_code=500, detail=e.message)


@router.post("/agent", response_model=dict)
async def goal_agent_create(
    request: Request,
    payload: GoalCreateRequest,
):
    """Create a goal and start the GoalMaster loop without blocking the HTTP request."""
    client = get_rpc_client(request)
    try:
        created = await client.goal_create(
            goal_text=payload.goal_text,
            title=payload.title,
            criteria=payload.criteria,
        )
        goal_id = created.get("goal_id") or created.get("id") or created.get("goal", {}).get("id")
        if not goal_id:
            raise HTTPException(status_code=500, detail="Daemon did not return a goal id")

        starter = getattr(client, "goal_start", None)
        if starter:
            start_result = await starter(goal_id, reason="goal_agent_command")
        else:
            start_result = {"success": True, "goal_id": goal_id, "status": "created"}

        return {
            "ok": True,
            "goal_id": goal_id,
            "status": start_result.get("status", "started"),
            "goal": created,
        }
    except AegisRPCError as e:
        raise HTTPException(status_code=500, detail=e.message)


@router.get("/{goal_id}", response_model=GoalDetailResponse)
async def goal_get(
    request: Request,
    goal_id: str,
):
    """Get a goal with its events."""
    client = get_rpc_client(request)
    try:
        result = await client.goal_get(goal_id)
        return result
    except AegisRPCError as e:
        if e.code == -32601:  # METHOD_NOT_FOUND
            raise HTTPException(status_code=404, detail=f"Goal not found: {goal_id}")
        raise HTTPException(status_code=500, detail=e.message)


@router.post("/{goal_id}/stop", response_model=GoalStopResponse)
async def goal_stop(
    request: Request,
    goal_id: str,
    reason: str | None = "user_stopped",
):
    """Stop a running goal."""
    client = get_rpc_client(request)
    try:
        result = await client.goal_stop(goal_id, reason=reason or "user_stopped")
        return result
    except AegisRPCError as e:
        raise HTTPException(status_code=500, detail=e.message)


@router.post("/{goal_id}/restart", response_model=dict)
async def goal_restart(
    request: Request,
    goal_id: str,
):
    """Restart a stopped or failed goal."""
    client = get_rpc_client(request)
    try:
        result = await client.goal_restart(goal_id)
        return result
    except AegisRPCError as e:
        if e.code == -32601:  # METHOD_NOT_FOUND
            raise HTTPException(status_code=404, detail=f"Goal not found: {goal_id}")
        raise HTTPException(status_code=500, detail=e.message)


@router.post("/{goal_id}/check", response_model=dict)
async def goal_check(
    request: Request,
    goal_id: str,
):
    """Check current GoalMaster status for a goal."""
    client = get_rpc_client(request)
    try:
        result = await client.goal_check(goal_id)
        return result
    except AegisRPCError as e:
        if e.code == -32601:
            raise HTTPException(status_code=404, detail=f"Goal not found: {goal_id}")
        raise HTTPException(status_code=500, detail=e.message)


@router.post("/{goal_id}/eval", response_model=dict)
async def goal_eval(
    request: Request,
    goal_id: str,
):
    """Evaluate criteria for a goal."""
    client = get_rpc_client(request)
    try:
        result = await client.goal_eval(goal_id)
        return result
    except AegisRPCError as e:
        if e.code == -32601:
            raise HTTPException(status_code=404, detail=f"Goal not found: {goal_id}")
        raise HTTPException(status_code=500, detail=e.message)
