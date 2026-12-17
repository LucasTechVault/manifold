"""Immutable canonical data-plane models shared across Manifold components."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


class MessageRole(StrEnum):
    """Supported canonical conversation message roles."""

    SYSTEM = "system"
    USER = "user"
    ASSISTANT = "assistant"
    TOOL = "tool"


class FinishReason(StrEnum):
    """Normalized completion termination reasons."""

    STOP = "stop"
    LENGTH = "length"
    TOOL_CALLS = "tool_calls"
    CONTENT_FILTER = "content_filter"
    ERROR = "error"


@dataclass(frozen=True, slots=True)
class ToolCall:
    """Completed tool/function call emitted by an assistant turn."""

    id: str
    name: str
    arguments_json: str


@dataclass(frozen=True, slots=True)
class ToolCallDelta:
    """Incremental tool/function call fragment emitted in a streaming chunk."""

    index: int
    id: str | None = None
    name: str | None = None
    arguments_delta: str = ""


@dataclass(frozen=True, slots=True)
class CanonicalMessage:
    """Vendor-neutral conversation turn inside RequestContext."""

    role: MessageRole
    content: str | None = None
    tool_calls: tuple[ToolCall, ...] = ()
    tool_call_id: str | None = None
    name: str | None = None


@dataclass(frozen=True, slots=True)
class ToolSpec:
    """Canonical function tool definition forwarded to upstream providers."""

    name: str
    description: str | None
    parameters_schema: dict[str, Any]
    strict: bool = False


@dataclass(frozen=True, slots=True)
class TokenUsage:
    """Normalized token accounting counters."""

    input_tokens: int = 0
    output_tokens: int = 0
    cached_input_tokens: int = 0

    @property
    def total_tokens(self) -> int:
        """Total prompt plus completion tokens."""
        return self.input_tokens + self.output_tokens


@dataclass(frozen=True, slots=True)
class RequestContext:
    """Immutable canonical request spine flowing from Ingress through Adapters."""

    request_id: str
    trace_id: str
    tenant_id: str
    received_at_mono: float
    model_alias: str
    system_prompt: str | None
    messages: tuple[CanonicalMessage, ...]
    deadline_ms: int | None = None
    cache_policy: str = "default"
    tools: tuple[ToolSpec, ...] = ()
    tool_choice: str | dict[str, Any] | None = None
    temperature: float = 0.0
    max_tokens: int = 1024
    response_json_schema: dict[str, Any] | None = None
    json_object_mode: bool = False
    stream: bool = False


@dataclass(frozen=True, slots=True)
class StreamChunk:
    """Canonical incremental streaming response unit."""

    delta_text: str = ""
    delta_tool_calls: tuple[ToolCallDelta, ...] = ()
    finish_reason: FinishReason | None = None
    usage: TokenUsage | None = None
    provider: str | None = None
    resolved_model: str | None = None


@dataclass(frozen=True, slots=True)
class CanonicalResponse:
    """Canonical non-streaming completion response."""

    content: str | None
    tool_calls: tuple[ToolCall, ...] = ()
    finish_reason: FinishReason = FinishReason.STOP
    usage: TokenUsage = field(default_factory=TokenUsage)
    provider: str = "stub"
    resolved_model: str = "stub"
    ttft_ms: float | None = None
