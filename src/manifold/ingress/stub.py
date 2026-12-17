"""Deterministic echo stub pipeline for end-to-end Ingress testing."""

from __future__ import annotations

from collections.abc import AsyncIterator

from manifold.domain.models import (
    CanonicalResponse,
    FinishReason,
    MessageRole,
    RequestContext,
    StreamChunk,
    TokenUsage,
)


def _last_user_content(ctx: RequestContext) -> str:
    for msg in reversed(ctx.messages):
        if msg.role == MessageRole.USER and msg.content is not None:
            return msg.content
    return ""


def _estimate_tokens(text: str) -> int:
    return max(1, len(text.split())) if text.strip() else 0


class EchoStubPipeline:
    """Deterministic GatewayPipeline implementation echoing the last user turn."""

    async def complete(self, ctx: RequestContext) -> CanonicalResponse:
        """Return a deterministic echo response for non-streaming requests."""
        user_text = _last_user_content(ctx)
        prefix = f"[stub:{ctx.model_alias}] "
        content = f"{prefix}{user_text}" if user_text else prefix.rstrip()
        input_tokens = sum(
            _estimate_tokens(msg.content or "") for msg in ctx.messages
        ) + _estimate_tokens(ctx.system_prompt or "")
        output_tokens = _estimate_tokens(content)

        return CanonicalResponse(
            content=content,
            finish_reason=FinishReason.STOP,
            usage=TokenUsage(
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                cached_input_tokens=0,
            ),
            provider="stub",
            resolved_model=ctx.model_alias,
        )

    async def stream(self, ctx: RequestContext) -> AsyncIterator[StreamChunk]:
        """Yield 3 deterministic chunks (prefix, content, terminal stop/usage)."""
        user_text = _last_user_content(ctx)
        prefix = f"[stub:{ctx.model_alias}] "
        full_content = f"{prefix}{user_text}" if user_text else prefix.rstrip()
        input_tokens = sum(
            _estimate_tokens(msg.content or "") for msg in ctx.messages
        ) + _estimate_tokens(ctx.system_prompt or "")
        output_tokens = _estimate_tokens(full_content)

        yield StreamChunk(
            delta_text=prefix,
            provider="stub",
            resolved_model=ctx.model_alias,
        )
        yield StreamChunk(
            delta_text=user_text,
            provider="stub",
            resolved_model=ctx.model_alias,
        )
        yield StreamChunk(
            delta_text="",
            finish_reason=FinishReason.STOP,
            usage=TokenUsage(
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                cached_input_tokens=0,
            ),
            provider="stub",
            resolved_model=ctx.model_alias,
        )
