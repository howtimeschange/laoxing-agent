"""
Pydantic models for Aegis Gateway request/response types.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


# ─── Session Models ───────────────────────────────────────────────────────────


class SessionCreateRequest(BaseModel):
    """Request to create a new session."""
    session_id: str | None = None
    title: str | None = None
    channel: str | None = None
    user_id: str | None = None
    model: str | None = None


class SessionResponse(BaseModel):
    """Session information."""
    id: str
    session_id: str
    channel: str
    user_id: str
    created_at: int
    updated_at: int | None = None
    model: str
    title: str | None = None


class SessionDetailResponse(BaseModel):
    """Session with messages."""
    session: SessionResponse
    messages: list["MessageResponse"]


class SessionListResponse(BaseModel):
    """List of sessions."""
    sessions: list[SessionResponse]


class MessageResponse(BaseModel):
    """A single message."""
    id: str
    role: Literal["user", "assistant", "tool"]
    content: str
    tool_name: str | None = None
    created_at: int


# ─── Chat Models ──────────────────────────────────────────────────────────────


class ChatMessageRequest(BaseModel):
    """Send a chat message."""
    message: str
    model: str | None = None
    channel: str | None = "web"
    user_id: str | None = None


class ChatStreamEvent(BaseModel):
    """SSE event for streaming chat."""
    type: Literal["chunk", "tool_call", "tool_result", "done", "error", "thinking"]
    content: str | None = None
    name: str | None = None
    params: dict | None = None
    tool: str | None = None
    result: str | None = None
    message_id: str | None = None
    error: str | None = None


class MessageAppendRequest(BaseModel):
    """Append a local/non-streamed message to a session."""
    role: Literal["user", "assistant", "tool"]
    content: str
    message_id: str | None = None
    tool_name: str | None = None


# ─── Goal Models ──────────────────────────────────────────────────────────────


class GoalCreateRequest(BaseModel):
    """Request to create a goal."""
    goal_text: str
    title: str | None = None
    criteria: list[str] = Field(default_factory=list)


class GoalResponse(BaseModel):
    """Goal information."""
    id: str
    title: str
    goal_text: str
    criteria: list[str]
    status: Literal["active", "paused", "completed", "failed", "stopped"]
    current_version: str
    subagent_count: int | None = 0
    total_tokens: int | None = 0
    created_at: int
    updated_at: int
    completed_at: int | None = None


class GoalEventResponse(BaseModel):
    """A goal event."""
    event_type: str
    details: dict | None = None
    created_at: int


class GoalDetailResponse(BaseModel):
    """Goal with events."""
    goal: GoalResponse
    events: list[GoalEventResponse]


class GoalListResponse(BaseModel):
    """List of goals."""
    goals: list[GoalResponse]


class GoalStopRequest(BaseModel):
    """Request to stop a goal."""
    reason: str | None = "user_stopped"


class GoalStopResponse(BaseModel):
    """Response after stopping a goal."""
    goal_id: str
    status: str


# ─── Health Models ────────────────────────────────────────────────────────────


class HealthResponse(BaseModel):
    """Health check response."""
    status: Literal["ok", "degraded"]
    daemon: Literal["connected", "disconnected"]
    gateway: str = "0.1.0"
    daemon_version: str | None = None


# ─── API Models ───────────────────────────────────────────────────────────────


class ModelInfo(BaseModel):
    """Information about an available model."""
    id: str
    name: str
    provider: str | None = None


class ProviderInfo(BaseModel):
    """Information about a model provider."""
    id: str
    name: str
    base_url: str
    api_key_env: str
    api_mode: str = "chat_completions"
    auth_type: str = "api_key"
    context_length: int | None = None


class ModelConfigPublic(BaseModel):
    """Redacted model configuration safe for API responses."""
    default: str
    model: str
    provider: str
    base_url: str
    api_key_env: str
    api_key_set: bool = False
    api_mode: str = "chat_completions"
    max_tokens: int = 8192
    temperature: float = 0.7
    timeout: float = 120.0
    context_length: int | None = None
    reasoning: str | None = None
    fallback_chain: list[dict[str, Any]] = Field(default_factory=list)


class ConfigResponse(BaseModel):
    """Gateway-visible daemon configuration."""
    model: ModelConfigPublic
    providers: dict[str, ProviderInfo]


class ModelsResponse(BaseModel):
    """List of available models."""
    current: ModelConfigPublic | None = None
    providers: dict[str, ProviderInfo] = Field(default_factory=dict)
    models: list[ModelInfo]
    aliases: dict[str, dict[str, str]] = Field(default_factory=dict)


class ModelUpdateRequest(BaseModel):
    """Patch model configuration."""
    default: str | None = None
    model: str | None = None
    provider: str | None = None
    base_url: str | None = None
    api_key: str | None = None
    api_key_env: str | None = None
    api_mode: str | None = None
    max_tokens: int | None = None
    temperature: float | None = None
    timeout: float | None = None
    context_length: int | None = None
    reasoning: str | None = None
    fallback_chain: list[dict[str, Any]] | None = None


class ModelTestRequest(ModelUpdateRequest):
    """Optional model configuration override for connection testing."""


class ChannelUpdateRequest(BaseModel):
    """Patch channel configuration."""
    enabled: bool | None = None
    token_env: str | None = None
    home_channel: str | None = None
    home_channel_name: str | None = None
    home_channel_type: str | None = None
    pairing_enabled: bool | None = None
    policy: str | None = None
    settings: dict[str, Any] | None = None


class PairingCreateRequest(BaseModel):
    """Create a pairing request for a channel user."""
    user_id: str
    user_name: str | None = None


class PairingApproveRequest(BaseModel):
    """Approve a pending pairing code."""
    platform: str
    code: str


class ToolInfo(BaseModel):
    """Information about a tool/capability."""
    name: str
    description: str | None = None
    parameters: dict[str, Any] | None = None
    risk_level: str | None = None


class SkillInfo(BaseModel):
    """Information about a skill."""
    id: str
    name: str
    description: str | None = None


class CapabilitiesResponse(BaseModel):
    """Agent capabilities."""
    tools: list[ToolInfo]
    skills: list[SkillInfo]
    streaming: bool = True


class ToolCallRequest(BaseModel):
    """Call one registered tool."""
    arguments: dict[str, Any] = Field(default_factory=dict)


class TerminalRunRequest(BaseModel):
    """Run a command through a terminal backend."""
    command: str
    backend: str | None = "local"
    workdir: str | None = None
    timeout: float | None = 300


class CommandParseRequest(BaseModel):
    """Parse a slash command."""
    input: str


# ─── Generic Response ─────────────────────────────────────────────────────────


class ErrorResponse(BaseModel):
    """Error response."""
    error: str
    detail: str | None = None
