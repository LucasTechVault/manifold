"""Comprehensive async tests for canonical domain spine and OpenAI-compatible ingress."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from dataclasses import FrozenInstanceError

import pytest
from httpx import ASGITransport, AsyncClient

from manifold.domain.errors import RateLimitExceededError, UpstreamProviderError
from manifold.domain.models import (
    CanonicalResponse,
    FinishReason,
    MessageRole,
    RequestContext,
    StreamChunk,
    TokenUsage,
    ToolCall,
    ToolCallDelta,
)
from manifold.ingress.auth import StaticApiKeyAuthenticator
from manifold.main import create_app

AUTH_HEADERS = {"Authorization": "Bearer mk-dev-local"}


class SpyPipeline:
    """Test double capturing normalized RequestContext and returning scripted responses."""

    def __init__(
        self,
        response: CanonicalResponse | None = None,
        error: Exception | None = None,
    ) -> None:
        self.contexts: list[RequestContext] = []
        self._response = response or CanonicalResponse(
            content="ok",
            finish_reason=FinishReason.STOP,
            usage=TokenUsage(input_tokens=10, output_tokens=2, cached_input_tokens=4),
            provider="spy-provider",
            resolved_model="spy-model-v1",
        )
        self._error = error

    async def complete(self, ctx: RequestContext) -> CanonicalResponse:
        self.contexts.append(ctx)
        if self._error is not None:
            raise self._error
        return self._response

    async def stream(self, ctx: RequestContext) -> AsyncIterator[StreamChunk]:
        self.contexts.append(ctx)
        yield StreamChunk(delta_text="ok", provider="spy-provider", resolved_model="spy-model-v1")
        yield StreamChunk(
            delta_text="",
            finish_reason=FinishReason.STOP,
            usage=TokenUsage(input_tokens=10, output_tokens=1),
            provider="spy-provider",
            resolved_model="spy-model-v1",
        )


def _client_for(
    *,
    pipeline: object | None = None,
    authenticator: StaticApiKeyAuthenticator | None = None,
) -> AsyncClient:
    app = create_app(pipeline=pipeline, authenticator=authenticator)  # type: ignore[arg-type]
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")


def _parse_sse_frames(body: str) -> list[str]:
    frames: list[str] = []
    for block in body.strip().split("\n\n"):
        if not block:
            continue
        assert block.startswith("data: "), f"Unexpected SSE line: {block!r}"
        frames.append(block.removeprefix("data: "))
    return frames


async def test_auth_missing_and_invalid_tokens_return_401() -> None:
    """Missing, malformed, or unknown Bearer tokens return 401 OpenAI error JSON."""
    payload = {"model": "gpt-4o-mini", "messages": [{"role": "user", "content": "hi"}]}
    async with _client_for() as client:
        missing = await client.post("/v1/chat/completions", json=payload)
        malformed = await client.post(
            "/v1/chat/completions",
            json=payload,
            headers={"Authorization": "Basic dXNlcjpwYXNz"},
        )
        wrong = await client.post(
            "/v1/chat/completions",
            json=payload,
            headers={"Authorization": "Bearer wrong-key"},
        )

    for resp in (missing, malformed, wrong):
        assert resp.status_code == 401
        body = resp.json()
        assert body["error"]["type"] == "authentication_error"
        assert body["error"]["code"] == "invalid_api_key"
        assert body["error"]["param"] is None


async def test_auth_valid_token_resolves_tenant_id() -> None:
    """Valid Bearer token resolves tenant_id on RequestContext."""
    spy = SpyPipeline()
    auth = StaticApiKeyAuthenticator({"secret-acme": "tenant_acme"})
    payload = {"model": "fast-chat", "messages": [{"role": "user", "content": "ping"}]}

    async with _client_for(pipeline=spy, authenticator=auth) as client:
        resp = await client.post(
            "/v1/chat/completions",
            json=payload,
            headers={"Authorization": "Bearer secret-acme"},
        )

    assert resp.status_code == 200
    assert len(spy.contexts) == 1
    assert spy.contexts[0].tenant_id == "tenant_acme"


@pytest.mark.parametrize(
    ("payload", "headers"),
    [
        ({"model": "m", "messages": []}, AUTH_HEADERS),
        ({"model": "m", "messages": [{"role": "system", "content": "only sys"}]}, AUTH_HEADERS),
        (
            {
                "model": "m",
                "messages": [{"role": "user", "content": "hi"}],
                "temperature": 2.5,
            },
            AUTH_HEADERS,
        ),
        (
            {
                "model": "m",
                "messages": [{"role": "tool", "content": "42"}],
            },
            AUTH_HEADERS,
        ),
        (
            {"model": "m", "messages": [{"role": "user", "content": "hi"}]},
            {**AUTH_HEADERS, "X-Deadline-Ms": "-5"},
        ),
        (
            {"model": "m", "messages": [{"role": "user", "content": "hi"}]},
            {**AUTH_HEADERS, "X-Cache-Policy": "invalid-mode"},
        ),
    ],
)
async def test_validation_errors_return_openai_400_envelope(
    payload: dict[str, object],
    headers: dict[str, str],
) -> None:
    """Wire schema and operational header failures return consistent 400 OpenAI errors."""
    async with _client_for() as client:
        resp = await client.post("/v1/chat/completions", json=payload, headers=headers)

    assert resp.status_code == 400
    body = resp.json()
    assert body["error"]["type"] == "invalid_request_error"
    assert body["error"]["code"] == "invalid_request"
    assert isinstance(body["error"]["message"], str) and body["error"]["message"]


async def test_max_completion_tokens_precedence_and_retry_after_header() -> None:
    """max_completion_tokens overrides max_tokens; RateLimitExceededError preserves Retry-After."""
    spy = SpyPipeline()
    payload = {
        "model": "m",
        "messages": [{"role": "user", "content": "hi"}],
        "max_tokens": 128,
        "max_completion_tokens": 512,
    }
    async with _client_for(pipeline=spy) as client:
        ok_resp = await client.post("/v1/chat/completions", json=payload, headers=AUTH_HEADERS)

    assert ok_resp.status_code == 200
    assert spy.contexts[0].max_tokens == 512

    limited = SpyPipeline(
        error=RateLimitExceededError("Too many requests", retry_after_sec=12.0)
    )
    async with _client_for(pipeline=limited) as client:
        err_resp = await client.post("/v1/chat/completions", json=payload, headers=AUTH_HEADERS)

    assert err_resp.status_code == 429
    assert err_resp.headers["Retry-After"] == "12"
    assert err_resp.json()["error"]["code"] == "rate_limit_exceeded"


async def test_canonical_normalization_agentic_payload() -> None:
    """Full agentic payload normalizes accurately into an immutable RequestContext."""
    spy = SpyPipeline()
    schema = {
        "type": "object",
        "properties": {"answer": {"type": "string"}},
        "required": ["answer"],
    }
    payload = {
        "model": "reasoning-pro",
        "messages": [
            {"role": "system", "content": "Rule 1"},
            {"role": "system", "content": "Rule 2"},
            {"role": "user", "content": "Check weather in Tokyo"},
            {
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {
                        "id": "call_1",
                        "type": "function",
                        "function": {"name": "get_weather", "arguments": '{"city":"Tokyo"}'},
                    }
                ],
            },
            {"role": "tool", "tool_call_id": "call_1", "name": "get_weather", "content": "18C"},
        ],
        "tools": [
            {
                "type": "function",
                "function": {
                    "name": "get_weather",
                    "description": "Get city weather",
                    "parameters": {"type": "object", "properties": {"city": {"type": "string"}}},
                    "strict": True,
                },
            }
        ],
        "tool_choice": {"type": "function", "function": {"name": "get_weather"}},
        "response_format": {
            "type": "json_schema",
            "json_schema": {"name": "weather_out", "schema": schema, "strict": True},
        },
        "temperature": 0.3,
    }
    headers = {
        **AUTH_HEADERS,
        "X-Trace-Id": "trace-abc-123",
        "X-Deadline-Ms": "4500",
        "X-Cache-Policy": "no-cache",
    }

    async with _client_for(pipeline=spy) as client:
        resp = await client.post("/v1/chat/completions", json=payload, headers=headers)

    assert resp.status_code == 200
    ctx = spy.contexts[0]
    assert ctx.request_id.startswith("req_")
    assert ctx.trace_id == "trace-abc-123"
    assert ctx.tenant_id == "tenant_dev"
    assert ctx.deadline_ms == 4500
    assert ctx.cache_policy == "no-cache"
    assert ctx.model_alias == "reasoning-pro"
    assert ctx.system_prompt == "Rule 1\n\nRule 2"
    assert len(ctx.messages) == 3
    assert [m.role for m in ctx.messages] == [
        MessageRole.USER,
        MessageRole.ASSISTANT,
        MessageRole.TOOL,
    ]
    assert ctx.messages[1].content is None
    assert ctx.messages[1].tool_calls == (
        ToolCall(id="call_1", name="get_weather", arguments_json='{"city":"Tokyo"}'),
    )
    assert ctx.messages[2].tool_call_id == "call_1"
    assert ctx.messages[2].name == "get_weather"
    assert len(ctx.tools) == 1
    assert ctx.tools[0].name == "get_weather"
    assert ctx.tools[0].strict is True
    assert ctx.tool_choice == {"type": "function", "function": {"name": "get_weather"}}
    assert ctx.response_json_schema == schema
    assert ctx.json_object_mode is False
    assert ctx.temperature == 0.3
    assert ctx.max_tokens == 1024

    with pytest.raises(FrozenInstanceError):
        ctx.model_alias = "mutated"  # type: ignore[misc]


async def test_non_streaming_completion_shape_and_headers() -> None:
    """Non-streaming responses match OpenAI chat.completion shape with observability headers."""
    spy = SpyPipeline(
        response=CanonicalResponse(
            content=None,
            tool_calls=(
                ToolCall(id="call_99", name="lookup", arguments_json='{"id":1}'),
            ),
            finish_reason=FinishReason.TOOL_CALLS,
            usage=TokenUsage(input_tokens=20, output_tokens=8, cached_input_tokens=12),
            provider="openai",
            resolved_model="gpt-4o-2024-11-20",
        )
    )
    payload = {"model": "smart", "messages": [{"role": "user", "content": "lookup 1"}]}

    async with _client_for(pipeline=spy) as client:
        resp = await client.post("/v1/chat/completions", json=payload, headers=AUTH_HEADERS)

    assert resp.status_code == 200
    assert resp.headers["X-Manifold-Request-Id"].startswith("req_")
    assert resp.headers["X-Manifold-Trace-Id"] == resp.headers["X-Manifold-Request-Id"]
    assert resp.headers["X-Manifold-Provider"] == "openai"
    assert float(resp.headers["X-Manifold-Latency-Ms"]) >= 0.0

    data = resp.json()
    assert data["object"] == "chat.completion"
    assert data["model"] == "gpt-4o-2024-11-20"
    assert data["choices"][0]["finish_reason"] == "tool_calls"
    assert data["choices"][0]["message"] == {
        "role": "assistant",
        "content": None,
        "tool_calls": [
            {
                "id": "call_99",
                "type": "function",
                "function": {"name": "lookup", "arguments": '{"id":1}'},
            }
        ],
    }
    assert data["usage"] == {
        "prompt_tokens": 20,
        "completion_tokens": 8,
        "total_tokens": 28,
        "prompt_tokens_details": {"cached_tokens": 12},
    }


async def test_streaming_echo_stub_sse_frames_and_headers() -> None:
    """Streaming requests emit valid SSE chat.completion.chunk frames ending in [DONE]."""
    payload = {
        "model": "local-qwen",
        "messages": [{"role": "user", "content": "hello world"}],
        "stream": True,
    }
    async with _client_for() as client:
        resp = await client.post("/v1/chat/completions", json=payload, headers=AUTH_HEADERS)

    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/event-stream")
    assert resp.headers["Cache-Control"] == "no-cache"
    assert resp.headers["X-Accel-Buffering"] == "no"
    assert resp.headers["X-Manifold-Provider"] == "stub"
    assert float(resp.headers["X-Manifold-TTFT-Ms"]) >= 0.0

    frames = _parse_sse_frames(resp.text)
    assert frames[-1] == "[DONE]"
    parsed = [json.loads(item) for item in frames[:-1]]
    assert len(parsed) == 3
    assert all(chunk["object"] == "chat.completion.chunk" for chunk in parsed)
    assert parsed[0]["choices"][0]["delta"]["role"] == "assistant"
    reassembled = "".join(
        chunk["choices"][0]["delta"].get("content", "") for chunk in parsed
    )
    assert reassembled == "[stub:local-qwen] hello world"
    assert parsed[-1]["choices"][0]["finish_reason"] == "stop"
    assert parsed[-1]["usage"]["total_tokens"] > 0


async def test_streaming_tool_call_deltas_supported() -> None:
    """Streaming chunks with ToolCallDelta serialize cleanly into OpenAI SSE delta frames."""

    class ToolDeltaPipeline:
        async def complete(self, ctx: RequestContext) -> CanonicalResponse:
            raise AssertionError("complete() should not be called")

        async def stream(self, ctx: RequestContext) -> AsyncIterator[StreamChunk]:
            yield StreamChunk(
                delta_tool_calls=(
                    ToolCallDelta(index=0, id="call_1", name="search", arguments_delta='{"q":'),
                ),
                provider="vllm",
                resolved_model="qwen-2.5",
            )
            yield StreamChunk(
                delta_tool_calls=(ToolCallDelta(index=0, arguments_delta='"test"}'),),
                finish_reason=FinishReason.TOOL_CALLS,
                provider="vllm",
                resolved_model="qwen-2.5",
            )

    payload = {"model": "qwen", "messages": [{"role": "user", "content": "search"}], "stream": True}
    async with _client_for(pipeline=ToolDeltaPipeline()) as client:
        resp = await client.post("/v1/chat/completions", json=payload, headers=AUTH_HEADERS)

    assert resp.status_code == 200
    frames = _parse_sse_frames(resp.text)
    assert frames[-1] == "[DONE]"
    first = json.loads(frames[0])
    second = json.loads(frames[1])
    assert first["choices"][0]["delta"]["tool_calls"][0]["id"] == "call_1"
    assert first["choices"][0]["delta"]["tool_calls"][0]["function"]["name"] == "search"
    assert second["choices"][0]["delta"]["tool_calls"][0]["function"]["arguments"] == '"test"}'
    assert second["choices"][0]["finish_reason"] == "tool_calls"


async def test_pre_first_byte_stream_failure_returns_http_503_and_closes_generator() -> None:
    """Failures before chunk 1 return true HTTP error status (not 200) and close iterator."""
    closed = False

    class PreByteFailPipeline:
        async def complete(self, ctx: RequestContext) -> CanonicalResponse:
            raise AssertionError("complete() should not be called")

        async def stream(self, ctx: RequestContext) -> AsyncIterator[StreamChunk]:
            nonlocal closed
            try:
                if False:  # pragma: no cover - keeps function as an async generator
                    yield StreamChunk()
                raise UpstreamProviderError(
                    "Provider overloaded before first byte.",
                    http_status=503,
                    provider="openai",
                )
            finally:
                closed = True

    payload = {"model": "m", "messages": [{"role": "user", "content": "hi"}], "stream": True}
    async with _client_for(pipeline=PreByteFailPipeline()) as client:
        resp = await client.post("/v1/chat/completions", json=payload, headers=AUTH_HEADERS)

    assert resp.status_code == 503
    assert closed is True
    body = resp.json()
    assert body["error"]["type"] == "upstream_error"
    assert body["error"]["code"] == "provider_unavailable"


async def test_post_first_byte_stream_failure_emits_sse_error_and_closes_generator() -> None:
    """Failures after chunk 1 keep HTTP 200, emit structured SSE error + [DONE], and clean up."""
    closed = False

    class MidStreamFailPipeline:
        async def complete(self, ctx: RequestContext) -> CanonicalResponse:
            raise AssertionError("complete() should not be called")

        async def stream(self, ctx: RequestContext) -> AsyncIterator[StreamChunk]:
            nonlocal closed
            try:
                yield StreamChunk(
                    delta_text="partial ",
                    provider="anthropic",
                    resolved_model="claude-3-7-sonnet",
                )
                raise UpstreamProviderError(
                    "Mid-stream connection reset.",
                    code="stream_reset",
                    http_status=502,
                    provider="anthropic",
                )
            finally:
                closed = True

    payload = {"model": "m", "messages": [{"role": "user", "content": "hi"}], "stream": True}
    async with _client_for(pipeline=MidStreamFailPipeline()) as client:
        resp = await client.post("/v1/chat/completions", json=payload, headers=AUTH_HEADERS)

    assert resp.status_code == 200
    assert closed is True
    frames = _parse_sse_frames(resp.text)
    assert len(frames) == 3
    first = json.loads(frames[0])
    err = json.loads(frames[1])
    assert first["choices"][0]["delta"]["content"] == "partial "
    assert err["error"] == {
        "message": "Mid-stream connection reset.",
        "type": "upstream_error",
        "code": "stream_reset",
        "param": None,
    }
    assert frames[2] == "[DONE]"
