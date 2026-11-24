from fastapi.testclient import TestClient

from app.config import Settings


def test_health_returns_ok(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "llm_provider": "fake"}


def test_cors_allows_configured_frontend(client: TestClient) -> None:
    response = client.options(
        "/health",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert response.headers.get("access-control-allow-origin") == "http://localhost:3000"


def test_cors_rejects_unknown_origin(client: TestClient) -> None:
    response = client.get("/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in response.headers


def test_settings_parse_multiple_origins() -> None:
    s = Settings(_env_file=None, frontend_origin="http://a.test, https://b.test")
    assert s.cors_origins == ["http://a.test", "https://b.test"]


def test_api_key_is_hidden_in_repr() -> None:
    s = Settings(_env_file=None, openai_api_key="sk-secret")
    assert "sk-secret" not in repr(s)
