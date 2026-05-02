from __future__ import annotations

from fastapi import Request

from ..rpc_client import AegisRPCClient


def get_rpc_client(request: Request) -> AegisRPCClient:
    """Get the daemon RPC client from the FastAPI app state."""
    return request.app.state.rpc_client
