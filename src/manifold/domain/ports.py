"""Domain boundary protocols connecting Ingress to the execution pipeline."""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Protocol

from manifold.domain.models import CanonicalResponse, RequestContext, StreamChunk


class GatewayPipeline(Protocol):
    """Port implemented by downstream orchestration (or stub) consumed by Ingress."""

    async def complete(self, ctx: RequestContext) -> CanonicalResponse:
        """Execute a non-streaming completion request."""
        ...

    def stream(self, ctx: RequestContext) -> AsyncIterator[StreamChunk]:
        """Execute a streaming completion request yielding canonical chunks."""
        ...
