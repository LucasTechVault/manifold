# Spec 000: Project Scaffolding, Knowledge Docs, and GitHub Initialization

- **Package & Directory Layout**:
  - Created `src/manifold/` package skeleton (`domain`, `ingress`, `middleware`, `router`, `resilience`, `adapters`, `control_plane`) with single-line boundary docstrings in each `__init__.py`.
  - Created `config/gateway.example.yaml` with placeholder comments only, `.gitignore`, and `README.md`.
- **Entrypoint & Health Check**:
  - Implemented `src/manifold/main.py` exposing only a shallow `GET /healthz` returning `{"status": "ok"}`.
  - Added `tests/test_health.py` using `httpx.AsyncClient` + `ASGITransport` to verify `GET /healthz -> 200`.
- **Tooling & Dependencies (`pyproject.toml`)**:
  - Configured `hatchling` build backend, Python `>=3.12`, core dependencies (`fastapi`, `uvicorn[standard]`, `httpx[http2]`, `pydantic>=2.7`, `pyyaml`), and dev dependencies (`pytest`, `pytest-asyncio`, `ruff`).
  - Configured `pytest` with `asyncio_mode = "auto"` and `ruff` targeting `py312`.
- **Knowledge Docs**:
  - Recorded baseline architectural decisions in `docs/adr/001-initial-stack-and-architecture.md` and established `docs/specs/INDEX.md`.
- **Verification**:
  - Verified environment and checks via `uv sync`, `uv run pytest`, and `uv run ruff check .`.
