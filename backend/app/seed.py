"""Demo data: 2 staff accounts (one per role) and 3 synthetic claims.

Idempotent: running it twice changes nothing the second time.

Two steps, because Supabase splits users across two systems:
1. Auth users are created through the Supabase Auth *admin API* (that's what
   hashes the password and makes the login work). Needs SUPABASE_SECRET_KEY.
2. Roles and claims are written straight to Postgres. Needs DATABASE_URL.

All names, plates, phone numbers and policy numbers below are made up.
"""

from dataclasses import dataclass

import httpx
import psycopg
from psycopg.types.json import Jsonb


@dataclass(frozen=True)
class DemoUser:
    key: str  # local alias used to assign claims
    email_local_part: str
    full_name: str
    role: str  # 'adjuster' | 'supervisor'


DEMO_USERS = [
    DemoUser("adjuster", "adjuster", "Demo Adjuster", "adjuster"),
    DemoUser("supervisor", "supervisor", "Demo Supervisor", "supervisor"),
]

# assigned_to refers to a DemoUser.key, or None for an unassigned claim (which
# only a supervisor can see, useful for demoing RLS).
DEMO_CLAIMS = [
    {
        "claim_number": "CP-DEMO-001",
        "channel": "web",
        "assigned_to": "adjuster",
        "raw_text": (
            "Hi, this is Jordan Rivera, policy AUT-4821-0093. Yesterday around 5:30pm I was "
            "stopped at a red light on Queen St W in Toronto when another car rear-ended me. "
            "My 2019 Honda Civic (plate CBRT 482) has a smashed rear bumper and the trunk "
            "won't close. Nobody was hurt. Police attended and gave me a report number. "
            "The body shop quoted about $3,800. Call me at 416-555-0142."
        ),
    },
    {
        "claim_number": "CP-DEMO-002",
        "channel": "voice",
        "assigned_to": "adjuster",
        "raw_text": (
            "Caller Priya Nair, policy AUT-7710-2245, postal code M4C 1B5. On Hwy 401 near "
            "Kennedy Rd this morning a pickup merged into her lane and hit the driver side of "
            "her 2021 Toyota RAV4. She says her neck and shoulder hurt and she is going to a "
            "walk-in clinic. Other driver stopped and exchanged details. Police not called yet."
        ),
    },
    {
        "claim_number": "CP-DEMO-003",
        "channel": "web",
        "assigned_to": None,
        "raw_text": (
            "my car got stolen from the driveway overnight!! 2017 Mazda CX-5 grey, plate "
            "BXKP 117. noticed at 7am. already called ottawa police, they gave me an "
            "occurrence #. email me at sam.t@example.com, policy AUT-3302-5518"
        ),
    },
]


def email_for(user: DemoUser, domain: str) -> str:
    return f"{user.email_local_part}@{domain}"


def _admin_headers(secret_key: str) -> dict[str, str]:
    # New sb_secret_ keys go in the `apikey` header only. A legacy service_role
    # key is a JWT ("eyJ..."), which also needs an Authorization bearer header.
    headers = {"apikey": secret_key}
    if secret_key.startswith("eyJ"):
        headers["Authorization"] = f"Bearer {secret_key}"
    return headers


def ensure_auth_user(
    http: httpx.Client,
    supabase_url: str,
    secret_key: str,
    email: str,
    password: str,
    full_name: str,
) -> bool:
    """Create the auth user if missing. Returns True if created, False if it existed."""
    response = http.post(
        f"{supabase_url.rstrip('/')}/auth/v1/admin/users",
        headers=_admin_headers(secret_key),
        json={
            "email": email,
            "password": password,
            "email_confirm": True,  # demo accounts: skip the confirmation email
            "user_metadata": {"full_name": full_name},
        },
    )
    if response.status_code in (200, 201):
        return True
    body = response.json() if response.content else {}
    if response.status_code == 422 and body.get("error_code") == "email_exists":
        return False
    raise RuntimeError(
        f"Creating auth user {email} failed: HTTP {response.status_code} {response.text[:300]}"
    )


def seed_database(conn: psycopg.Connection, emails: dict[str, str]) -> dict[str, int]:
    """Set roles and insert demo claims. `emails` maps DemoUser.key → email.

    Returns counts of what was newly inserted, for the CLI to print.
    """
    user_ids: dict[str, str] = {}
    with conn.transaction():
        for user in DEMO_USERS:
            row = conn.execute(
                "select id from auth.users where email = %s", (emails[user.key],)
            ).fetchone()
            if row is None:
                raise RuntimeError(f"Auth user {emails[user.key]} not found; create it first")
            user_ids[user.key] = row[0]
            # Upsert covers users created before the profile trigger existed.
            conn.execute(
                """
                insert into public.profiles (id, full_name, role)
                values (%s, %s, %s)
                on conflict (id) do update
                  set full_name = excluded.full_name, role = excluded.role
                """,
                (row[0], user.full_name, user.role),
            )

        inserted = 0
        for claim in DEMO_CLAIMS:
            assigned = user_ids[claim["assigned_to"]] if claim["assigned_to"] else None
            new = conn.execute(
                """
                insert into public.claims (claim_number, channel, raw_text, assigned_to)
                values (%s, %s, %s, %s)
                on conflict (claim_number) do nothing
                returning id
                """,
                (claim["claim_number"], claim["channel"], claim["raw_text"], assigned),
            ).fetchone()
            if new is not None:
                inserted += 1
                # Every claim starts its audit trail at creation (actor null = system).
                conn.execute(
                    "insert into public.review_events (claim_id, actor_id, action, after)"
                    " values (%s, null, 'created', %s)",
                    (new[0], Jsonb({"status": "new", "source": "seed"})),
                )
    return {"users": len(user_ids), "claims_inserted": inserted}
