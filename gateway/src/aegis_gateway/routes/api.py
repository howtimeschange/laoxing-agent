"""
API Routes — API info, models, and capabilities.

GET /api/models → returns available models
POST /api/capabilities → returns agent capabilities
"""

from __future__ import annotations

from fastapi import APIRouter, Request

from ..models import (
    CapabilitiesResponse,
    ChannelUpdateRequest,
    ConfigResponse,
    ModelTestRequest,
    ModelUpdateRequest,
    ModelsResponse,
    PairingApproveRequest,
    PairingCreateRequest,
    SkillInfo,
    ToolInfo,
)
from ..rpc_client import AegisRPCClient, AegisRPCError
from .deps import get_rpc_client

router = APIRouter(tags=["api"])


@router.get("/models", response_model=ModelsResponse)
async def list_models(request: Request):
    """
    List available LLM models.
    """
    client = get_rpc_client(request)
    return await client.models_list()


@router.get("/config", response_model=ConfigResponse)
async def get_config(request: Request):
    """
    Get redacted daemon configuration for settings screens.
    """
    client = get_rpc_client(request)
    return await client.config_get()


@router.patch("/model")
async def update_model(payload: ModelUpdateRequest, request: Request):
    """
    Update persisted model configuration.
    """
    client = get_rpc_client(request)
    data = payload.model_dump(exclude_none=True)
    return await client.model_update(data)


@router.post("/model/test")
async def test_model(request: Request, payload: ModelTestRequest | None = None):
    """
    Test model connectivity using current config plus optional overrides.
    """
    client = get_rpc_client(request)
    data = payload.model_dump(exclude_none=True) if payload else {}
    return await client.model_test(data)


@router.get("/channels")
async def list_channels(request: Request):
    """
    List configured channels, directory entries, and pairing state.
    """
    client = get_rpc_client(request)
    return await client.channels_list()


@router.patch("/channels/{channel_id}")
async def update_channel(channel_id: str, payload: ChannelUpdateRequest, request: Request):
    """
    Update one channel configuration.
    """
    client = get_rpc_client(request)
    data = {"id": channel_id, **payload.model_dump(exclude_none=True)}
    return await client.channel_update(data)


@router.post("/channels/{channel_id}/test")
async def test_channel(channel_id: str, request: Request):
    """
    Test one channel configuration.
    """
    client = get_rpc_client(request)
    return await client.channel_test({"id": channel_id})


@router.post("/channels/{channel_id}/pairing")
async def create_pairing(channel_id: str, payload: PairingCreateRequest, request: Request):
    """
    Create a pairing request/code for a channel user.
    """
    client = get_rpc_client(request)
    data = {"platform": channel_id, **payload.model_dump(exclude_none=True)}
    return await client.pairing_create(data)


@router.post("/pairing/approve")
async def approve_pairing(payload: PairingApproveRequest, request: Request):
    """
    Approve a pending pairing code.
    """
    client = get_rpc_client(request)
    return await client.pairing_approve(payload.model_dump())


@router.get("/pairing")
async def list_pairing(request: Request, platform: str | None = None):
    """
    List pending and approved pairing entries.
    """
    client = get_rpc_client(request)
    return await client.pairing_list(platform)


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
