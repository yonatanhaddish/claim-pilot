"""The whole API, end to end, against the Supabase test project.

Real: token verification (locally generated ES256 key), role lookup, SQL,
pipeline, audit log. Fake: the LLM and embeddings (scripted, no cost).
Everything runs in the test's transaction and is rolled back; the endpoints'
conn.commit() is turned into a no-op for that reason.
"""

import uuid
from collections.abc import Callable, Iterator
from datetime import date
from typing import Any

import psycopg
import pytest
from fastapi.testclient import TestClient

from app.auth import TokenVerifier
from app.config import Settings
from app.db import get_db
from app.llm import FakeEmbedder, FakeProvider, LLMError
from app.main import create_app
from tests.db.conftest import make_claim, make_supervisor, make_user
from tests.fixtures import CLAIM_TEXT, valid_extraction
from tests.test_auth import ISSUER, PRIVATE_KEY, make_token

FINDINGS = {
    "findings": [
        {
            "citation": "CP-AUTO 7.2",
            "quote": "including a rear-end collision",
            "relevance": "The claim describes a rear-end collision, which this section names.",
            "adjuster_check": "Confirm photos and the repair estimate.",
        }
    ]
}


class NoCommit:
    """Wraps the test connection: endpoints may call commit(), the test still rolls back."""

    def __init__(self, conn: psycopg.Connection) -> None:
        self._conn = conn

    def commit(self) -> None:
        pass

    def __getattr__(self, name: str) -> Any:
        return getattr(self._conn, name)


@pytest.fixture
def env(db: psycopg.Connection, policies_ingested: str) -> dict[str, Any]:
    """Two adjusters, a supervisor and the demo insured policy (policies pre-ingested)."""
    db.execute(
        "insert into public.insured_policies (policy_number, holder_name, postal_code,"
        " effective_from, effective_to, vehicle_year, vehicle_make, vehicle_model)"
        " values ('AUT-4821-0093', 'Jordan Rivera', 'M5V 2T6', '2026-03-01', '2027-02-28',"
        " 2019, 'Honda', 'Civic') on conflict (policy_number) do nothing"
    )
    return {
        "adjuster": make_user(db),
        "other_adjuster": make_user(db),
        "supervisor": make_supervisor(db),
    }


ClientFactory = Callable[..., TestClient]


@pytest.fixture
def client_for(db: psycopg.Connection) -> Iterator[ClientFactory]:
    """client_for(script) → a TestClient whose fake LLM answers from `script`."""

    def make(script: list | None = None) -> TestClient:
        settings = Settings(
            _env_file=None,  # type: ignore[call-arg]
            llm_provider="fake",
            rag_match_threshold=0.1,  # fake bag-of-words embeddings score lower
            senior_review_threshold_cad=10_000,
        )
        app = create_app(
            settings,
            provider=FakeProvider(script or []),
            embedder=FakeEmbedder(),
            verifier=TokenVerifier(ISSUER, lambda _t: PRIVATE_KEY.public_key()),
        )

        def test_db() -> Iterator[Any]:
            yield NoCommit(db)

        app.dependency_overrides[get_db] = test_db
        return TestClient(app)

    yield make


def auth(user_id: uuid.UUID) -> dict[str, str]:
    return {"Authorization": f"Bearer {make_token(sub=str(user_id))}"}


def create(client: TestClient, user_id: uuid.UUID, **body: Any) -> Any:
    response = client.post("/claims", json={"text": CLAIM_TEXT, **body}, headers=auth(user_id))
    assert response.status_code == 201, response.text
    return response.json()


# --- authentication ------------------------------------------------------------------


def test_requests_without_valid_token_are_rejected(client_for: ClientFactory, env: dict) -> None:
    client = client_for()
    assert client.get("/claims").status_code == 401
    bad = {"Authorization": "Bearer not-a-jwt"}
    assert client.get("/claims", headers=bad).status_code == 401


def test_valid_token_without_staff_profile_is_forbidden(
    client_for: ClientFactory, env: dict
) -> None:
    response = client_for().get("/claims", headers=auth(uuid.uuid4()))
    assert response.status_code == 403


def test_me_returns_role_from_profile(client_for: ClientFactory, env: dict) -> None:
    client = client_for()
    me = client.get("/me", headers=auth(env["adjuster"])).json()
    assert me["id"] == str(env["adjuster"]) and me["role"] == "adjuster"
    me = client.get("/me", headers=auth(env["supervisor"])).json()
    assert me["role"] == "supervisor"


# --- create + analyze --------------------------------------------------------------------


def test_create_runs_full_pipeline_and_saves_everything(
    client_for: ClientFactory, env: dict, db: psycopg.Connection
) -> None:
    client = client_for([valid_extraction(), FINDINGS])
    claim = create(client, env["adjuster"])

    assert claim["status"] == "analyzed"
    assert claim["claim_number"].startswith("CP-")
    assert claim["assigned_to"] == str(env["adjuster"])
    assert claim["policy_status"] == "ok"
    # PII masked in what the AI saw; real values restored for the adjuster.
    assert "416-555-0142" not in claim["masked_text"]
    assert claim["extraction"]["fields"]["incident_type"]["value"] == "rear_end"
    assert claim["extraction"]["edited_by_adjuster"] is False
    # Policy found from the text, rules ran, findings cited.
    assert claim["insured_policy"]["policy_number"] == "AUT-4821-0093"
    assert len(claim["rule_results"]) == 7
    assert claim["flags"] == []
    assert [f["citation"] for f in claim["policy_findings"]] == ["CP-AUTO 7.2"]
    # Audit trail + telemetry (extraction, embedding, findings).
    assert [e["action"] for e in claim["events"]] == ["created", "analyzed"]
    assert claim["events"][0]["actor_id"] == str(env["adjuster"])
    assert claim["telemetry"]["calls"] == 3
    steps = db.execute(
        "select step from public.llm_calls where claim_id = %s order by id", (claim["id"],)
    ).fetchall()
    assert [s[0] for s in steps] == ["extraction", "embedding", "policy_findings"]


def test_ai_failure_saves_claim_as_needs_manual_review(
    client_for: ClientFactory, env: dict
) -> None:
    client = client_for([LLMError("timeout"), "not json"])
    claim = create(client, env["adjuster"])
    assert claim["status"] == "needs_manual_review"
    assert "Extraction failed" in claim["status_reason"]
    assert claim["extraction"] is None
    assert claim["telemetry"]["calls"] == 1  # the call that returned bad JSON is logged


def test_unexpected_error_never_crashes(
    client_for: ClientFactory, env: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    def boom(*args: Any, **kwargs: Any) -> Any:
        raise RuntimeError("database hiccup")

    monkeypatch.setattr("app.pipeline.run_rules", boom)
    claim = create(client_for([valid_extraction(), FINDINGS]), env["adjuster"])
    assert claim["status"] == "needs_manual_review"
    assert "RuntimeError" in claim["status_reason"]
    assert claim["rule_results"] == [] and claim["policy_findings"] == []
    assert claim["telemetry"]["calls"] == 0  # partial analysis rolled back


def test_injury_and_big_estimate_raise_flags(client_for: ClientFactory, env: dict) -> None:
    data = valid_extraction(
        injuries_reported={"value": True, "confidence": 0.9, "evidence": "Nobody was hurt."},
        estimated_repair_cost={
            "value": 25000,
            "confidence": 0.8,
            "evidence": "The body shop quoted about $3,800",
        },
    )
    claim = create(client_for([data, FINDINGS]), env["adjuster"])
    assert [f["action"] for f in claim["flags"]] == ["priority_handling", "senior_review"]
    assert claim["status"] == "analyzed"  # flags are work items, not failures
    # the queue shows the flag types, most urgent first
    assert claim["flag_actions"] == ["priority_handling", "senior_review"]
    client = client_for()
    listed = client.get("/claims", headers=auth(env["adjuster"])).json()
    row = next(c for c in listed if c["id"] == claim["id"])
    assert row["flag_actions"] == ["priority_handling", "senior_review"]
    assert row["flag_count"] == 2


# --- roles ---------------------------------------------------------------------------------


def test_adjusters_see_only_their_claims_supervisors_see_all(
    client_for: ClientFactory, env: dict, db: psycopg.Connection
) -> None:
    client = client_for([valid_extraction(), FINDINGS])
    mine = create(client, env["adjuster"])
    unassigned = make_claim(db, assigned_to=None)

    own = client.get("/claims", headers=auth(env["adjuster"])).json()
    assert [c["id"] for c in own] == [mine["id"]]
    assert client.get("/claims", headers=auth(env["other_adjuster"])).json() == []
    everything = {c["id"] for c in client.get("/claims", headers=auth(env["supervisor"])).json()}
    assert {mine["id"], str(unassigned)} <= everything

    # Someone else's claim is "not found", not "forbidden": existence isn't leaked.
    url = f"/claims/{mine['id']}"
    assert client.get(url, headers=auth(env["other_adjuster"])).status_code == 404
    assert client.get(url, headers=auth(env["supervisor"])).status_code == 200


def test_adjuster_cannot_assign_claims_to_others(client_for: ClientFactory, env: dict) -> None:
    response = client_for().post(
        "/claims",
        json={"text": CLAIM_TEXT, "assigned_to": str(env["other_adjuster"])},
        headers=auth(env["adjuster"]),
    )
    assert response.status_code == 403


def test_supervisor_can_assign(client_for: ClientFactory, env: dict) -> None:
    claim = create(
        client_for([valid_extraction(), FINDINGS]),
        env["supervisor"],
        assigned_to=str(env["adjuster"]),
    )
    assert claim["assigned_to"] == str(env["adjuster"])


def test_metrics_are_supervisor_only(client_for: ClientFactory, env: dict) -> None:
    client = client_for([valid_extraction(), FINDINGS, LLMError("x"), "bad"])
    create(client, env["adjuster"])
    create(client, env["adjuster"])  # this one fails → manual review
    assert client.get("/metrics", headers=auth(env["adjuster"])).status_code == 403
    m = client.get("/metrics", headers=auth(env["supervisor"])).json()
    assert m["analysis_runs"] >= 2
    assert 0 < m["manual_review_rate"] <= 1
    assert {s["step"] for s in m["by_step"]} >= {"extraction", "embedding", "policy_findings"}


# --- human review --------------------------------------------------------------------------


def review(client: TestClient, claim_id: str, user_id: uuid.UUID, **body: Any) -> Any:
    return client.post(f"/claims/{claim_id}/review", json=body, headers=auth(user_id))


def test_edit_creates_new_version_and_reruns_rules(client_for: ClientFactory, env: dict) -> None:
    client = client_for([valid_extraction(), FINDINGS])
    claim = create(client, env["adjuster"])

    response = review(
        client,
        claim["id"],
        env["adjuster"],
        action="edit",
        field_edits={"estimated_repair_cost": 12500},
        note="Updated estimate from the body shop",
    )
    assert response.status_code == 200, response.text
    edited = response.json()
    assert edited["status"] == "in_review"
    fields = edited["extraction"]["fields"]
    assert fields["estimated_repair_cost"]["value"] == 12500
    assert fields["estimated_repair_cost"]["evidence"] == "[entered by adjuster]"
    assert edited["extraction"]["edited_by_adjuster"] is True
    assert [f["action"] for f in edited["flags"]] == ["senior_review"]  # rules re-ran
    event = edited["events"][-1]
    assert event["action"] == "field_edited"
    assert event["before"]["fields"] == {"estimated_repair_cost": 3800}
    assert event["after"]["note"] == "Updated estimate from the body shop"


@pytest.mark.parametrize(
    ("edits", "status"),
    [({"nonsense": 1}, 422), ({"date_of_loss": "not a date"}, 422), ({}, 422)],
)
def test_invalid_edits_are_rejected(
    client_for: ClientFactory, env: dict, edits: dict, status: int
) -> None:
    client = client_for([valid_extraction(), FINDINGS])
    claim = create(client, env["adjuster"])
    response = review(client, claim["id"], env["adjuster"], action="edit", field_edits=edits)
    assert response.status_code == status


def test_comment_adds_a_note_without_changing_the_claim(
    client_for: ClientFactory, env: dict
) -> None:
    client = client_for([valid_extraction(), FINDINGS])
    claim = create(client, env["adjuster"])
    response = review(
        client, claim["id"], env["adjuster"], action="comment", note="Called the customer."
    )
    assert response.status_code == 200, response.text
    after = response.json()
    assert after["status"] == claim["status"]  # no status change
    assert after["extraction"] == claim["extraction"]  # no new field version
    last = after["events"][-1]
    assert last["action"] == "note_added" and last["after"]["note"] == "Called the customer."
    # a comment needs a note, and can't carry field changes
    assert review(client, claim["id"], env["adjuster"], action="comment").status_code == 422
    bad = review(
        client,
        claim["id"],
        env["adjuster"],
        action="comment",
        note="x",
        field_edits={"location": "Elsewhere"},
    )
    assert bad.status_code == 422


def test_approve_is_audited_and_final(client_for: ClientFactory, env: dict) -> None:
    client = client_for([valid_extraction(), FINDINGS])
    claim = create(client, env["adjuster"])
    response = review(client, claim["id"], env["adjuster"], action="approve", note="Looks good")
    assert response.status_code == 200
    approved = response.json()
    assert approved["status"] == "approved"
    event = approved["events"][-1]
    assert (event["action"], event["actor_id"]) == ("approved", str(env["adjuster"]))
    # Final: no more edits, approvals or re-analysis.
    assert review(client, claim["id"], env["adjuster"], action="approve").status_code == 409
    again = client.post(f"/claims/{claim['id']}/analyze", headers=auth(env["adjuster"]))
    assert again.status_code == 409


def test_senior_review_flag_needs_a_supervisor_to_approve(
    client_for: ClientFactory, env: dict
) -> None:
    big = valid_extraction(
        estimated_repair_cost={
            "value": 25000,
            "confidence": 0.8,
            "evidence": "The body shop quoted about $3,800",
        }
    )
    client = client_for([big, FINDINGS])
    claim = create(client, env["adjuster"])
    denied = review(client, claim["id"], env["adjuster"], action="approve")
    assert denied.status_code == 403
    ok = review(client, claim["id"], env["supervisor"], action="approve", note="Checked")
    assert ok.status_code == 200
    assert ok.json()["events"][-1]["after"]["open_flags"] == [
        "senior_review:repair_estimate_threshold"
    ]


def test_manual_review_claim_needs_a_note_to_approve(client_for: ClientFactory, env: dict) -> None:
    client = client_for([LLMError("down"), LLMError("down")])
    claim = create(client, env["adjuster"])
    assert claim["status"] == "needs_manual_review"
    assert review(client, claim["id"], env["adjuster"], action="approve").status_code == 422
    # The adjuster can fill the fields in by hand (starting from an empty draft) ...
    edited = review(
        client,
        claim["id"],
        env["adjuster"],
        action="edit",
        field_edits={"date_of_loss": "2026-11-23", "incident_type": "rear_end"},
    )
    assert edited.status_code == 200, edited.text
    # ... then approve with a note.
    ok = review(client, claim["id"], env["adjuster"], action="approve", note="Called claimant")
    assert ok.status_code == 200


def test_other_adjuster_cannot_review(client_for: ClientFactory, env: dict) -> None:
    client = client_for([valid_extraction(), FINDINGS])
    claim = create(client, env["adjuster"])
    response = review(client, claim["id"], env["other_adjuster"], action="approve")
    assert response.status_code == 404


def test_seeded_claim_can_be_analyzed_later(
    client_for: ClientFactory, env: dict, db: psycopg.Connection
) -> None:
    claim_id = make_claim(db, assigned_to=env["adjuster"])
    db.execute("update public.claims set raw_text = %s where id = %s", (CLAIM_TEXT, claim_id))
    client = client_for([valid_extraction(), FINDINGS])
    response = client.post(f"/claims/{claim_id}/analyze", headers=auth(env["adjuster"]))
    assert response.status_code == 200
    assert response.json()["status"] == "analyzed"
    assert date.fromisoformat(response.json()["created_at"][:10])
