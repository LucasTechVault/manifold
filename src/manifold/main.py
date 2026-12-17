"""Minimal FastAPI application entrypoint exposing only shallow liveness."""

from fastapi import FastAPI

app = FastAPI(title="Manifold")


@app.get("/healthz")
async def healthz() -> dict[str, str]:
    """Shallow liveness probe decoupled from upstream model providers."""
    return {"status": "ok"}
