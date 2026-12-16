from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_returns_200() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "healthy"}


def test_ready_returns_200_when_dependencies_ok() -> None:
    with (
        patch("app.main.check_db_connection", new=AsyncMock(return_value=True)),
        patch("app.main.check_redis_connection", new=AsyncMock(return_value=True)),
    ):
        response = client.get("/ready")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ready",
        "checks": {"database": "ok", "redis": "ok"},
    }


def test_ready_returns_503_when_db_fails() -> None:
    with (
        patch("app.main.check_db_connection", new=AsyncMock(side_effect=RuntimeError("db down"))),
        patch("app.main.check_redis_connection", new=AsyncMock(return_value=True)),
    ):
        response = client.get("/ready")

    assert response.status_code == 503
    assert response.json() == {
        "status": "not_ready",
        "checks": {"database": "error", "redis": "ok"},
    }
