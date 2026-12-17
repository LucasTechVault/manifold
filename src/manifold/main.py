"""Manifold FastAPI application factory and module-level ASGI entrypoint."""

from __future__ import annotations

from fastapi import FastAPI

from manifold.domain.ports import GatewayPipeline
from manifold.ingress.auth import IngressAuthenticator, StaticApiKeyAuthenticator
from manifold.ingress.router import create_ingress_router, register_exception_handlers
from manifold.ingress.stub import EchoStubPipeline


def create_app(
    pipeline: GatewayPipeline | None = None,
    authenticator: IngressAuthenticator | None = None,
) -> FastAPI:
    """Construct the FastAPI app with shallow /healthz and OpenAI-compatible ingress."""
    application = FastAPI(title="Manifold")
    register_exception_handlers(application)

    @application.get("/healthz")
    async def healthz() -> dict[str, str]:
        """Shallow liveness probe decoupled from upstream model providers."""
        return {"status": "ok"}

    resolved_pipeline = pipeline if pipeline is not None else EchoStubPipeline()
    resolved_auth = (
        authenticator if authenticator is not None else StaticApiKeyAuthenticator.from_env()
    )
    application.include_router(create_ingress_router(resolved_pipeline, resolved_auth))
    return application


app = create_app()
