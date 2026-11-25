"""End-to-end check of the API with REAL logins, the real DB and the configured AI.

Logs in as the demo adjuster and supervisor through Supabase Auth (the same way
the frontend will), then calls the API in-process (no server needed):
  - checks that a missing token gets 401
  - lists claims for each role
  - analyzes the seeded demo claims that haven't been analyzed yet (costs a
    little if LLM_PROVIDER=openai)
  - prints /metrics

Usage (from backend/, venv active; needs SUPABASE_URL, SUPABASE_SECRET_KEY,
DEMO_USER_PASSWORD, plus DATABASE_URL for the in-process mode):
    python -m scripts.smoke_api                                   # in-process
    python -m scripts.smoke_api --url https://<service>.onrender.com   # the deployed API
"""

import argparse
import sys

import httpx
from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import create_app
from app.seed import DEMO_USERS, email_for


def login(settings, email: str) -> str:  # type: ignore[no-untyped-def]
    """Password login via Supabase Auth → access token (a JWT)."""
    assert settings.supabase_url and settings.supabase_secret_key and settings.demo_user_password
    response = httpx.post(
        f"{settings.supabase_url.rstrip('/')}/auth/v1/token?grant_type=password",
        headers={"apikey": settings.supabase_secret_key.get_secret_value()},
        json={"email": email, "password": settings.demo_user_password.get_secret_value()},
        timeout=20,
    )
    response.raise_for_status()
    return response.json()["access_token"]


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", help="base URL of a deployed API (default: in-process app)")
    args = parser.parse_args()
    settings = get_settings()
    client: httpx.Client
    if args.url:
        # A sleeping free-tier server can take ~1 min to answer the first request.
        client = httpx.Client(base_url=args.url.rstrip("/"), timeout=120)
        print("health        →", client.get("/health").json())
    else:
        client = TestClient(create_app(settings))
    tokens = {u.role: login(settings, email_for(u, settings.demo_email_domain)) for u in DEMO_USERS}
    headers = {role: {"Authorization": f"Bearer {t}"} for role, t in tokens.items()}

    print("no token      →", client.get("/claims").status_code, "(expect 401)")
    for role in ("adjuster", "supervisor"):
        claims = client.get("/claims", headers=headers[role]).json()
        print(f"{role:10} sees {len(claims)} claim(s): {[c['claim_number'] for c in claims]}")
    print(
        "adjuster /metrics →",
        client.get("/metrics", headers=headers["adjuster"]).status_code,
        "(expect 403)",
    )

    for claim in client.get("/claims", headers=headers["supervisor"]).json():
        if claim["status"] != "new":
            continue
        print(f"\nanalyzing {claim['claim_number']} ...")
        detail = client.post(f"/claims/{claim['id']}/analyze", headers=headers["supervisor"])
        body = detail.json()
        print(
            f"  HTTP {detail.status_code}  status={body['status']}  policy={body['policy_status']}"
        )
        if body["status_reason"]:
            print(f"  reason: {body['status_reason']}")
        print(f"  flags: {[f['action'] + ':' + f['rule_id'] for f in body['flags']]}")
        print(f"  citations: {[f['citation'] for f in body['policy_findings']]}")
        t = body["telemetry"]
        print(
            f"  calls={t['calls']} tokens={t['tokens_in']}/{t['tokens_out']}"
            f" latency={t['latency_ms']}ms cost=${t['cost_usd']:.5f}"
        )

    print("\nmetrics:", client.get("/metrics", headers=headers["supervisor"]).json())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
