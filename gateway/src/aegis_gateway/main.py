"""
Aegis Gateway — FastAPI Application.

REST API + SSE + platform adapters.
All requests are forwarded to the daemon via JSON-RPC over UDS.
"""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path

import structlog
import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse

from .rpc_client import AegisRPCClient, AegisRPCError
from .routes import api, goals, health, session

log = structlog.get_logger()

# Global RPC client (initialized on startup)
_rpc_client: AegisRPCClient | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan — startup and shutdown."""
    global _rpc_client

    log.info("gateway_starting")

    # Initialize RPC client to daemon
    socket_path = Path.home() / ".aegis" / "aegis.sock"
    _rpc_client = AegisRPCClient(socket_path)
    app.state.rpc_client = _rpc_client

    # Test connection
    try:
        pong = await _rpc_client.health()
        log.info("daemon_connected", response=pong)
    except Exception as e:
        log.warning("daemon_not_available", error=str(e))
        # Gateway can start without daemon — clients will retry

    yield

    # Shutdown
    if _rpc_client:
        await _rpc_client.close()
    log.info("gateway_stopped")


def create_app() -> FastAPI:
    app = FastAPI(
        title="Aegis Gateway",
        description="Aegis Agent API Gateway",
        version="0.1.0",
        lifespan=lifespan,
    )

    # CORS — allow all origins for development
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Include routers
    app.include_router(session.router, prefix="/api/sessions", tags=["sessions"])
    app.include_router(goals.router, prefix="/api/goals", tags=["goals"])
    app.include_router(health.router, prefix="/api", tags=["health"])
    app.include_router(api.router, prefix="/api", tags=["api"])

    # Serve web UI from web/dist/
    web_dist_path = Path(__file__).parent.parent.parent.parent / "web" / "dist"

    @app.get("/")
    async def serve_index():
        """Serve the web UI index page."""
        index_path = web_dist_path / "index.html"
        if index_path.exists():
            return FileResponse(str(index_path))
        return JSONResponse(
            {"error": "Web UI not found", "message": "Build the web UI first"},
            status_code=503,
        )

    @app.get("/{path:path}")
    async def serve_static(path: str):
        """
        Serve static files from web/dist/.
        Falls back to index.html for SPA routing.
        """
        file_path = web_dist_path / path
        if file_path.exists() and file_path.is_file():
            return FileResponse(str(file_path))

        # Fallback to index.html for SPA routing
        index_path = web_dist_path / "index.html"
        if index_path.exists():
            return FileResponse(str(index_path))

        raise HTTPException(status_code=404, detail=f"File not found: {path}")

    # Exception handler for AegisRPCError
    @app.exception_handler(AegisRPCError)
    async def rpc_error_handler(request: Request, exc: AegisRPCError):
        return JSONResponse(
            status_code=500,
            content={"error": exc.message, "code": exc.code},
        )

    return app


app = create_app()


def run():
    """Entry point: `aegis-gateway`"""
    uvicorn.run(
        app,
        host="127.0.0.1",
        port=18792,
        log_level="info",
        access_log=False,
    )


if __name__ == "__main__":
    run()
