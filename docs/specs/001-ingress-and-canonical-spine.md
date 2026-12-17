# Spec 001: Canonical Wire Spine & OpenAI-Compatible Ingress

- **Canonical Domain Spine (`src/manifold/domain/`)**:
  - `errors.py`: `GatewayError` base exception plus `AuthenticationError` (401), `InvalidRequestError` (400), `RateLimitExceededError` (429), and `UpstreamProviderError` (502).
  - `models.py`: `MessageRole`, `FinishReason`, `ToolCall`, `ToolCallDelta`, `CanonicalMessage`, `ToolSpec`, `TokenUsage`, `RequestContext`, `StreamChunk`, and `CanonicalResponse` as immutable `@dataclass(frozen=True, slots=True)` types.
  - `ports.py`: `GatewayPipeline` `Protocol` (`complete()` and `stream()`).
- **OpenAI-Compatible Ingress (`src/manifold/ingress/`)**:
  - `auth.py`: `IngressAuthenticator` `Protocol` and `StaticApiKeyAuthenticator` with strict `Bearer <token>` parsing and constant-time `hmac.compare_digest` key comparison (`MANIFOLD_API_KEYS` env support with `tenant_dev:mk-dev-local` dev fallback).
  - `schemas.py`: Pydantic v2 wire models for `POST /v1/chat/completions`, `tools`, `tool_choice`, `response_format` (`text`, `json_object`, `json_schema`), `chat.completion`, `chat.completion.chunk`, and OpenAI error envelopes.
  - `normalizer.py`: Pure `normalize_request()` converting wire payloads + `X-Trace-Id`, `X-Deadline-Ms`, and `X-Cache-Policy` headers into `RequestContext`.
  - `formatter.py`: OpenAI JSON/SSE outbound formatting with `X-Manifold-*` observability headers, first-chunk peek SSE streaming, structured mid-stream SSE error frames, and `aclose()` cleanup.
  - `stub.py`, `router.py`, `main.py`: `EchoStubPipeline`, global `GatewayError`/`RequestValidationError` handlers, `POST /v1/chat/completions` first-chunk peek route, and `create_app()` factory preserving `GET /healthz`.
- **Tests & Verification**:
  - Added `tests/test_ingress.py` covering auth, validation, normalization, non-streaming JSON, SSE streaming, tool-call deltas, and pre/post-first-byte failure cleanup.
  - Verified with `uv run pytest` and `uv run ruff check .`.
