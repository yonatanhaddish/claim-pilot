"""Phone call → saved call + claim (channel 'voice') → Phase 6 pipeline.

Uses synthetic transcripts, as recorded at the end of a call; no live call, no
cost (fake LLM + embeddings). Rolled back like every DB test.
"""

from datetime import UTC, datetime, timedelta

import psycopg

from app.llm import FakeEmbedder, FakeProvider
from app.pipeline import AnalysisServices
from app.voice.store import (
    CallRecord,
    finalize_call,
    find_policy_phone,
    policy_vehicle,
    register_claim,
)
from tests.db.test_api import FINDINGS, NoCommit
from tests.fixtures import valid_extraction

EN_TRANSCRIPT = """Agent: Hello, you've reached ClaimPilot. I'm an AI assistant.
Caller: Hi. Yesterday around 5:30pm I was stopped at a light on Queen St W in Toronto.
Caller: Then another car rear-ended me.
Agent: I'm sorry to hear that. Was anyone hurt?
Caller: Nobody was hurt. Police attended and gave me a report number.
Caller: My 2019 Honda Civic has a smashed rear bumper and the trunk won't close.
Caller: The body shop quoted about $3,800.
Agent: Let me read that back. Is that correct?
Caller: Yes, that's right."""

FR_TRANSCRIPT = """Agent: Bonjour, vous êtes bien chez ClaimPilot. Je suis un assistant virtuel.
Caller: Bonjour, une voiture m'a embouti par l'arrière hier sur la rue Sainte-Catherine.
Caller: J'ai mal au cou.
Agent: Je vous mets en relation avec une personne."""


def services() -> AnalysisServices:
    # The fake extraction quotes phrases the caller really said in EN_TRANSCRIPT.
    # Script: extraction, then policy findings (the voice step itself isn't an LLMProvider call).
    return AnalysisServices(
        provider=FakeProvider([valid_extraction(), FINDINGS]),
        embedder=FakeEmbedder(),
        match_threshold=0.1,
    )


def record(transcript: str, **kwargs: object) -> CallRecord:
    now = datetime.now(UTC)
    data: dict = {
        "call_sid": f"CA-test-{now.timestamp()}",
        "transcript": transcript,
        "started_at": now - timedelta(minutes=3),
        "ended_at": now,
    }
    data.update(kwargs)
    return CallRecord(**data)


def add_policy(db: psycopg.Connection) -> str:
    row = db.execute(
        "insert into public.insured_policies (policy_number, holder_name, postal_code, phone,"
        " province, effective_from, effective_to) values ('AUT-9999-0001', 'Test Holder',"
        " 'M5V 2T6', '+14165559999', 'ON', '2026-01-01', '2026-12-31') returning id"
    ).fetchone()
    assert row is not None
    return row[0]


def test_identity_lookup_by_name_phone_and_province(db: psycopg.Connection) -> None:
    policy_id = add_policy(db)
    # speech-to-text formatting varies: spacing, dashes, "Ontario" vs "ON", a letter off
    assert find_policy_phone(db, "test holder", "(416) 555-9999", "Ontario") == (
        policy_id,
        "+14165559999",
    )
    assert find_policy_phone(db, "Test Holdr", "416 555 9999", "ON") is not None
    assert find_policy_phone(db, "Test Holder", "416 555 9999", "Quebec") is None  # province
    assert find_policy_phone(db, "Other Person", "416 555 9999", "ON") is None  # name
    assert find_policy_phone(db, "Test Holder", "416 555 0000", "ON") is None  # phone
    assert find_policy_phone(db, "", "", "") is None


def test_demo_policies_have_synthetic_phones(db: psycopg.Connection) -> None:
    rows = db.execute(
        "select phone, province from public.insured_policies where policy_number = 'AUT-4821-0093'"
    ).fetchall()
    for phone, province in rows:  # present once seeded/migrated
        assert phone.startswith("+1") and "555" in phone and province == "ON"


def test_verified_call_links_the_claim_to_the_callers_policy(db: psycopg.Connection) -> None:
    policy_id = add_policy(db)
    claim_id = finalize_call(
        NoCommit(db),  # type: ignore[arg-type]
        record(EN_TRANSCRIPT, identity_verified=True, insured_policy_id=policy_id),
        None,
    )
    linked = db.execute(
        "select insured_policy_id from public.claims where id = %s", (claim_id,)
    ).fetchone()
    assert linked == (policy_id,)


def test_call_becomes_an_analyzed_voice_claim(
    db: psycopg.Connection, policies_ingested: str
) -> None:
    claim_id = finalize_call(
        NoCommit(db),  # type: ignore[arg-type]
        record(EN_TRANSCRIPT, tokens_in=4000, tokens_out=2000, cost_usd=0.08, model="rt-mini"),
        services(),
    )
    assert claim_id is not None
    claim = db.execute(
        "select channel::text, status::text, raw_text from public.claims where id = %s", (claim_id,)
    ).fetchone()
    assert claim is not None
    assert claim[0] == "voice" and claim[1] == "analyzed"
    assert claim[2] == EN_TRANSCRIPT  # the adjuster sees the whole call
    call = db.execute(
        "select escalated, transcript, cost_usd from public.call_sessions where claim_id = %s",
        (claim_id,),
    ).fetchone()
    assert call is not None and call[0] is False and call[1] == EN_TRANSCRIPT
    steps = {
        row[0]
        for row in db.execute(
            "select step from public.llm_calls where claim_id = %s", (claim_id,)
        ).fetchall()
    }
    assert "voice" in steps and "extraction" in steps  # the call's cost is counted too


def test_claim_number_given_during_the_call_is_the_one_analyzed(db: psycopg.Connection) -> None:
    claim_id, number = register_claim(db, "Caller: partial transcript", None)
    assert number.startswith("CP-")
    finalize_call(NoCommit(db), record(EN_TRANSCRIPT, claim_id=claim_id), None)  # type: ignore[arg-type]
    text = db.execute("select raw_text from public.claims where id = %s", (claim_id,)).fetchone()
    assert text == (EN_TRANSCRIPT,)  # partial text replaced by the full call


def test_escalated_french_call_is_audited(db: psycopg.Connection) -> None:
    claim_id = finalize_call(
        NoCommit(db),  # type: ignore[arg-type]
        record(
            FR_TRANSCRIPT, escalation_reason="injury", summary="Rear-ended; caller's neck hurts."
        ),
        None,  # no analysis needed for this check
    )
    assert claim_id is not None
    event = db.execute(
        "select after from public.review_events where claim_id = %s and action = 'escalated'",
        (claim_id,),
    ).fetchone()
    assert event is not None and event[0]["reason"] == "injury"
    assert "neck" in event[0]["summary"]
    call = db.execute(
        "select escalated, reason from public.call_sessions where claim_id = %s", (claim_id,)
    ).fetchone()
    assert call == (True, "injury")


def test_hang_up_during_greeting_saves_the_call_but_no_claim(db: psycopg.Connection) -> None:
    claims_before = db.execute("select count(*) from public.claims").fetchone()
    rec = record("Agent: Hello, you've reached ClaimPilot.")
    assert finalize_call(NoCommit(db), rec, None) is None  # type: ignore[arg-type]
    assert db.execute("select count(*) from public.claims").fetchone() == claims_before
    saved = db.execute(
        "select claim_id from public.call_sessions where call_sid = %s", (rec.call_sid,)
    ).fetchone()
    assert saved == (None,)


def test_vehicle_on_policy_for_the_yes_no_question(db: psycopg.Connection) -> None:
    policy_id = add_policy(db)
    assert policy_vehicle(db, policy_id) is None  # this test policy has no vehicle
    db.execute(
        "update public.insured_policies set vehicle_year = 2019, vehicle_make = 'Honda',"
        " vehicle_model = 'Civic' where id = %s",
        (policy_id,),
    )
    assert policy_vehicle(db, policy_id) == "2019 Honda Civic"
