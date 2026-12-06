"""P6 security headers and log redaction tests."""

import logging

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core.config import Settings
from app.core.logging import JsonFormatter
from app.main import app


def test_security_headers_on_api_response() -> None:
    with TestClient(app) as client:
        response = client.get("/api/health")

    assert response.status_code == 200
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
    assert "geolocation=()" in response.headers["Permissions-Policy"]


def test_json_log_redacts_secrets() -> None:
    record = logging.LogRecord(
        name="test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="login failed api_key=sk-secret password=plain cookie=session-token",
        args=(),
        exc_info=None,
    )
    payload = JsonFormatter().format(record)

    assert "sk-secret" not in payload
    assert "plain" not in payload
    assert "session-token" not in payload
    assert "api_key=***" in payload


def test_production_rejects_default_secrets() -> None:
    with pytest.raises(ValidationError):
        Settings(app_env="production")

