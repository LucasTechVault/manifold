"""Pure normalization from OpenAI wire payloads and headers into RequestContext."""

from __future__ import annotations

import time
import uuid
from typing import Any

from manifold.domain.errors import InvalidRequestError
from manifold.domain.models import (
    CanonicalMessage,
    MessageRole,
    RequestContext,
    ToolCall,
    ToolSpec,
)
from manifold.ingress.schemas import (
    ChatCompletionWireRequest,
    WireJsonObjectResponseFormat,
    WireJsonSchemaResponseFormat,
    WireToolChoiceObject,
)

ALLOWED_CACHE_POLICIES = frozenset({"default", "no-cache", "cache-only"})
DEFAULT_MAX_TOKENS = 1024


def _parse_deadline_ms(raw_deadline: str | None) -> int | None:
    if raw_deadline is None or not raw_deadline.strip():
        return None
    try:
        parsed = int(raw_deadline.strip())
    except ValueError as exc:
        raise InvalidRequestError(
            "X-Deadline-Ms header must be a positive integer."
        ) from exc
    if parsed <= 0:
        raise InvalidRequestError("X-Deadline-Ms header must be a positive integer.")
    return parsed


def _parse_cache_policy(raw_policy: str | None) -> str:
    if raw_policy is None or not raw_policy.strip():
        return "default"
    normalized = raw_policy.strip()
    if normalized not in ALLOWED_CACHE_POLICIES:
        allowed = ", ".join(sorted(ALLOWED_CACHE_POLICIES))
        raise InvalidRequestError(
            f"X-Cache-Policy header must be one of: {allowed}."
        )
    return normalized


def normalize_request(
    wire: ChatCompletionWireRequest,
    *,
    tenant_id: str,
    trace_id_header: str | None = None,
    deadline_ms_header: str | None = None,
    cache_policy_header: str | None = None,
    received_at_mono: float | None = None,
) -> RequestContext:
    """Convert validated wire request and operational headers into RequestContext."""
    request_id = f"req_{uuid.uuid4().hex[:16]}"
    trace_id = (
        trace_id_header.strip()
        if trace_id_header is not None and trace_id_header.strip()
        else request_id
    )
    deadline_ms = _parse_deadline_ms(deadline_ms_header)
    cache_policy = _parse_cache_policy(cache_policy_header)

    system_parts: list[str] = []
    canonical_messages: list[CanonicalMessage] = []
    for msg in wire.messages:
        if msg.role == "system":
            if msg.content is not None:
                system_parts.append(msg.content)
            continue

        tool_calls = tuple(
            ToolCall(
                id=tc.id,
                name=tc.function.name,
                arguments_json=tc.function.arguments,
            )
            for tc in (msg.tool_calls or ())
        )
        canonical_messages.append(
            CanonicalMessage(
                role=MessageRole(msg.role),
                content=msg.content,
                tool_calls=tool_calls,
                tool_call_id=msg.tool_call_id,
                name=msg.name,
            )
        )

    if not canonical_messages:
        raise InvalidRequestError(
            "Request must include at least one non-system message."
        )

    system_prompt = "\n\n".join(system_parts) if system_parts else None

    if wire.max_completion_tokens is not None:
        resolved_max_tokens = wire.max_completion_tokens
    elif wire.max_tokens is not None:
        resolved_max_tokens = wire.max_tokens
    else:
        resolved_max_tokens = DEFAULT_MAX_TOKENS

    tools = tuple(
        ToolSpec(
            name=tool.function.name,
            description=tool.function.description,
            parameters_schema=tool.function.parameters,
            strict=tool.function.strict,
        )
        for tool in (wire.tools or ())
    )

    tool_choice: str | dict[str, Any] | None
    if isinstance(wire.tool_choice, WireToolChoiceObject):
        tool_choice = wire.tool_choice.model_dump()
    else:
        tool_choice = wire.tool_choice

    json_object_mode = False
    response_json_schema: dict[str, Any] | None = None
    if isinstance(wire.response_format, WireJsonObjectResponseFormat):
        json_object_mode = True
    elif isinstance(wire.response_format, WireJsonSchemaResponseFormat):
        response_json_schema = wire.response_format.json_schema.schema_

    return RequestContext(
        request_id=request_id,
        trace_id=trace_id,
        tenant_id=tenant_id,
        received_at_mono=(
            received_at_mono if received_at_mono is not None else time.monotonic()
        ),
        model_alias=wire.model,
        system_prompt=system_prompt,
        messages=tuple(canonical_messages),
        deadline_ms=deadline_ms,
        cache_policy=cache_policy,
        tools=tools,
        tool_choice=tool_choice,
        temperature=wire.temperature,
        max_tokens=resolved_max_tokens,
        response_json_schema=response_json_schema,
        json_object_mode=json_object_mode,
        stream=wire.stream,
    )
