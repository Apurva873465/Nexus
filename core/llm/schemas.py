"""Data schemas shared by the LLM engine and the API layer."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

Role = Literal["system", "user", "assistant", "tool"]


class ToolCallFunction(BaseModel):
    """The function name + JSON-encoded arguments of a tool call."""

    name: str
    arguments: str = ""


class ToolCall(BaseModel):
    """A model-requested function/tool invocation."""

    id: str
    type: Literal["function"] = "function"
    function: ToolCallFunction


class ChatMessage(BaseModel):
    role: Role
    content: str = ""
    name: str | None = None
    # Assistant messages may request tool calls; tool messages carry the result.
    tool_calls: list[ToolCall] | None = None
    tool_call_id: str | None = None


class ChatRequest(BaseModel):
    """A chat request. Provider/model may be explicit or resolved via task."""

    messages: list[ChatMessage]
    provider: str | None = None
    model: str | None = None
    task: str | None = None
    temperature: float | None = Field(default=None, ge=0.0, le=2.0)
    max_tokens: int | None = Field(default=None, gt=0)
    stream: bool = False
    # OpenAI-style function/tool calling.
    tools: list[dict[str, Any]] | None = None
    tool_choice: str | dict[str, Any] | None = None
    extra: dict[str, Any] = Field(default_factory=dict)


class Usage(BaseModel):
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    total_tokens: int | None = None


class ChatResponse(BaseModel):
    provider: str
    model: str
    content: str
    finish_reason: str | None = None
    usage: Usage | None = None
    latency_ms: float | None = None
    tool_calls: list[ToolCall] | None = None


class StreamEvent(BaseModel):
    """A single event in a streamed chat response."""

    type: Literal["start", "delta", "done", "error"]
    content: str = ""
    provider: str | None = None
    model: str | None = None
    finish_reason: str | None = None
    error: str | None = None


class ModelInfo(BaseModel):
    id: str
    name: str
    provider: str
    size: int | None = None
    modified_at: str | None = None


class ProviderTestResult(BaseModel):
    provider: str
    ok: bool
    message: str
    latency_ms: float | None = None
    models: list[str] = Field(default_factory=list)


class ProviderInfo(BaseModel):
    id: str
    label: str
    type: str
    base_url: str
    enabled: bool
    has_api_key: bool
    is_default: bool
    default_model: str | None = None
    capabilities: list[str] = Field(default_factory=list)
    status: str = "unknown"  # unknown | ok | error
    last_checked: str | None = None
    last_error: str | None = None
