from fastapi.testclient import TestClient

from app.main import app


def test_health_ok() -> None:
    with TestClient(app) as client:
        response = client.get("/api/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["service"] == "bizflow-api"
    assert response.headers.get("X-Request-ID")


def test_error_envelope_for_unknown_route() -> None:
    with TestClient(app) as client:
        response = client.get("/api/does-not-exist")

    assert response.status_code == 404
    body = response.json()
    assert set(body["error"]) >= {"code", "message", "request_id"}
    assert body["error"]["code"] == "not_found"
