"""Create the demo accounts and claims.

Usage (from backend/, venv active, after migrations):
    python -m scripts.seed
"""

import sys

import httpx
import psycopg

from app.config import get_settings
from app.seed import DEMO_USERS, email_for, ensure_auth_user, seed_database

REQUIRED = ["database_url", "supabase_url", "supabase_secret_key", "demo_user_password"]


def main() -> int:
    settings = get_settings()
    missing = [name.upper() for name in REQUIRED if getattr(settings, name) is None]
    if missing:
        print(f"Missing in backend/.env: {', '.join(missing)}", file=sys.stderr)
        return 1
    assert settings.supabase_url and settings.supabase_secret_key  # for the type checker
    assert settings.demo_user_password and settings.database_url

    emails = {u.key: email_for(u, settings.demo_email_domain) for u in DEMO_USERS}

    with httpx.Client(timeout=20) as http:
        for user in DEMO_USERS:
            created = ensure_auth_user(
                http,
                settings.supabase_url,
                settings.supabase_secret_key.get_secret_value(),
                emails[user.key],
                settings.demo_user_password.get_secret_value(),
                user.full_name,
            )
            print(f"  {'created' if created else 'exists '} auth user {emails[user.key]}")

    with psycopg.connect(settings.database_url.get_secret_value()) as conn:
        result = seed_database(conn, emails)

    print(
        f"Done: {result['users']} users with roles, {result['policies']} insured policies,"
        f" {result['claims_inserted']} new claim(s)."
    )
    print("Log in with these emails and DEMO_USER_PASSWORD.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
