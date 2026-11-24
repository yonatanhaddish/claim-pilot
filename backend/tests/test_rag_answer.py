"""Citation validation and the findings step, with FakeProvider (no DB, no API)."""

from typing import Any

from app.llm import FakeEmbedder, FakeProvider, LLMError
from app.rag.answer import (
    PolicyFinding,
    answer_policy_questions,
    claim_facts,
    draft_findings,
    finding_problems,
    validate_findings,
)
from app.rag.search import RetrievedChunk, claim_query
from app.schemas import ClaimExtraction
from tests.fixtures import valid_extraction

COLLISION = RetrievedChunk(
    "CP-AUTO",
    "7.2",
    "Collision or Upset Coverage",
    "This coverage pays for loss or damage to the automobile caused by collision with "
    "another object or by upset, including a rear-end collision.",
    0.62,
)
DCPD = RetrievedChunk(
    "CP-AUTO",
    "4.1",
    "Direct Compensation - Property Damage",
    "When your automobile is damaged in a collision with another automobile that is insured.",
    0.55,
)
CHUNKS = [COLLISION, DCPD]


def extraction() -> ClaimExtraction:
    return ClaimExtraction.model_validate(valid_extraction())


def finding(citation: str = "CP-AUTO 7.2", **overrides: Any) -> dict[str, Any]:
    data = {
        "citation": citation,
        "quote": "including a rear-end collision",
        "relevance": "The claim describes a rear-end collision, which this section names.",
        "adjuster_check": "Confirm the repair estimate and photos of the damage.",
    }
    data.update(overrides)
    return data


def output(*findings: dict[str, Any]) -> dict[str, Any]:
    return {"findings": list(findings)}


# --- query and prompt content: no personal details leave the system ---------------------


def test_claim_query_describes_the_claim_without_pii() -> None:
    query = claim_query(extraction())
    assert "rear-end collision" in query
    assert "bumper" in query
    for pii in ("Jordan", "Queen St", "AUT-4821", "416"):
        assert pii not in query


def test_claim_query_has_no_double_punctuation() -> None:
    data = valid_extraction(
        damage_description={"value": "Dented door.", "confidence": 0.9, "evidence": "x"}
    )
    query = claim_query(ClaimExtraction.model_validate(data))
    assert "Damage: Dented door. " in query and ".." not in query


def test_claim_query_is_empty_when_we_dont_know_what_happened() -> None:
    # Incident "other", no damage: side facts alone would match generic auto wording.
    unknown = {"value": None, "confidence": 0, "evidence": None}
    data = valid_extraction(
        incident_type={"value": "other", "confidence": 0.6, "evidence": "x"},
        damage_description=unknown,
        injuries_reported={"value": True, "confidence": 0.9, "evidence": "x"},
    )
    assert claim_query(ClaimExtraction.model_validate(data)) == ""


def test_claim_query_uses_damage_when_incident_is_other() -> None:
    data = valid_extraction(incident_type={"value": "other", "confidence": 0.6, "evidence": "x"})
    query = claim_query(ClaimExtraction.model_validate(data))
    assert query.startswith("Damage: Smashed rear bumper")


def test_claim_facts_leave_out_location() -> None:
    facts = claim_facts(extraction())
    assert "Queen St" not in facts and "rear_end" in facts


# --- validation -----------------------------------------------------------------------


def test_valid_finding_has_no_problems() -> None:
    assert finding_problems(PolicyFinding(**finding()), CHUNKS) == []


def test_citation_that_was_not_retrieved_is_rejected() -> None:
    [problem] = finding_problems(PolicyFinding(**finding("CP-AUTO 7.3")), CHUNKS)
    assert "was not retrieved" in problem and "CP-AUTO 7.2" in problem


def test_quote_must_come_from_the_cited_section() -> None:
    # Real wording, but from a different section than the one cited.
    bad = PolicyFinding(**finding("CP-AUTO 4.1", quote="including a rear-end collision"))
    assert any("word for word" in p for p in finding_problems(bad, CHUNKS))


def test_quote_matching_forgives_case_and_whitespace() -> None:
    ok = PolicyFinding(**finding(quote="Including  a REAR-END collision"))
    assert finding_problems(ok, CHUNKS) == []


def test_decision_language_is_rejected() -> None:
    for text in (
        "The claim is covered under collision.",
        "Approve the claim.",
        "The payout should be about $3,800.",
        "Coverage is denied.",
    ):
        problems = finding_problems(PolicyFinding(**finding(relevance=text)), CHUNKS)
        assert any("decision language" in p for p in problems), text


def test_policy_wording_in_the_quote_may_say_pays() -> None:
    ok = PolicyFinding(**finding(quote="This coverage pays for loss or damage"))
    assert finding_problems(ok, CHUNKS) == []


def test_duplicates_and_whitespace_in_citations() -> None:
    findings = [PolicyFinding(**finding(" CP-AUTO 7.2 ")), PolicyFinding(**finding())]
    valid, dropped = validate_findings(findings, CHUNKS)
    assert [f.citation for f in valid] == ["CP-AUTO 7.2"]
    assert "duplicate" in dropped[0].reason


# --- draft_findings ---------------------------------------------------------------------


def test_no_chunks_means_no_llm_call() -> None:
    provider = FakeProvider()
    answer = draft_findings(extraction(), [], provider)
    assert answer.status == "no_relevant_policy"
    assert provider.calls == []


def test_valid_findings_pass_first_time() -> None:
    provider = FakeProvider([output(finding())])
    answer = draft_findings(extraction(), CHUNKS, provider)
    assert answer.status == "ok"
    assert [f.citation for f in answer.findings] == ["CP-AUTO 7.2"]
    assert answer.attempts == 1
    assert answer.chunk_for(answer.findings[0]) == COLLISION
    # The prompt lists exactly the retrieved citations, and no personal details.
    sent = provider.calls[0].user
    assert 'citation="CP-AUTO 7.2"' in sent and 'citation="CP-AUTO 4.1"' in sent
    assert "Jordan" not in sent and "Queen St" not in sent


def test_invented_citation_triggers_one_retry_with_the_reason() -> None:
    provider = FakeProvider([output(finding("CP-AUTO 12.9")), output(finding())])
    answer = draft_findings(extraction(), CHUNKS, provider)
    assert answer.status == "ok"
    assert answer.attempts == 2
    assert "CP-AUTO 12.9" in provider.calls[1].user
    assert answer.dropped == []


def test_invalid_findings_are_dropped_after_retry_valid_ones_kept() -> None:
    bad = finding("CP-AUTO 4.1", relevance="This claim is covered.", quote="is insured")
    provider = FakeProvider([output(finding(), bad), output(finding(), bad)])
    answer = draft_findings(extraction(), CHUNKS, provider)
    assert answer.status == "ok"
    assert [f.citation for f in answer.findings] == ["CP-AUTO 7.2"]
    assert len(answer.dropped) == 1 and "decision language" in answer.dropped[0].reason


def test_all_findings_invalid_needs_manual_review() -> None:
    provider = FakeProvider([output(finding("X 1")), output(finding("X 1"))])
    answer = draft_findings(extraction(), CHUNKS, provider)
    assert answer.status == "needs_manual_review"
    assert answer.findings == []


def test_empty_findings_list_is_ok() -> None:
    answer = draft_findings(extraction(), CHUNKS, FakeProvider([output()]))
    assert answer.status == "ok" and answer.findings == []


def test_llm_failures_route_to_manual_review_without_raising() -> None:
    provider = FakeProvider([LLMError("timeout"), "not json"])
    answer = draft_findings(extraction(), CHUNKS, provider)
    assert answer.status == "needs_manual_review"
    assert answer.attempts == 2
    assert "not valid JSON" in (answer.reason or "")


def test_vague_claim_skips_search_and_llm() -> None:
    data = valid_extraction(
        incident_type={"value": None, "confidence": 0, "evidence": None},
        damage_description={"value": None, "confidence": 0, "evidence": None},
    )
    embedder, provider = FakeEmbedder(), FakeProvider()
    answer = answer_policy_questions(
        None,  # type: ignore[arg-type]  # never touched: no query, no DB call
        ClaimExtraction.model_validate(data),
        embedder,
        provider,
    )
    assert answer.status == "no_relevant_policy"
    assert embedder.calls == [] and provider.calls == []


def test_embedding_failure_routes_to_manual_review() -> None:
    class BrokenEmbedder(FakeEmbedder):
        def embed(self, texts: list[str]) -> Any:
            raise LLMError("embedding service down")

    answer = answer_policy_questions(
        None,  # type: ignore[arg-type]
        extraction(),
        BrokenEmbedder(),
        FakeProvider(),
    )
    assert answer.status == "needs_manual_review"
    assert "embedding service down" in (answer.reason or "")


def test_schema_violation_then_success() -> None:
    provider = FakeProvider([{"findings": [{"citation": "CP-AUTO 7.2"}]}, output(finding())])
    answer = draft_findings(extraction(), CHUNKS, provider)
    assert answer.status == "ok" and answer.attempts == 2


def test_failure_on_retry_keeps_first_attempts_valid_findings() -> None:
    provider = FakeProvider([output(finding(), finding("X 1")), LLMError("timeout")])
    answer = draft_findings(extraction(), CHUNKS, provider)
    assert answer.status == "ok"
    assert [f.citation for f in answer.findings] == ["CP-AUTO 7.2"]
