"""Outbound JSON, SSE stream, and OpenAI-compatible error formatting."""

from __future__ import annotations

import inspect
import json
import time
from collections.abc import AsyncIterator
from typing import Any

from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, StreamingResponse

from manifold.domain.errors import GatewayError
from manifold.domain.models import CanonicalResponse, RequestContext, StreamChunk
from manifold.ingress.schemas import (
    ChatCompletionChunkWireResponse,
    ChatCompletionWireResponse,
    WireAssistantMessage,
    WireChoice,
    WireChunkChoice,
    WireDeltaMessage,
    WireErrorDetail,
    WireErrorEnvelope,
    WireFunctionCall,
    WirePromptTokensDetails,
    WireToolCall,
    WireToolCallDelta,
    WireToolCallDeltaFunction,
    WireUsage,
)


def _format_retry_after(seconds: float) -> str:
    return str(int(seconds)) if seconds.is_integer() else f"{seconds:g}"


def build_error_response(exc: GatewayError) -> JSONResponse:
    """Map a GatewayError into an OpenAI-shaped HTTP JSON error response."""
    envelope = WireErrorEnvelope(
        error=WireErrorDetail(
            message=exc.message,
            type=exc.error_type,
            code=exc.code,
            param=None,
        )
    )
    headers: dict[str, str] = {}
    if exc.retry_after_sec is not None:
        headers["Retry-After"] = _format_retry_after(exc.retry_after_sec)
    return JSONResponse(
        status_code=exc.http_status,
        content=envelope.model_dump(),
        headers=headers,
    )


def build_validation_error_response(exc: RequestValidationError) -> JSONResponse:
    """Map FastAPI/Pydantic RequestValidationError into OpenAI error JSON."""
    errors = exc.errors()
    if errors:
        first = errors[0]
        loc = [str(part) for part in first.get("loc", ()) if part != "body"]
        param = ".".join(loc) if loc else None
        msg = str(first.get("msg", "Invalid request."))
        message = f"{param}: {msg}" if param else msg
    else:
        param = None
        message = "Invalid request."

    envelope = WireErrorEnvelope(
        error=WireErrorDetail(
            message=message,
            type="invalid_request_error",
            code="invalid_request",
            param=param,
        )
    )
    return JSONResponse(status_code=400, content=envelope.model_dump())


def build_completion_response(
    ctx: RequestContext,
    response: CanonicalResponse,
    latency_ms: float,
) -> JSONResponse:
    """Format CanonicalResponse into OpenAI chat.completion JSON + headers."""
    wire_tool_calls = (
        [
            WireToolCall(
                id=tc.id,
                type="function",
                function=WireFunctionCall(name=tc.name, arguments=tc.arguments_json),
            )
            for tc in response.tool_calls
        ]
        if response.tool_calls
        else None
    )

    payload = ChatCompletionWireResponse(
        id=ctx.request_id,
        created=int(time.time()),
        model=response.resolved_model,
        choices=[
            WireChoice(
                index=0,
                message=WireAssistantMessage(
                    role="assistant",
                    content=response.content,
                    tool_calls=wire_tool_calls,
                ),
                finish_reason=response.finish_reason.value,
            )
        ],
        usage=WireUsage(
            prompt_tokens=response.usage.input_tokens,
            completion_tokens=response.usage.output_tokens,
            total_tokens=response.usage.total_tokens,
            prompt_tokens_details=WirePromptTokensDetails(
                cached_tokens=response.usage.cached_input_tokens
            ),
        ),
    )

    headers = {
        "X-Manifold-Request-Id": ctx.request_id,
        "X-Manifold-Trace-Id": ctx.trace_id,
        "X-Manifold-Provider": response.provider,
        "X-Manifold-Latency-Ms": f"{latency_ms:.2f}",
    }
    return JSONResponse(
        status_code=200,
        content=payload.model_dump(exclude_none=False),
        headers=headers,
    )


async def close_async_iterator(iterator: AsyncIterator[Any]) -> None:
    """Ensure an async generator/iterator releases upstream resources cleanly."""
    aclose = getattr(iterator, "aclose", None)
    if callable(aclose):
        result = aclose()
        if inspect.isawaitable(result):
            await result


def _format_sse_chunk(
    ctx: RequestContext,
    chunk: StreamChunk,
    *,
    created: int,
    fallback_model: str,
    include_role: bool,
) -> str:
    delta_tool_calls = (
        [
            WireToolCallDelta(
                index=tc.index,
                id=tc.id,
                type="function" if tc.id is not None or tc.name is not None else None,
                function=(
                    WireToolCallDeltaFunction(
                        name=tc.name,
                        arguments=tc.arguments_delta if tc.arguments_delta != "" else None,
                    )
                    if tc.name is not None or tc.arguments_delta != ""
                    else None
                ),
            )
            for tc in chunk.delta_tool_calls
        ]
        if chunk.delta_tool_calls
        else None
    )

    delta = WireDeltaMessage(
        role="assistant" if include_role else None,
        content=chunk.delta_text if chunk.delta_text != "" else None,
        tool_calls=delta_tool_calls,
    )

    usage = (
        WireUsage(
            prompt_tokens=chunk.usage.input_tokens,
            completion_tokens=chunk.usage.output_tokens,
            total_tokens=chunk.usage.total_tokens,
            prompt_tokens_details=WirePromptTokensDetails(
                cached_tokens=chunk.usage.cached_input_tokens
            ),
        )
        if chunk.usage is not None
        else None
    )

    frame = ChatCompletionChunkWireResponse(
        id=ctx.request_id,
        created=created,
        model=chunk.resolved_model or fallback_model,
        choices=[
            WireChunkChoice(
                index=0,
                delta=delta,
                finish_reason=(
                    chunk.finish_reason.value if chunk.finish_reason is not None else None
                ),
            )
        ],
        usage=usage,
    )
    return f"data: {frame.model_dump_json(exclude_none=True)}\n\n"


def _format_sse_error(exc: GatewayError) -> str:
    envelope = WireErrorEnvelope(
        error=WireErrorDetail(
            message=exc.message,
            type=exc.error_type,
            code=exc.code,
            param=None,
        )
    )
    return f"data: {json.dumps(envelope.model_dump())}\n\n"


def build_streaming_response(
    ctx: RequestContext,
    first_chunk: StreamChunk,
    stream_iter: AsyncIterator[StreamChunk],
    ttft_ms: float,
) -> StreamingResponse:
    """Wrap peeked chunk 1 and remaining async stream into an SSE StreamingResponse."""
    created = int(time.time())
    provider = first_chunk.provider or "unknown"
    resolved_model = first_chunk.resolved_model or ctx.model_alias

    async def event_generator() -> AsyncIterator[str]:
        nonlocal resolved_model
        try:
            yield _format_sse_chunk(
                ctx,
                first_chunk,
                created=created,
                fallback_model=resolved_model,
                include_role=True,
            )
            async for chunk in stream_iter:
                if chunk.resolved_model:
                    resolved_model = chunk.resolved_model
                yield _format_sse_chunk(
                    ctx,
                    chunk,
                    created=created,
                    fallback_model=resolved_model,
                    include_role=False,
                )
        except GatewayError as exc:
            yield _format_sse_error(exc)
            yield "data: [DONE]\n\n"
            return
        finally:
            await close_async_iterator(stream_iter)

        yield "data: [DONE]\n\n"

    headers = {
        "Cache-Control": "no-cache",
        "X-Accel-Buffering": "no",
        "X-Manifold-Request-Id": ctx.request_id,
        "X-Manifold-Trace-Id": ctx.trace_id,
        "X-Manifold-Provider": provider,
        "X-Manifold-TTFT-Ms": f"{ttft_ms:.2f}",
    }
    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers=headers,
    )
