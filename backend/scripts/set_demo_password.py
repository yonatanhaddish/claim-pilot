"""Set the demo accounts' password to DEMO_USER_PASSWORD from backend/.env.

The seed script only CREATES missing accounts; this one changes the password of
accounts that already exist (e.g. before deploying, or after sharing a demo login).
It then logs in with the new password to prove it works. The password is never printed.

Usage (from backend/, venv active):
    python -m scripts.set_demo_password
"""

import httpx
import psycopg

from app.config import get_settings
from app.seed import DEMO_USERS, email_for, set_auth_password

MIN_LENGTH = 12


def main() -> int:
    s = get_settings()
    if not (s.database_url and s.supabase_url and s.supabase_secret_key and s.demo_user_password):
        print("Needs DATABASE_URL, SUPABASE_URL, SUPABASE_SECRET_KEY and DEMO_USER_PASSWORD")
        return 1
    password = s.demo_user_password.get_secret_value()
    if len(password) < MIN_LENGTH:
        print(f"DEMO_USER_PASSWORD is shorter than {MIN_LENGTH} characters. Pick a longer one.")
        return 1
    secret = s.supabase_secret_key.get_secret_value()
    base = s.supabase_url.rstrip("/")

    with psycopg.connect(s.database_url.get_secret_value(), connect_timeout=10) as conn:
        ids = {}
        for user in DEMO_USERS:
            email = email_for(user, s.demo_email_domain)
            row = conn.execute("select id from auth.users where email = %s", (email,)).fetchone()
            if row is None:
                print(f"{email}: no such account (run python -m scripts.seed first)")
                return 1
            ids[email] = str(row[0])

    with httpx.Client(timeout=20) as http:
        for email, user_id in ids.items():
            set_auth_password(http, s.supabase_url, secret, user_id, password)
            login = http.post(
                f"{base}/auth/v1/token?grant_type=password",
                headers={"apikey": secret},
                json={"email": email, "password": password},
            )
            print(
                f"{email}: password updated, login with it {'OK' if login.is_success else 'FAILED'}"
            )
            if not login.is_success:
                return 1
    print("Existing browser sessions stay logged in until they expire; log in again to test.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
