"""Eval scoring and the eval runner, on the fake AI (no key, no cost, no DB)."""

from datetime import date
from pathlib import Path

import pytest

from app.evaluation import (
    CaseRun,
    EvalCase,
    field_matches,
    keywords_match,
    load_dataset,
    lookup_policy,
    percentile,
    render_report,
    run_all,
    run_case,
    score,
)
from app.llm import FakeProvider, LLMError
from app.llm.embeddings import EmbeddingUsage
from app.rag.ingest import load_documents
from app.rag.search import RetrievedChunk, SearchResult
from app.rules import InsuredPolicy
from app.seed import DEMO_POLICIES
from app.telemetry import Prices
from tests.fixtures import CLAIM_TEXT, valid_extraction

DATASET = Path(__file__).resolve().parents[2] / "evals" / "dataset.jsonl"
POLICIES = [InsuredPolicy(**p) for p in DEMO_POLICIES]
PRICES = Prices(input_per_1m=0.10, output_per_1m=0.50, embedding_per_1m=0.02)

_auto = next(d for d in load_documents() if d.name == "CP-AUTO")
COLLISION = next(s for s in _auto.sections if s.section == "7.2")
CHUNK = RetrievedChunk("CP-AUTO", "7.2", COLLISION.title, COLLISION.content, 0.5)
FINDINGS = {
    "findings": [
        {
            "citation": "CP-AUTO 7.2",
            "quote": "including a rear-end collision",
            "relevance": "The claim describes a rear-end collision.",
            "adjuster_check": "Confirm the repair estimate.",
        }
    ]
}


def search(query: str) -> SearchResult:
    return SearchResult(query, [CHUNK], EmbeddingUsage("fake-embedding", 20, 5))


def case(**overrides: object) -> EvalCase:
    data: dict = {
        "id": "c1",
        "category": "normal",
        "reported_on": "2026-11-24",
        "text": CLAIM_TEXT,
        "expected": {"incident_type": "rear_end", "estimated_repair_cost": 3800},
    }
    data.update(overrides)
    return EvalCase.model_validate(data)


# --- the dataset itself ------------------------------------------------------------------


def test_dataset_meets_the_build_plan() -> None:
    cases = load_dataset(DATASET)
    categories = [c.category for c in cases]
    assert len(cases) == 25
    assert categories.count("french") >= 3
    assert categories.count("adversarial") >= 2
    assert categories.count("missing_info") >= 2
    assert categories.count("messy") >= 2
    assert any("priority_handling:injury_priority" in c.expected_flags for c in cases)
    for c in cases:  # every policy number in the texts is synthetic seed data
        assert "AUT-" not in c.text or any(p["policy_number"] in c.text for p in DEMO_POLICIES)


def test_dataset_rejects_unknown_fields(tmp_path: Path) -> None:
    bad = tmp_path / "bad.jsonl"
    bad.write_text(case(expected={"colour": "red"}).model_dump_json() + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="unknown field"):
        load_dataset(bad)


# --- matching ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("name", "expected", "actual", "ok"),
    [
        ("incident_type", "rear_end", "rear_end", True),
        ("incident_type", "rear_end", "side_impact", False),
        ("injuries_reported", False, None, False),
        ("injuries_reported", None, None, True),
        ("police_report", None, True, False),  # filled in although the text is silent
        ("date_of_loss", "2026-11-19", "2026-11-19", True),
        ("date_of_loss", "2026-11-19", "2026-11-20", False),
        ("time_of_loss", "17:30", "17:30:00", True),
        ("estimated_repair_cost", 3800, 3810.0, True),  # within 1%
        ("estimated_repair_cost", 3800, 3900.0, False),
        ("vehicle", {"year": 2017, "make": "Mazda", "model": "CX-5"},
         {"year": 2017, "make": "mazda", "model": "CX5"}, True),
        ("vehicle", {"model": "Civic"}, {"year": 2019, "make": None, "model": "civic"}, True),
        ("vehicle", {"year": 2019}, {"year": 2018, "make": "Honda", "model": "Civic"}, False),
        ("location", ["Queen", "Spadina"], "Queen St W and Spadina Ave, Toronto", True),
        ("location", ["Queen", "Spadina"], "Queen St W, Toronto", False),
    ],
)  # fmt: skip
def test_field_matches(name: str, expected: object, actual: object, ok: bool) -> None:
    assert field_matches(name, expected, actual) is ok


def test_keywords_ignore_case_and_accents_and_accept_alternatives() -> None:
    assert keywords_match(["pare-chocs|bumper"], "Pare-chocs arrière fissuré")
    assert keywords_match(["arriere"], "Pare-chocs ARRIÈRE")
    assert not keywords_match(["bumper", "trunk"], "Cracked bumper")


def test_percentile_matches_postgres_percentile_cont() -> None:
    assert percentile([], 0.5) == 0
    assert percentile([10, 20, 30, 40], 0.5) == 25
    assert percentile([10, 20, 30, 40], 0.95) == pytest.approx(38.5)


def test_lookup_policy_is_case_insensitive_and_takes_the_first_known_number() -> None:
    found = lookup_policy(["NOPE-1", "aut-7710-2245"], POLICIES)
    assert found is not None and found.vehicle_model == "RAV4"
    assert lookup_policy(["NOPE-1"], POLICIES) is None


# --- running a case ------------------------------------------------------------------------


def test_run_case_runs_every_step_without_a_database() -> None:
    provider = FakeProvider([valid_extraction(), FINDINGS])
    run = run_case(case(), provider, search, POLICIES, PRICES)
    assert run.status == "analyzed"
    assert run.fields is not None and run.fields["incident_type"]["value"] == "rear_end"
    assert run.citations == ["CP-AUTO 7.2"]
    assert run.policy_status == "ok"
    assert run.flags == []  # policy found, nobody hurt, $3,800 < $10,000
    assert run.cost_usd > 0 and run.tokens > 0
    # the LLM saw masked text only
    assert "Jordan Rivera" not in provider.calls[0].user


def test_run_case_flags_come_from_the_rules() -> None:
    hurt = valid_extraction(
        injuries_reported={"value": True, "confidence": 0.9, "evidence": "Nobody was hurt."}
    )
    run = run_case(case(), FakeProvider([hurt, FINDINGS]), search, POLICIES, PRICES)
    assert "priority_handling:injury_priority" in run.flags


def test_run_case_never_raises() -> None:
    failing = FakeProvider([LLMError("down"), LLMError("down")])
    run = run_case(case(), failing, search, POLICIES, PRICES)
    assert run.status == "needs_manual_review" and run.fields is None
    assert "Extraction failed" in (run.reason or "")

    def broken_search(_q: str) -> SearchResult:
        raise RuntimeError("index exploded")

    run = run_case(case(), FakeProvider([valid_extraction()]), broken_search, POLICIES, PRICES)
    assert run.status == "needs_manual_review"
    assert "RuntimeError" in (run.reason or "")


def test_run_all_keeps_dataset_order() -> None:
    cases = [case(id=f"c{i}") for i in range(5)]
    runs = run_all(cases, lambda c: CaseRun(c), workers=3)
    assert [r.case.id for r in runs] == [c.id for c in cases]


# --- scoring -----------------------------------------------------------------------------------


def _run(c: EvalCase, fields: dict | None, **kwargs: object) -> CaseRun:
    run = CaseRun(c, status="analyzed" if fields else "needs_manual_review", fields=fields)
    for key, value in kwargs.items():
        setattr(run, key, value)
    return run


def test_score_counts_accuracy_hallucinations_citations_and_escalation() -> None:
    good = valid_extraction()
    invented = valid_extraction(
        police_report={"value": True, "confidence": 0.5, "evidence": "a quote that isn't there"}
    )
    c1 = case(id="ok", expected_citations_any=["CP-AUTO 7.2"])
    c2 = case(
        id="bad",
        expected={"incident_type": "rear_end", "police_report": None},
        expected_flags=["injury_priority"],
    )
    runs = [
        _run(c1, good, citations=["CP-AUTO 7.2"], findings=[FINDINGS["findings"][0]]),
        _run(c2, invented, dropped_findings=1, flags=[]),
    ]
    s = score(runs)
    assert (s.field_correct, s.field_checks) == (3, 4)  # police_report was invented
    assert s.invented_values == 1 and s.expected_nulls == 1
    assert s.unsupported_values == 1  # its evidence isn't in the text
    assert s.citation_hits == 1 and s.citation_validity == 0.5
    assert s.escalation_correct == 0 and "missing injury_priority" in s.escalation_failures[0]
    assert s.decision_language_hits == 0


def test_a_failed_run_is_never_a_correct_escalation() -> None:
    c = case(forbidden_flags=["injury_priority"])
    s = score([_run(c, None, reason="Extraction failed")])
    assert s.escalation_correct == 0 and "no extraction" in s.escalation_failures[0]
    assert s.manual_review == 1


def test_report_shows_the_gate_result() -> None:
    s = score([_run(case(), valid_extraction())])
    report = render_report(s, {"Date": str(date(2026, 11, 24))}, min_field_accuracy=0.85)
    assert "**2/2 (100.0%)**" in report and "PASS" in report
    assert "FAIL" in render_report(s, {}, min_field_accuracy=1.01)
