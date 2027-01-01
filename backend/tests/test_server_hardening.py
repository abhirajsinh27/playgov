import logging

import pytest
from cryptography.fernet import Fernet
from fastapi import HTTPException
from fastapi.testclient import TestClient
from pydantic import ValidationError
from unittest.mock import patch
import redis

from app.api.v1.auth import _csrf_guard
from app.core.config import Settings
from app.core import rate_limit
from app.main import create_app


def development_settings(**overrides):
    values = {
        "ENVIRONMENT": "development",
        "JWT_SECRET": "j" * 48,
        "ALLOWED_HOSTS": ["localhost", "127.0.0.1", "testserver"],
        "CORS_ORIGINS": ["http://localhost:5173"],
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)


def production_settings(**overrides):
    values = {
        "ENVIRONMENT": "production",
        "DATABASE_URL": "postgresql://localhost/playgov",
        "JWT_SECRET": "j" * 48,
        "COOKIE_SECURE": True,
        "CORS_ORIGINS": ["https://playgov.example"],
        "ALLOWED_HOSTS": ["testserver", "playgov.example"],
        "RATE_LIMIT_REDIS_URL": "redis://localhost:6379/0",
        "FACE_ENCRYPTION_KEY": Fernet.generate_key().decode("ascii"),
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)


def test_security_headers_and_production_hsts():
    development_response = TestClient(create_app(development_settings())).get("/health")
    assert development_response.headers["x-content-type-options"] == "nosniff"
    assert development_response.headers["x-frame-options"] == "DENY"
    assert development_response.headers["referrer-policy"] == "strict-origin-when-cross-origin"
    assert development_response.headers["permissions-policy"] == "camera=(self)"
    assert development_response.headers["x-request-id"]
    assert "strict-transport-security" not in development_response.headers

    production_response = TestClient(create_app(production_settings())).get("/health")
    assert production_response.headers["strict-transport-security"].startswith("max-age=31536000")


def test_trusted_host_middleware_rejects_unknown_host():
    client = TestClient(create_app(development_settings(ALLOWED_HOSTS=["playgov.test"])))

    assert client.get("/health", headers={"host": "not-allowed.test"}).status_code == 400
    assert client.get("/health", headers={"host": "playgov.test"}).status_code == 200


def test_production_requires_allowed_hosts():
    with pytest.raises(ValidationError, match="ALLOWED_HOSTS must list trusted hostnames"):
        production_settings(ALLOWED_HOSTS=[])


def test_production_requires_redis_rate_limit_storage():
    with pytest.raises(ValidationError, match="RATE_LIMIT_REDIS_URL is required in production"):
        production_settings(RATE_LIMIT_REDIS_URL=None)


def test_rate_limit_storage_readiness_checks_redis(monkeypatch):
    class RedisProbe:
        def __init__(self, fails=False):
            self.fails = fails
            self.ping_count = 0

        def ping(self):
            self.ping_count += 1
            if self.fails:
                raise redis.exceptions.ConnectionError("redis is down")
            return True

    client = RedisProbe()
    monkeypatch.setattr(rate_limit, "_redis", client)
    monkeypatch.setattr(rate_limit.settings, "RATE_LIMIT_REDIS_URL", "redis://localhost:6379/0")
    assert rate_limit.rate_limit_storage_status() == "ok"
    assert client.ping_count == 1

    unavailable = RedisProbe(fails=True)
    monkeypatch.setattr(rate_limit, "_redis", unavailable)
    assert rate_limit.rate_limit_storage_status() == "unavailable"
    assert unavailable.ping_count == 1


def test_ready_endpoint_fails_when_rate_limit_storage_is_unavailable(monkeypatch):
    import app.main as main

    monkeypatch.setattr(main, "DETECTOR_MODEL", type("Model", (), {"is_file": lambda self: True})())
    monkeypatch.setattr(main, "RECOGNIZER_MODEL", type("Model", (), {"is_file": lambda self: True})())
    monkeypatch.setattr(main, "rate_limit_storage_status", lambda: "unavailable")

    response = TestClient(create_app(development_settings())).get("/ready")

    assert response.status_code == 503
    assert response.json()["rate_limit_storage"] == "unavailable"


def test_production_docs_are_disabled_unless_enabled():
    disabled_app = create_app(production_settings())
    assert disabled_app.docs_url is None
    assert disabled_app.redoc_url is None
    assert disabled_app.openapi_url is None
    client = TestClient(disabled_app)
    assert client.get("/docs").status_code == 404
    assert client.get("/redoc").status_code == 404
    assert client.get("/openapi.json").status_code == 404

    enabled_app = create_app(production_settings(ENABLE_DOCS=True))
    assert enabled_app.docs_url == "/docs"
    assert enabled_app.redoc_url == "/redoc"
    assert enabled_app.openapi_url == "/openapi.json"


def test_cors_preflight_uses_narrow_methods_and_headers():
    response = TestClient(create_app(development_settings())).options(
        "/health",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "authorization,content-type,x-requested-with",
        },
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-methods"] == "GET, POST, PATCH, DELETE, OPTIONS"
    assert response.headers["access-control-allow-headers"] == (
        "Accept, Accept-Language, Authorization, Content-Language, Content-Type, "
        "X-Requested-With"
    )


def test_csrf_guard_checks_origin_and_referer_when_present():
    with patch("app.api.v1.auth.settings.CORS_ORIGINS", ["https://playgov.example"]):
        _csrf_guard("playgov", origin="https://playgov.example", referer=None)
        _csrf_guard("playgov", origin=None, referer="https://playgov.example/profile")
        _csrf_guard("playgov", origin=None, referer=None)

        with pytest.raises(HTTPException) as bad_origin:
            _csrf_guard("playgov", origin="https://attacker.example", referer=None)
        assert bad_origin.value.status_code == 403

        with pytest.raises(HTTPException) as bad_referer:
            _csrf_guard("playgov", origin=None, referer="https://attacker.example/profile")
        assert bad_referer.value.status_code == 403


def test_unexpected_error_is_generic_and_logs_request_id(caplog):
    app = create_app(development_settings())

    @app.get("/test-unexpected-error")
    def unexpected_error():
        raise RuntimeError("private traceback detail")

    client = TestClient(app, raise_server_exceptions=False)
    with caplog.at_level(logging.ERROR):
        response = client.get("/test-unexpected-error")

    request_id = response.headers["x-request-id"]
    assert response.status_code == 500
    assert response.json() == {
        "detail": "Internal server error",
        "request_id": request_id,
    }
    assert "private traceback detail" not in response.text
    matching = [record for record in caplog.records if getattr(record, "request_id", None) == request_id]
    assert matching
    assert not matching[0].exc_info
