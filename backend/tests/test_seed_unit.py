"""Seed script's Auth admin API calls, tested with a fake HTTP server."""

import json
import secrets

import httpx
import pytest

from app.seed import DEMO_CLAIMS, DEMO_USERS, _admin_headers, ensure_auth_user, set_auth_password

URL = "https://proj.supabase.co"
# Random per run: a password-shaped literal in the repo trips secret scanners.
FAKE_PASSWORD = secrets.token_urlsafe(16)


def make_client(status: int, body: dict, seen: list[httpx.Request]) -> httpx.Client:
    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(status, json=body)

    return httpx.Client(transport=httpx.MockTransport(handler))


def test_creates_user_with_confirmed_email() -> None:
    seen: list[httpx.Request] = []
    with make_client(200, {"id": "u1"}, seen) as http:
        created = ensure_auth_user(http, URL, "sb_secret_x", "a@example.com", "pw", "A")
    assert created is True
    req = seen[0]
    assert req.url == f"{URL}/auth/v1/admin/users"
    payload = json.loads(req.content)
    assert payload["email_confirm"] is True
    assert payload["user_metadata"] == {"full_name": "A"}


def test_existing_user_is_not_an_error() -> None:
    seen: list[httpx.Request] = []
    body = {"error_code": "email_exists", "msg": "already registered"}
    with make_client(422, body, seen) as http:
        assert ensure_auth_user(http, URL, "sb_secret_x", "a@example.com", "pw", "A") is False


def test_other_errors_raise() -> None:
    with make_client(401, {"msg": "bad key"}, []) as http, pytest.raises(RuntimeError, match="401"):
        ensure_auth_user(http, URL, "sb_secret_x", "a@example.com", "pw", "A")


def test_new_secret_key_uses_apikey_header_only() -> None:
    assert _admin_headers("sb_secret_abc") == {"apikey": "sb_secret_abc"}


def test_legacy_jwt_key_also_sends_bearer() -> None:
    headers = _admin_headers("eyJhbGciOi.fake.jwt")
    assert headers["Authorization"] == "Bearer eyJhbGciOi.fake.jwt"


def test_demo_data_shape() -> None:
    assert {u.role for u in DEMO_USERS} == {"adjuster", "supervisor"}
    assert len(DEMO_CLAIMS) == 3
    assert any(c["assigned_to"] is None for c in DEMO_CLAIMS)  # RLS demo


def test_set_password_puts_to_the_admin_api() -> None:
    seen: list[httpx.Request] = []
    set_auth_password(make_client(200, {}, seen), URL, "sb_secret_x", "user-1", FAKE_PASSWORD)
    assert seen[0].method == "PUT"
    assert str(seen[0].url) == f"{URL}/auth/v1/admin/users/user-1"
    assert json.loads(seen[0].content) == {"password": FAKE_PASSWORD}


def test_set_password_error_never_contains_the_password() -> None:
    with pytest.raises(RuntimeError) as error:
        set_auth_password(make_client(422, {"msg": "weak"}, []), URL, "k", "u", FAKE_PASSWORD)
    assert FAKE_PASSWORD not in str(error.value)
