# ADR 002: Canonical Spine and Ingress Wire Contract

## Context

- Client SDKs and harnesses expect an OpenAI-compatible HTTP/SSE interface (`POST /v1/chat/completions`), while downstream LLM providers (OpenAI, Anthropic, local vLLM/SGLang) differ in message, tool, and streaming wire formats.
- Streaming gateways must distinguish pre-first-byte upstream failures (eligible for HTTP error codes and failover) from mid-stream failures after `HTTP 200` headers are flushed.

## Core Decisions

- Expose OpenAI-compatible `POST /v1/chat/completions` JSON and SSE contracts at Ingress (`src/manifold/ingress/`), mapping all Pydantic validation and `GatewayError` failures to a uniform OpenAI error envelope.
- Normalize every validated request at Ingress into an immutable, vendor-neutral `@dataclass(frozen=True, slots=True)` `RequestContext` (`src/manifold/domain/`) before crossing the `GatewayPipeline` boundary.
- Extract `system` turns into `RequestContext.system_prompt` and require at least one non-system turn so downstream adapters receive a uniform prompt/message split.
- Peek chunk 1 (`await anext(stream_iter)`) inside the route handler prior to returning `StreamingResponse`, closing iterators in `try ... finally` blocks on both pre-first-byte and post-first-byte paths.

## Trade-offs

- Normalizing once at Ingress avoids Pydantic validation overhead inside hot-path routing/resilience loops, at the cost of maintaining explicit mapping code between wire schemas and canonical dataclasses.
- First-chunk peeking adds a single async generator pull before `HTTP 200` headers flush, enabling true HTTP status codes (`502`/`503`/`429`) and future pre-first-byte failover while keeping mid-stream failures structured as SSE `error` frames.
- Static constant-time API-key authentication (`StaticApiKeyAuthenticator`) suffices for Spec 01 without adding database or Redis dependencies to the hot path; richer policy/quota AuthZ stays isolated in `middleware/`.
