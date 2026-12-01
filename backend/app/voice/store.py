"""Database side of a phone call: identity check, claim number, saving the call.

During the call (sync functions, run in a thread by app/voice/routes.py):
    find_policy_phone  full name + phone + province against the synthetic insured policies
                       (the code itself is sent and checked by Twilio Verify, app/voice/otp.py)
    register_claim     creates the claim (channel 'voice') so the caller hears a real number

After the call:
    finalize_call      saves call_sessions (transcript, escalation, summary, cost),
                       puts the full transcript on the claim, logs an 'escalated'
                       audit event if needed, then runs the normal Phase 6 pipeline
                       (mask → extract → rules → policy wording)
"""

import re
import unicodedata
from dataclasses import dataclass
from datetime import UTC, datetime
from difflib import SequenceMatcher
from uuid import UUID

import psycopg

from app.pipeline import AnalysisServices, add_event, analyze_claim, create_claim

PROMPT_NAME = "voice_agent_v5"  # the agent's prompt in prompts/; logged with each call's cost


PROVINCES = {
    "AB": ["alberta"],
    "BC": ["british columbia", "colombie britannique"],
    "MB": ["manitoba"],
    "NB": ["new brunswick", "nouveau brunswick"],
    "NL": ["newfoundland", "newfoundland and labrador", "terre neuve", "terre neuve et labrador"],
    "NS": ["nova scotia", "nouvelle ecosse"],
    "NT": ["northwest territories", "territoires du nord ouest"],
    "NU": ["nunavut"],
    "ON": ["ontario"],
    "PE": ["prince edward island", "pei", "ile du prince edouard"],
    "QC": ["quebec"],
    "SK": ["saskatchewan"],
    "YT": ["yukon"],
}
NAME_SIMILARITY = 0.85  # speech-to-text slips ("Jordon Riviera") still match; other names don't


def _plain(text: str) -> str:
    """'  Québec ' → 'quebec', 'Jean-Luc' → 'jean luc' (accents, case, punctuation ignored)."""
    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", ascii_text.lower()).split())


def province_code(text: str) -> str | None:
    """'Ontario', 'ON', 'on.' → 'ON'; 'Québec' → 'QC'; unknown → None."""
    plain = _plain(text)
    for code, names in PROVINCES.items():
        if plain == code.lower() or plain in names:
            return code
    return None


def phone_digits(text: str) -> str:
    """'(416) 555-0193', '+1 416 555 0193', 'four one six...' as digits → '4165550193'."""
    digits = re.sub(r"\D", "", text)
    return digits[-10:] if len(digits) >= 10 else ""


def names_match(said: str, on_file: str) -> bool:
    a, b = _plain(said), _plain(on_file)
    return bool(a) and SequenceMatcher(None, a, b).ratio() >= NAME_SIMILARITY


def find_policy_phone(
    conn: psycopg.Connection, full_name: str, phone: str, province: str
) -> tuple[UUID, str] | None:
    """(policy id, phone on file) if name + phone + province match an insured policy.

    Step 1 of the voice identity check; step 2 texts a code to that phone. The
    policy id links the claim to the policy (so the coverage rules run); nothing
    from the policy is ever said back to the caller.
    """
    digits, code = phone_digits(phone), province_code(province)
    if not digits or not code:
        return None
    rows = conn.execute(
        "select id, holder_name, phone from public.insured_policies"
        " where right(regexp_replace(coalesce(phone, ''), '\\D', '', 'g'), 10) = %s"
        "   and province = %s",
        (digits, code),
    ).fetchall()
    for policy_id, holder_name, phone_on_file in rows:
        if names_match(full_name, holder_name):
            return policy_id, phone_on_file
    return None


def policy_vehicle(conn: psycopg.Connection, insured_policy_id: UUID) -> str | None:
    """'2019 Honda Civic': only said to a caller who already passed the code check."""
    row = conn.execute(
        "select vehicle_year, vehicle_make, vehicle_model from public.insured_policies"
        " where id = %s",
        (insured_policy_id,),
    ).fetchone()
    if row is None:
        return None
    return " ".join(str(part) for part in row if part) or None


def staff_id_for_email(conn: psycopg.Connection, email: str | None) -> UUID | None:
    if not email:
        return None
    row = conn.execute(
        "select p.id from public.profiles p join auth.users u on u.id = p.id where u.email = %s",
        (email,),
    ).fetchone()
    return row[0] if row else None


def register_claim(
    conn: psycopg.Connection,
    transcript: str,
    assignee_email: str | None,
    insured_policy_id: UUID | None = None,
) -> tuple[UUID, str]:
    """Create the claim mid-call, linked to the caller's verified policy. The caller commits."""
    claim_id = create_claim(
        conn, transcript or "(phone call)", "voice", None, staff_id_for_email(conn, assignee_email)
    )
    if insured_policy_id is not None:
        conn.execute(
            "update public.claims set insured_policy_id = %s where id = %s",
            (insured_policy_id, claim_id),
        )
    row = conn.execute(
        "select claim_number from public.claims where id = %s", (claim_id,)
    ).fetchone()
    assert row is not None
    return claim_id, row[0]


@dataclass
class CallRecord:
    call_sid: str
    transcript: str
    started_at: datetime
    ended_at: datetime
    claim_id: UUID | None = None
    identity_verified: bool = False
    insured_policy_id: UUID | None = None  # set only once the caller passed the code check
    escalation_reason: str | None = None
    summary: str | None = None
    model: str = "unknown"
    tokens_in: int = 0
    tokens_out: int = 0
    cost_usd: float = 0.0


def caller_spoke(transcript: str) -> bool:
    return any(line.startswith("Caller:") and line[7:].strip() for line in transcript.splitlines())


def finalize_call(
    conn: psycopg.Connection,
    record: CallRecord,
    services: AnalysisServices | None,
    assignee_email: str | None = None,
) -> UUID | None:
    """Save the call and (if the caller said anything) analyze its claim. Commits.

    Returns the claim id, or None for a call with nothing to file (e.g. hung up
    during the greeting). Analysis is skipped when `services` is None.
    """
    claim_id = record.claim_id
    if claim_id is None and caller_spoke(record.transcript):
        claim_id, _ = register_claim(
            conn, record.transcript, assignee_email, record.insured_policy_id
        )
    if claim_id is not None:
        # The claim text becomes the FULL call transcript (it was a partial one mid-call).
        conn.execute(
            "update public.claims set raw_text = %s where id = %s and status = 'new'",
            (record.transcript, claim_id),
        )
        if record.escalation_reason:
            add_event(
                conn,
                claim_id,
                None,
                "escalated",
                after={"reason": record.escalation_reason, "summary": record.summary},
            )
        if record.tokens_in or record.tokens_out:
            # latency 0: the call's length isn't AI latency (it's in call_sessions).
            conn.execute(
                "insert into public.llm_calls (claim_id, step, model, prompt_version,"
                " tokens_in, tokens_out, latency_ms, cost_usd)"
                " values (%s, 'voice', %s, %s, %s, %s, 0, %s)",
                (
                    claim_id,
                    record.model,
                    PROMPT_NAME,
                    record.tokens_in,
                    record.tokens_out,
                    record.cost_usd,
                ),
            )
    conn.execute(
        """
        insert into public.call_sessions
          (call_sid, claim_id, transcript, escalated, reason, summary, identity_verified,
           started_at, ended_at, cost_usd)
        values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        on conflict (call_sid) do nothing
        """,
        (
            record.call_sid,
            claim_id,
            record.transcript,
            record.escalation_reason is not None,
            record.escalation_reason,
            record.summary,
            record.identity_verified,
            record.started_at,
            record.ended_at,
            round(record.cost_usd, 6),
        ),
    )
    conn.commit()
    if claim_id is not None and services is not None:
        analyze_claim(conn, claim_id, services)
        conn.commit()
    return claim_id


def utc_now() -> datetime:
    return datetime.now(UTC)
