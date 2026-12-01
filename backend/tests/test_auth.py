"""Token verification with a locally generated key pair (no network, no Supabase).

The test plays Supabase: it signs tokens with a private key, and the verifier
checks them with the public key, exactly as it would with the real JWKS.
"""

import time
import uuid
from typing import Any

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec

from app.auth import AuthError, TokenVerifier
from app.config import Settings
from app.telemetry import Prices

ISSUER = "https://test-project.supabase.co/auth/v1"
PRIVATE_KEY = ec.generate_private_key(ec.SECP256R1())
OTHER_KEY = ec.generate_private_key(ec.SECP256R1())


def make_token(key: Any = PRIVATE_KEY, algorithm: str = "ES256", **overrides: Any) -> str:
    now = int(time.time())
    claims: dict[str, Any] = {
        "sub": str(uuid.uuid4()),
        "aud": "authenticated",
        "iss": ISSUER,
        "role": "authenticated",
        "email": "adjuster@example.com",
        "iat": now,
        "exp": now + 3600,
    }
    claims.update(overrides)
    claims = {k: v for k, v in claims.items() if v is not None}
    return jwt.encode(claims, key, algorithm=algorithm)


def verifier() -> TokenVerifier:
    return TokenVerifier(ISSUER, key_resolver=lambda _token: PRIVATE_KEY.public_key())


def test_valid_token() -> None:
    claims = verifier().verify(make_token())
    assert claims["aud"] == "authenticated"


@pytest.mark.parametrize(
    ("token", "reason"),
    [
        (make_token(exp=int(time.time()) - 120), "expired"),
        (make_token(aud="anon"), "audience"),
        (make_token(iss="https://other-project.supabase.co/auth/v1"), "issuer"),
        (make_token(key=OTHER_KEY), "signature"),  # signed by someone else
        (make_token(sub=None), "sub"),  # required claim missing
        (make_token(key="a-shared-secret-of-sufficient-length!!", algorithm="HS256"), "alg"),
    ],
)
def test_invalid_tokens_are_rejected(token: str, reason: str) -> None:
    with pytest.raises(AuthError) as info:
        verifier().verify(token)
    assert info.value.status_code == 401, reason


def test_unsigned_token_is_rejected() -> None:
    header_and_body = make_token().rsplit(".", 1)[0]
    with pytest.raises(AuthError):
        verifier().verify(header_and_body + ".")  # alg "none"-style: no signature


def test_tampered_token_is_rejected() -> None:
    header, body, signature = make_token().split(".")
    forged_body = jwt.utils.base64url_encode(
        jwt.utils.base64url_decode(body).replace(b"adjuster@", b"attacker@")
    ).decode()
    with pytest.raises(AuthError):
        verifier().verify(f"{header}.{forged_body}.{signature}")


def test_anonymous_sessions_are_forbidden() -> None:
    with pytest.raises(AuthError) as info:
        verifier().verify(make_token(is_anonymous=True))
    assert info.value.status_code == 403


def test_unreachable_key_server_is_a_503_not_a_bad_token() -> None:
    def cannot_fetch(_token: str) -> Any:
        raise jwt.PyJWKClientConnectionError("Name or service not known")

    with pytest.raises(AuthError) as info:
        TokenVerifier(ISSUER, key_resolver=cannot_fetch).verify(make_token())
    assert info.value.status_code == 503
    assert "Invalid token" not in str(info.value)  # it's the server's problem, not the user's


def test_settings_ignore_spaces_and_line_breaks_around_values() -> None:
    # e.g. a value pasted into the Render dashboard with a trailing newline
    s = Settings(
        _env_file=None,  # type: ignore[call-arg]
        supabase_url="  https://abc.supabase.co \n",
        openai_price_input_per_1m=" 0.15 ",  # type: ignore[arg-type]
        twilio_auth_token=" secret\n",  # type: ignore[arg-type]
    )
    assert s.supabase_url == "https://abc.supabase.co"
    assert s.openai_price_input_per_1m == 0.15
    assert s.twilio_auth_token is not None
    assert s.twilio_auth_token.get_secret_value() == "secret"
    # zero-width characters copied from a web page are removed too
    pasted = Settings(_env_file=None, supabase_url="​https://abc.supabase.co﻿")  # type: ignore[call-arg]
    assert pasted.supabase_url == "https://abc.supabase.co"


# --- telemetry cost maths (no DB) --------------------------------------------------


def test_cost_estimates_use_configured_prices() -> None:
    from app.llm.base import LLMUsage
    from app.llm.embeddings import EmbeddingUsage

    prices = Prices(input_per_1m=0.10, output_per_1m=0.50, embedding_per_1m=0.02)
    usage = LLMUsage("m", tokens_in=2_000, tokens_out=600, latency_ms=10)
    assert prices.llm_cost(usage) == pytest.approx(0.0005)  # 0.0002 + 0.0003
    assert prices.embedding_cost(EmbeddingUsage("e", 1_000_000, 1)) == pytest.approx(0.02)


def test_prices_default_to_zero(settings: Settings) -> None:
    assert Prices.from_settings(settings) == Prices(0, 0, 0)
