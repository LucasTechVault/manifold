# Spec Tracking Index

Every completed spec adds a concise implementation log at `docs/specs/NNN-<name>.md` and updates the table below.

| Spec ID | Title | Status | Summary |
| --- | --- | --- | --- |
| [000](000-project-setup.md) | Project Scaffolding, Knowledge Docs, and GitHub Initialization | Completed | Repository skeleton, `uv`/FastAPI/pytest/ruff config, shallow `/healthz` + async test, ADR 001, and `README.md`. |
| [001](001-ingress-and-canonical-spine.md) | Canonical Wire Spine & OpenAI-Compatible Ingress | Completed | Immutable domain models/errors, `GatewayPipeline` port, constant-time AuthN, OpenAI JSON/SSE ingress with first-chunk peek, `EchoStubPipeline`, and ADR 002. |
