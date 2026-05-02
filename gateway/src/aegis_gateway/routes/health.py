"""
Health Routes — health check endpoints.

GET /health → returns {"status": "ok", "daemon": "connected"}
"""

from __future__ import annotations

from fastapi import APIRouter, Request

from ..models import HealthResponse
from ..rpc_client import AegisRPCError
from .deps import get_rpc_client

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
async def health_check(request: Request):
    """
    Health check endpoint.

    Returns the health status of the gateway and daemon connection.
    """
    client = get_rpc_client(request)
    daemon_ok = False

    try:
        daemon_health = await client.health()
        daemon_ok = True
    except (AegisRPCError, ConnectionError, OSError):
        daemon_health = {}

    return HealthResponse(
        status="ok" if daemon_ok else "degraded",
        daemon="connected" if daemon_ok else "disconnected",
        gateway="0.1.0",
        daemon_version=daemon_health.get("version") if daemon_ok else None,
    )
