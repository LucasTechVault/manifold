"""Canonical gateway domain exceptions."""

from __future__ import annotations


class GatewayError(Exception):
    """Base domain error mapped cleanly to HTTP or SSE error envelopes at ingress."""

    def __init__(
        self,
        message: str,
        *,
        code: str = "gateway_error",
        http_status: int = 500,
        error_type: str = "gateway_error",
        is_retryable: bool = False,
        counts_against_circuit_breaker: bool = False,
        provider: str | None = None,
        retry_after_sec: float | None = None,
    ) -> None:
        self.code = code
        self.message = message
        self.http_status = http_status
        self.error_type = error_type
        self.is_retryable = is_retryable
        self.counts_against_circuit_breaker = counts_against_circuit_breaker
        self.provider = provider
        self.retry_after_sec = retry_after_sec
        super().__init__(message)


class AuthenticationError(GatewayError):
    """Raised when client credentials are missing, malformed, or invalid."""

    def __init__(
        self,
        message: str = "Invalid authentication credentials.",
        *,
        code: str = "invalid_api_key",
        http_status: int = 401,
        error_type: str = "authentication_error",
        is_retryable: bool = False,
        counts_against_circuit_breaker: bool = False,
        provider: str | None = None,
        retry_after_sec: float | None = None,
    ) -> None:
        super().__init__(
            message,
            code=code,
            http_status=http_status,
            error_type=error_type,
            is_retryable=is_retryable,
            counts_against_circuit_breaker=counts_against_circuit_breaker,
            provider=provider,
            retry_after_sec=retry_after_sec,
        )


class InvalidRequestError(GatewayError):
    """Raised when an incoming request fails semantic or header validation."""

    def __init__(
        self,
        message: str = "Invalid request.",
        *,
        code: str = "invalid_request",
        http_status: int = 400,
        error_type: str = "invalid_request_error",
        is_retryable: bool = False,
        counts_against_circuit_breaker: bool = False,
        provider: str | None = None,
        retry_after_sec: float | None = None,
    ) -> None:
        super().__init__(
            message,
            code=code,
            http_status=http_status,
            error_type=error_type,
            is_retryable=is_retryable,
            counts_against_circuit_breaker=counts_against_circuit_breaker,
            provider=provider,
            retry_after_sec=retry_after_sec,
        )


class RateLimitExceededError(GatewayError):
    """Raised when tenant or upstream rate/token quotas are exceeded."""

    def __init__(
        self,
        message: str = "Rate limit exceeded.",
        *,
        code: str = "rate_limit_exceeded",
        http_status: int = 429,
        error_type: str = "rate_limit_error",
        is_retryable: bool = True,
        counts_against_circuit_breaker: bool = False,
        provider: str | None = None,
        retry_after_sec: float | None = None,
    ) -> None:
        super().__init__(
            message,
            code=code,
            http_status=http_status,
            error_type=error_type,
            is_retryable=is_retryable,
            counts_against_circuit_breaker=counts_against_circuit_breaker,
            provider=provider,
            retry_after_sec=retry_after_sec,
        )


class UpstreamProviderError(GatewayError):
    """Raised when an upstream model serving engine fails or becomes unavailable."""

    def __init__(
        self,
        message: str = "Upstream provider is unavailable.",
        *,
        code: str = "provider_unavailable",
        http_status: int = 502,
        error_type: str = "upstream_error",
        is_retryable: bool = True,
        counts_against_circuit_breaker: bool = True,
        provider: str | None = None,
        retry_after_sec: float | None = None,
    ) -> None:
        super().__init__(
            message,
            code=code,
            http_status=http_status,
            error_type=error_type,
            is_retryable=is_retryable,
            counts_against_circuit_breaker=counts_against_circuit_breaker,
            provider=provider,
            retry_after_sec=retry_after_sec,
        )
