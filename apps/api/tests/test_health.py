import pytest
from httpx import ASGITransport, AsyncClient

from edututor_api.main import app


@pytest.mark.asyncio
async def test_root_returns_service_info() -> None:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/")
    assert response.status_code == 200
    body = response.json()
    assert body["service"] == "edututor-api"
    assert body["version"] == "0.1.0"


@pytest.mark.asyncio
async def test_healthz_returns_status_for_each_dependency() -> None:
    """Without DATABASE_URL/REDIS_URL/OLLAMA_API_KEY set, dependencies report 'skipped'."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/healthz")
    assert response.status_code == 200
    body = response.json()
    assert set(body.keys()) >= {"db", "redis", "llm", "environment"}
    for key in ("db", "redis", "llm"):
        assert body[key] in {"ok", "skipped", "error"}
