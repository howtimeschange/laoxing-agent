"""
API Routes — API info, models, and capabilities.

GET /api/models → returns available models
POST /api/capabilities → returns agent capabilities
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request

from ..models import (
    CapabilitiesResponse,
    ModelInfo,
    ModelsResponse,
    SkillInfo,
    ToolInfo,
)
from ..rpc_client import AegisRPCClient, AegisRPCError

router = APIRouter(prefix="/api", tags=["api"])


def get_rpc_client(request: Request) -> AegisRPCClient:
    """Get RPC client from app state."""
    return request.app.state.rpc_client


@router.get("/models", response_model=ModelsResponse)
async def list_models(request: Request):
    """
    List available LLM models.

    Note: This returns a default list. The actual available models
    depend on the daemon's configuration.
    """
    # Default models - in a real implementation, this would query the daemon
    models = [
        ModelInfo(id="MiniMax-M2.7", name="MiniMax M2.7", provider="MiniMax"),
        ModelInfo(id="MiniMax-M2.5", name="MiniMax M2.5", provider="MiniMax"),
        ModelInfo(id="MiniMax-M2.1", name="MiniMax M2.1", provider="MiniMax"),
        ModelInfo(id="default", name="Default Model", provider="configured"),
    ]
    return ModelsResponse(models=models)


@router.post("/capabilities", response_model=CapabilitiesResponse)
async def get_capabilities(request: Request):
    """
    Get agent capabilities - available tools and skills.
    """
    client = get_rpc_client(request)

    # Default tools
    tools = [
        ToolInfo(name="terminal", description="Execute shell commands"),
        ToolInfo(name="read_file", description="Read files from disk"),
        ToolInfo(name="write_file", description="Write files to disk"),
        ToolInfo(name="search", description="Search for patterns in files"),
        ToolInfo(name="web_search", description="Search the web"),
        ToolInfo(name="memory", description="Access persistent memory"),
    ]

    # Try to get skills from daemon
    skills = []
    try:
        result = await client.skills_list()
        skills_data = result.get("skills", [])
        skills = [
            SkillInfo(
                id=s.get("id", ""),
                name=s.get("name", ""),
                description=s.get("description"),
            )
            for s in skills_data
        ]
    except AegisRPCError:
        # Daemon not available, return empty skills
        pass

    return CapabilitiesResponse(
        tools=tools,
        skills=skills,
        streaming=True,
    )
