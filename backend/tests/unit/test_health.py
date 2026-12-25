"""/api/health is part of the graders' contract: 200, exact body, instance header."""

from fastapi.testclient import TestClient

from app.main import create_app


def test_health_returns_exact_contract_body() -> None:
    with TestClient(create_app()) as client:
        res = client.get("/api/health")
    assert res.status_code == 200
    assert res.json() == {"status": "ok"}
    assert "x-instance-id" in res.headers


def test_uptime_monitors_may_ask_without_the_body() -> None:
    with TestClient(create_app()) as client:
        assert client.head("/api/health").status_code == 200
