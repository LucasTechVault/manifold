"""FastAPI ingress router and global error envelope handlers."""

import time
from typing import Annotated

from fastapi import APIRouter, FastAPI, Header
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response

from manifold.domain.errors import GatewayError, UpstreamProviderError
from manifold.domain.ports import GatewayPipeline
from manifold.ingress.auth import IngressAuthenticator
from manifold.ingress.formatter import (
    build_completion_response,
    build_error_response,
    build_streaming_response,
    build_validation_error_response,
    close_async_iterator,
)
from manifold.ingress.normalizer import normalize_request
from manifold.ingress.schemas import ChatCompletionWireRequest


def register_exception_handlers(app: FastAPI) -> None:
    """Register consistent OpenAI-shaped error mapping on the FastAPI app."""

    @app.exception_handler(GatewayError)
    async def _handle_gateway_error(_request: object, exc: GatewayError) -> JSONResponse:
        return build_error_response(exc)

    @app.exception_handler(RequestValidationError)
    async def _handle_validation_error(
        _request: object, exc: RequestValidationError
    ) -> JSONResponse:
        return build_validation_error_response(exc)


def create_ingress_router(
    pipeline: GatewayPipeline,
    authenticator: IngressAuthenticator,
) -> APIRouter:
    """Create the OpenAI-compatible ingress router wired to pipeline and authenticator."""
    router = APIRouter()

    @router.post("/v1/chat/completions")
    async def chat_completions(
        payload: ChatCompletionWireRequest,
        authorization: Annotated[str | None, Header()] = None,
        x_trace_id: Annotated[str | None, Header()] = None,
        x_deadline_ms: Annotated[str | None, Header()] = None,
        x_cache_policy: Annotated[str | None, Header()] = None,
    ) -> Response:
        tenant_id = authenticator.authenticate(authorization)
        received_at_mono = time.monotonic()
        ctx = normalize_request(
            payload,
            tenant_id=tenant_id,
            trace_id_header=x_trace_id,
            deadline_ms_header=x_deadline_ms,
            cache_policy_header=x_cache_policy,
            received_at_mono=received_at_mono,
        )

        if ctx.stream:
            stream_iter = pipeline.stream(ctx)
            try:
                first_chunk = await anext(stream_iter)
            except StopAsyncIteration as exc:
                await close_async_iterator(stream_iter)
                raise UpstreamProviderError(
                    "Upstream stream ended before emitting a chunk.",
                    code="empty_stream",
                    http_status=502,
                ) from exc
            except BaseException:
                await close_async_iterator(stream_iter)
                raise

            ttft_ms = (time.monotonic() - ctx.received_at_mono) * 1000.0
            return build_streaming_response(ctx, first_chunk, stream_iter, ttft_ms)

        response = await pipeline.complete(ctx)
        latency_ms = (time.monotonic() - ctx.received_at_mono) * 1000.0
        return build_completion_response(ctx, response, latency_ms)

    return router
