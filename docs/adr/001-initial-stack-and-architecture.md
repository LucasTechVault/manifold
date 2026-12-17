# ADR 001: Initial Stack and Architecture

## Context

- Normalize heterogeneous cloud and local LLM serving engines behind one low-overhead data plane.
- Protect streaming tail latency, pre-first-byte failover, and deterministic token/cost accounting.
- Keep hot-path request forwarding free of database queries or network-bound configuration lookups.

## Core Decisions

- Python 3.12 + FastAPI + `httpx[http2]` async I/O data plane for low-overhead SSE streaming and warm HTTP/2 connection pooling.
- Strict 6-component separation: Ingress -> Middleware -> Pure Router Planner -> Resilience Executor -> Hexagonal Provider Adapters, backed by a read-only Control Plane snapshot (zero DB lookups on the hot path).
- Incremental contract design: minimal canonical request/stream spine first, with component ports (`Protocol`) introduced per spec.
- Shallow `/healthz` liveness probe decoupled from upstream model providers.

## Trade-offs

- Python CPU throughput is lower than Rust or Go per core, traded for rapid iteration on routing and policy semantics while I/O-bound SSE forwarding dominates gateway wall time.
- Read-only in-memory Control Plane snapshots eliminate hot-path database latency at the cost of eventual consistency across reload boundaries.
- Deferring component `Protocol` contracts per spec avoids speculative abstractions upfront, requiring disciplined boundary enforcement as subsequent specs land.
- Shallow `/healthz` prevents cascading orchestrator restarts during upstream provider outages; deep readiness and provider telemetry belong in separate endpoints later.
