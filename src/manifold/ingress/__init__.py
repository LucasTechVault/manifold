"""Ingress boundary: HTTP wire parsing, client authentication, and RequestContext creation."""

from manifold.ingress.auth import IngressAuthenticator, StaticApiKeyAuthenticator
from manifold.ingress.normalizer import normalize_request
from manifold.ingress.router import create_ingress_router, register_exception_handlers
from manifold.ingress.schemas import ChatCompletionWireRequest
from manifold.ingress.stub import EchoStubPipeline

__all__ = [
    "ChatCompletionWireRequest",
    "EchoStubPipeline",
    "IngressAuthenticator",
    "StaticApiKeyAuthenticator",
    "create_ingress_router",
    "normalize_request",
    "register_exception_handlers",
]
