"""Database side of a phone call: identity check, claim number, saving the call.

During the call (sync functions, run in a thread by app/voice/routes.py):
    identity_matches   policy number + postal code against the synthetic insured policies
    register_claim     creates the claim (channel 'voice') so the caller hears a real number

After the call:
    finalize_call      saves call_sessions (transcript, escalation, summary, cost),
                       puts the full transcript on the claim, logs an 'escalated'
                       audit event if needed, then runs the normal Phase 6 pipeline
                       (mask → extract → rules → policy wording)
"""

import re
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

import psycopg

from app.pipeline import AnalysisServices, add_event, analyze_claim, create_claim

PROMPT_NAME = "voice_agent_v2"  # the agent's prompt in prompts/; logged with each call's cost


def _norm(value: str) -> str:
    """'aut 4821-0093' → 'AUT48210093', 'm5v2t6' → 'M5V2T6' (speech is messy)."""
    return re.sub(r"[^A-Z0-9]", "", value.upper())


def identity_matches(conn: psycopg.Connection, policy_number: str, postal_code: str) -> bool:
    """Simulated identity check. Never returns any policy data to the caller."""
    if not _norm(policy_number) or not _norm(postal_code):
        return False
    row = conn.execute(
        "select 1 from public.insured_policies"
        " where regexp_replace(upper(policy_number), '[^A-Z0-9]', '', 'g') = %s"
        "   and regexp_replace(upper(coalesce(postal_code, '')), '[^A-Z0-9]', '', 'g') = %s",
        (_norm(policy_number), _norm(postal_code)),
    ).fetchone()
    return row is not None


def staff_id_for_email(conn: psycopg.Connection, email: str | None) -> UUID | None:
    if not email:
        return None
    row = conn.execute(
        "select p.id from public.profiles p join auth.users u on u.id = p.id where u.email = %s",
        (email,),
    ).fetchone()
    return row[0] if row else None


def register_claim(
    conn: psycopg.Connection, transcript: str, assignee_email: str | None
) -> tuple[UUID, str]:
    """Create the claim mid-call. The caller commits."""
    claim_id = create_claim(
        conn, transcript or "(phone call)", "voice", None, staff_id_for_email(conn, assignee_email)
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
        claim_id, _ = register_claim(conn, record.transcript, assignee_email)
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
