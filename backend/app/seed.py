"""Demo data: 2 staff accounts (one per role), 3 insured policies, 3 synthetic claims.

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

# Synthetic insured policies; each demo claim's text quotes one of these numbers.
DEMO_POLICIES = [
    {
        "policy_number": "AUT-4821-0093",
        "holder_name": "Jordan Rivera",
        "postal_code": "M5V 2T6",
        "phone": "+14165550193",
        "province": "ON",
        "effective_from": "2026-03-01",
        "effective_to": "2027-02-28",
        "vehicle_year": 2019,
        "vehicle_make": "Honda",
        "vehicle_model": "Civic",
    },
    {
        "policy_number": "AUT-7710-2245",
        "holder_name": "Priya Nair",
        "postal_code": "M4C 1B5",
        "phone": "+14165550245",
        "province": "ON",
        "effective_from": "2026-06-15",
        "effective_to": "2027-06-14",
        "vehicle_year": 2021,
        "vehicle_make": "Toyota",
        "vehicle_model": "RAV4",
    },
    {
        "policy_number": "AUT-3302-5518",
        "holder_name": "Sam Tran",
        "postal_code": "K1N 6N5",
        "phone": "+16135550518",
        "province": "ON",
        "effective_from": "2026-01-01",
        "effective_to": "2026-12-31",
        "vehicle_year": 2017,
        "vehicle_make": "Mazda",
        "vehicle_model": "CX-5",
    },
]

# assigned_to refers to a DemoUser.key, or None for an unassigned claim (which
# only a supervisor can see, useful for demoing RLS).
DEMO_CLAIMS = [
    {
        "claim_number": "CP-DEMO-001",
        "channel": "web",
        "assigned_to": "adjuster",
        "policy_number": "AUT-4821-0093",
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
        "policy_number": "AUT-7710-2245",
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
        "policy_number": "AUT-3302-5518",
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


def set_auth_password(
    http: httpx.Client, supabase_url: str, secret_key: str, user_id: str, password: str
) -> None:
    """Change an existing auth user's password (Auth admin API: PUT /admin/users/{id})."""
    response = http.put(
        f"{supabase_url.rstrip('/')}/auth/v1/admin/users/{user_id}",
        headers=_admin_headers(secret_key),
        json={"password": password},
    )
    if response.status_code != 200:
        # Don't echo the request: it contains the password.
        raise RuntimeError(f"Updating the password failed: HTTP {response.status_code}")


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

        policy_ids: dict[str, str] = {}
        for policy in DEMO_POLICIES:
            # Upsert keeps the demo policies in sync with this file.
            row = conn.execute(
                """
                insert into public.insured_policies
                  (policy_number, holder_name, postal_code, phone, province,
                   effective_from, effective_to, vehicle_year, vehicle_make, vehicle_model)
                values (%(policy_number)s, %(holder_name)s, %(postal_code)s,
                        %(phone)s, %(province)s,
                        %(effective_from)s, %(effective_to)s,
                        %(vehicle_year)s, %(vehicle_make)s, %(vehicle_model)s)
                on conflict (policy_number) do update set
                  holder_name = excluded.holder_name, postal_code = excluded.postal_code,
                  phone = excluded.phone, province = excluded.province,
                  effective_from = excluded.effective_from, effective_to = excluded.effective_to,
                  vehicle_year = excluded.vehicle_year, vehicle_make = excluded.vehicle_make,
                  vehicle_model = excluded.vehicle_model
                returning id
                """,
                policy,
            ).fetchone()
            assert row is not None
            policy_ids[policy["policy_number"]] = row[0]

        inserted = 0
        for claim in DEMO_CLAIMS:
            assigned = user_ids[claim["assigned_to"]] if claim["assigned_to"] else None
            policy_id = policy_ids[claim["policy_number"]]
            new = conn.execute(
                """
                insert into public.claims
                  (claim_number, channel, raw_text, assigned_to, insured_policy_id)
                values (%s, %s, %s, %s, %s)
                on conflict (claim_number) do nothing
                returning id
                """,
                (claim["claim_number"], claim["channel"], claim["raw_text"], assigned, policy_id),
            ).fetchone()
            # Claims seeded before migration 0600 had no policy link yet.
            conn.execute(
                "update public.claims set insured_policy_id = %s"
                " where claim_number = %s and insured_policy_id is null",
                (policy_id, claim["claim_number"]),
            )
            if new is not None:
                inserted += 1
                # Every claim starts its audit trail at creation (actor null = system).
                conn.execute(
                    "insert into public.review_events (claim_id, actor_id, action, after)"
                    " values (%s, null, 'created', %s)",
                    (new[0], Jsonb({"status": "new", "source": "seed"})),
                )
    return {"users": len(user_ids), "policies": len(policy_ids), "claims_inserted": inserted}
