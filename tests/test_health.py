"""Async HTTP tests for the shallow liveness probe."""

from httpx import ASGITransport, AsyncClient

from manifold.main import app


async def test_healthz_returns_200() -> None:
    """Verify GET /healthz returns HTTP 200 independent of upstream providers."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.get("/healthz")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
