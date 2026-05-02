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


# ─── API Models ───────────────────────────────────────────────────────────────


class ModelInfo(BaseModel):
    """Information about an available model."""
    id: str
    name: str
    provider: str | None = None


class ModelsResponse(BaseModel):
    """List of available models."""
    models: list[ModelInfo]


class ToolInfo(BaseModel):
    """Information about a tool/capability."""
    name: str
    description: str | None = None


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


# ─── Generic Response ─────────────────────────────────────────────────────────


class ErrorResponse(BaseModel):
    """Error response."""
    error: str
    detail: str | None = None
