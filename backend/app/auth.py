"""Who is calling? Verify the Supabase login token, then load the user's role.

The frontend logs in with Supabase Auth and sends the access token on every
request: `Authorization: Bearer <jwt>`. A JWT is a signed JSON blob. Supabase
signs it with a private key; we check the signature with the matching PUBLIC key,
published at <SUPABASE_URL>/auth/v1/.well-known/jwks.json. No secret is needed
here, and nobody can forge a token without Supabase's private key.

Checked against Supabase docs 2026-11-24 (auth/jwts, auth/signing-keys):
- asymmetric signing keys (this project: ES256) → verify locally via JWKS
- check iss = <SUPABASE_URL>/auth/v1, aud = "authenticated", exp in the future
- don't cache the key set longer than ~10 minutes (key rotation / revocation)

Why roles are enforced HERE as well as by RLS: the backend connects to Postgres
as a privileged user that bypasses RLS, so every query must filter by role
itself (see app/claims.py).
"""

import logging
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal
from uuid import UUID

import jwt
import psycopg

from app.config import Settings

logger = logging.getLogger(__name__)

Role = Literal["adjuster", "supervisor"]
ALGORITHMS = ["ES256", "RS256"]  # asymmetric only: never accept HS256 or "none"


class AuthError(Exception):
    """Missing, invalid or expired token, or a user with no staff profile."""

    def __init__(self, message: str, status_code: int = 401) -> None:
        super().__init__(message)
        self.status_code = status_code


@dataclass(frozen=True)
class CurrentUser:
    id: UUID
    role: Role
    email: str | None = None

    @property
    def is_supervisor(self) -> bool:
        return self.role == "supervisor"


# Given a raw token, return the public key that should have signed it.
KeyResolver = Callable[[str], Any]


class TokenVerifier:
    def __init__(self, issuer: str, key_resolver: KeyResolver) -> None:
        self.issuer = issuer
        self._key_for = key_resolver

    def verify(self, token: str) -> dict[str, Any]:
        """Return the token's claims, or raise AuthError."""
        try:
            key = self._key_for(token)
            claims: dict[str, Any] = jwt.decode(
                token,
                key,
                algorithms=ALGORITHMS,
                audience="authenticated",
                issuer=self.issuer,
                options={"require": ["exp", "sub", "aud", "iss"]},
                leeway=30,  # tolerate small clock differences between servers
            )
        except jwt.PyJWKClientConnectionError as exc:
            # OUR problem, not the user's: we couldn't download Supabase's public keys
            # (wrong SUPABASE_URL, DNS or network). Don't call the user's token invalid.
            logger.error("Could not fetch the Supabase signing keys: %s", exc)
            raise AuthError(
                "Sign-in can't be verified right now (the server can't reach the login "
                "service). Please try again later.",
                503,
            ) from exc
        except (jwt.PyJWTError, ValueError) as exc:
            raise AuthError(f"Invalid token: {exc}") from exc
        # Supabase "anonymous sign-ins" also get aud=authenticated. Not staff.
        if claims.get("is_anonymous"):
            raise AuthError("Anonymous sessions are not allowed", 403)
        return claims


def jwks_verifier(supabase_url: str) -> TokenVerifier:
    base = supabase_url.rstrip("/")
    # lifespan=600 s: matches Supabase's own 10-minute caching guidance. PyJWKClient
    # re-fetches the key set when it sees a key id it doesn't know (key rotation).
    jwks_url = f"{base}/auth/v1/.well-known/jwks.json"
    client = jwt.PyJWKClient(jwks_url, lifespan=600, timeout=10)

    def resolve(token: str) -> Any:
        try:
            return client.get_signing_key_from_jwt(token).key
        except jwt.PyJWKClientConnectionError:
            # The project URL is public (the website uses it too). repr() shows hidden
            # characters (e.g. '​', a zero-width space) that a dashboard won't.
            logger.error("Signing keys URL that failed: %r", jwks_url)
            raise

    return TokenVerifier(issuer=f"{base}/auth/v1", key_resolver=resolve)


def build_verifier(settings: Settings) -> TokenVerifier | None:
    """None when SUPABASE_URL isn't set: protected endpoints then answer 503."""
    return jwks_verifier(settings.supabase_url) if settings.supabase_url else None


def load_user(conn: psycopg.Connection, claims: dict[str, Any]) -> CurrentUser:
    """Turn verified token claims into a staff user. The role comes from OUR database
    (profiles), never from the token, so it can't be self-assigned at sign-up."""
    try:
        user_id = UUID(str(claims["sub"]))
    except (KeyError, ValueError) as exc:
        raise AuthError("Token has no valid user id") from exc
    row = conn.execute("select role::text from public.profiles where id = %s", (user_id,))
    found = row.fetchone()
    if found is None:
        raise AuthError("No staff profile for this user", 403)
    return CurrentUser(id=user_id, role=found[0], email=claims.get("email"))
