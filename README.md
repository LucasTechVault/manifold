# Manifold

**Manifold** is a dynamic LLM model gateway designed to normalize heterogeneous cloud and local serving engines behind one deterministic control door, optimizing routing, pre-first-byte stream failover, token/cost accounting, and tail-latency resilience. It runs an async Python 3.12 and FastAPI data plane over warm HTTP/2 connection pools, backed by immutable in-memory control-plane snapshots with zero database lookups on the request hot path.

## Architecture

```text
Request ─▶ [1. Ingress] ─▶ [2. Middleware] ─▶ [3. Router] ─▶ [4. Resilience] ─▶ [5. Adapters] ─▶ Upstream LLMs
                                                   ▲                ▲
                                                   └────────────────┴── [6. Control Plane] (read-only snapshot)
```

## Directory Map

- `src/manifold/main.py` — FastAPI application entrypoint (`/healthz` liveness probe).
- `src/manifold/domain/` — Shared canonical request/stream envelopes and domain error base types.
- `src/manifold/ingress/` — HTTP wire parsing, client authentication, and `RequestContext` creation.
- `src/manifold/middleware/` — Policy authorization, RPM/TPM quota enforcement, caching, and PII checks.
- `src/manifold/router/` — Pure routing planner (`filter -> score -> rank -> RoutePlan`).
- `src/manifold/resilience/` — `RoutePlan` executor (TTFT/idle timeouts, retries, pre-first-byte failover).
- `src/manifold/adapters/` — Hexagonal provider port and cloud/local serving engine adapters.
- `src/manifold/control_plane/` — Read-only snapshots of model catalog, pricing, aliases, and policies.
- `config/` — Gateway configuration examples (`config/gateway.example.yaml`).
- `tests/` — Async test suite (`pytest` + `httpx.AsyncClient`).
- `docs/` — Architecture Decision Records ([`docs/adr/`](docs/adr/)) and spec logs ([`docs/specs/INDEX.md`](docs/specs/INDEX.md)).

## Quickstart

```bash
uv sync
uv run pytest
uv run ruff check .
uv run uvicorn manifold.main:app --reload
```
