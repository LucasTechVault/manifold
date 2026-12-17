"""Domain boundary: shared canonical request/stream envelopes and domain error base types."""

from manifold.domain.errors import (
    AuthenticationError,
    GatewayError,
    InvalidRequestError,
    RateLimitExceededError,
    UpstreamProviderError,
)
from manifold.domain.models import (
    CanonicalMessage,
    CanonicalResponse,
    FinishReason,
    MessageRole,
    RequestContext,
    StreamChunk,
    TokenUsage,
    ToolCall,
    ToolCallDelta,
    ToolSpec,
)
from manifold.domain.ports import GatewayPipeline

__all__ = [
    "AuthenticationError",
    "CanonicalMessage",
    "CanonicalResponse",
    "FinishReason",
    "GatewayError",
    "GatewayPipeline",
    "InvalidRequestError",
    "MessageRole",
    "RateLimitExceededError",
    "RequestContext",
    "StreamChunk",
    "TokenUsage",
    "ToolCall",
    "ToolCallDelta",
    "ToolSpec",
    "UpstreamProviderError",
]
