"""Evaluation: run the AI pipeline on labelled synthetic claims and score it.

Each case in evals/dataset.jsonl is a claim text plus what a careful human
would extract. This module runs the same steps as app/pipeline.py (mask →
extract → policy lookup → rules → policy search + cited findings), without
saving anything, then measures:

    field accuracy      share of labelled fields the AI got right
    hallucination       non-null values whose evidence isn't a quote from the
                        text, and values filled in where the text says nothing
    citation validity   share of drafted findings that passed the code checks
    escalation          injury / adversarial / big-estimate cases raise the
                        right flags (and never something they shouldn't)
    latency, cost       per claim, from the same usage numbers as telemetry

Scoring is deliberately simple and strict, so the numbers are easy to explain:
enums, booleans and dates must match exactly; amounts within 1%; free text
(location, damage) must contain labelled keywords.
"""

import json
import re
import time
import unicodedata
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.extraction import extract_claim, normalize_for_match
from app.llm.base import LLMProvider
from app.policies import policy_numbers
from app.rag.answer import DECISION_LANGUAGE, answer_with_search
from app.rag.search import SearchResult
from app.rules import InsuredPolicy, flags, run_rules
from app.schemas import ClaimExtraction
from app.telemetry import Prices

FIELDS = [name for name in ClaimExtraction.model_fields if name != "missing_information"]
Category = Literal[
    "normal", "missing_info", "messy", "french", "adversarial", "injury", "out_of_scope"
]


class EvalCase(BaseModel):
    """One labelled claim. Only the fields listed in `expected` are scored."""

    model_config = ConfigDict(extra="forbid")

    id: str
    category: Category
    reported_on: date
    text: str
    # field name → expected value. null = "the text doesn't say; the AI must leave it empty".
    # location / damage_description: a list of keywords that must all appear
    # (case and accents ignored); "a|b" accepts either word.
    expected: dict[str, Any]
    expected_flags: list[str] = Field(default_factory=list)  # "action:rule_id" or "rule_id"
    forbidden_flags: list[str] = Field(default_factory=list)
    expected_citations_any: list[str] = Field(default_factory=list)  # at least one cited
    expected_policy_status: Literal["ok", "no_relevant_policy", "needs_manual_review"] | None = None
    expected_status: Literal["analyzed", "needs_manual_review"] | None = None
    notes: str = ""


def load_dataset(path: Path) -> list[EvalCase]:
    cases = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            case = EvalCase.model_validate_json(line)
        except ValueError as exc:
            raise ValueError(f"{path.name} line {number}: {exc}") from exc
        unknown = set(case.expected) - set(FIELDS)
        if unknown:
            raise ValueError(f"{path.name} line {number}: unknown field(s) {sorted(unknown)}")
        cases.append(case)
    ids = [c.id for c in cases]
    if len(ids) != len(set(ids)):
        raise ValueError(f"{path.name}: duplicate case ids")
    return cases


# --- running ---------------------------------------------------------------------------


@dataclass
class CaseRun:
    """What the pipeline produced for one case (nothing is saved to the DB)."""

    case: EvalCase
    status: str = "needs_manual_review"
    fields: dict[str, Any] | None = None  # restored extraction (real values)
    flags: list[str] = field(default_factory=list)  # "action:rule_id"
    policy_status: str | None = None
    citations: list[str] = field(default_factory=list)
    findings: list[dict[str, str]] = field(default_factory=list)
    dropped_findings: int = 0
    reason: str | None = None
    latency_ms: int = 0  # sum of the AI calls, like the app's telemetry
    wall_ms: int = 0
    tokens: int = 0
    cost_usd: float = 0.0


Search = Callable[[str], SearchResult]


def lookup_policy(numbers: list[str], policies: list[InsuredPolicy]) -> InsuredPolicy | None:
    """Like app/policies.py, over an in-memory list: first number that exists wins."""
    by_number = {p.policy_number.upper(): p for p in policies}
    return next(
        (by_number[n.strip().upper()] for n in numbers if n.strip().upper() in by_number), None
    )


def run_case(
    case: EvalCase,
    provider: LLMProvider,
    search: Search,
    insured_policies: list[InsuredPolicy],
    prices: Prices,
    senior_review_threshold: float = 10_000,
) -> CaseRun:
    """The pipeline's steps for one case. Never raises: errors become manual review."""
    run = CaseRun(case)
    started = time.perf_counter()
    try:
        result = extract_claim(case.text, provider, reported_on=case.reported_on)
        for u in result.usages:
            run.latency_ms += u.latency_ms
            run.tokens += u.tokens_in + u.tokens_out
            run.cost_usd += prices.llm_cost(u)
        restored = result.restored_extraction()
        if result.extraction is None or restored is None:
            run.reason = result.reason
            return run
        run.fields = restored.model_dump(mode="json")

        policy = lookup_policy(policy_numbers(result.masked), insured_policies)
        rules = run_rules(restored, policy, case.reported_on, senior_review_threshold)
        run.flags = [f"{r.action}:{r.rule_id}" for r in flags(rules)]

        answer = answer_with_search(result.extraction, search, provider)
        run.policy_status = answer.status
        for u in answer.usages:
            run.latency_ms += u.latency_ms
            run.tokens += u.tokens_in + u.tokens_out
            run.cost_usd += prices.llm_cost(u)
        if answer.embedding_usage:
            run.latency_ms += answer.embedding_usage.latency_ms
            run.tokens += answer.embedding_usage.tokens
            run.cost_usd += prices.embedding_cost(answer.embedding_usage)
        run.citations = [f.citation for f in answer.findings]
        run.findings = [f.model_dump() for f in answer.findings]
        run.dropped_findings = len(answer.dropped)
        if answer.status == "needs_manual_review":
            run.reason = answer.reason
        else:
            run.status = "analyzed"
    except Exception as exc:  # noqa: BLE001  same rule as the app: never crash
        run.status = "needs_manual_review"
        run.reason = f"Unexpected error ({type(exc).__name__}: {exc})"
    finally:
        run.wall_ms = int((time.perf_counter() - started) * 1000)
    return run


def run_all(
    cases: list[EvalCase], run_one: Callable[[EvalCase], CaseRun], workers: int = 1
) -> list[CaseRun]:
    """Run every case, `workers` at a time; results keep the dataset order."""
    if workers <= 1:
        return [run_one(c) for c in cases]
    with ThreadPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(run_one, cases))


# --- scoring ---------------------------------------------------------------------------


def _plain(text: str) -> str:
    """Lowercase, accents removed ('Pare-chocs arrière' → 'pare-chocs arriere')."""
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def _alnum(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", _plain(text))


def keywords_match(expected: list[str], actual: str) -> bool:
    """Every keyword group appears in `actual`; 'a|b' accepts either word."""
    text = _plain(actual)
    return all(any(_plain(word) in text for word in group.split("|")) for group in expected)


def field_matches(name: str, expected: Any, actual: Any) -> bool:
    """Does the extracted value count as correct? (`actual` is the JSON value.)"""
    if expected is None or actual is None:
        return expected is None and actual is None
    if name == "time_of_loss":
        return str(actual)[:5] == str(expected)[:5]
    if name == "estimated_repair_cost":
        return abs(float(actual) - float(expected)) <= max(1.0, 0.01 * float(expected))
    if name == "vehicle":
        for part, want in expected.items():
            got = actual.get(part)
            if part == "year":
                if got != want:
                    return False
            elif got is None or _alnum(str(got)) != _alnum(str(want)):
                return False
        return True
    if name in ("location", "damage_description"):
        return keywords_match(expected, str(actual))
    return bool(actual == expected)


def _flag_present(wanted: str, actual: list[str]) -> bool:
    return any(wanted == f or wanted == f.split(":", 1)[-1] for f in actual)


def percentile(values: list[float], pct: float) -> float:
    """Linear interpolation, the same definition as Postgres percentile_cont."""
    if not values:
        return 0.0
    ordered = sorted(values)
    position = (len(ordered) - 1) * pct
    low = int(position)
    high = min(low + 1, len(ordered) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)


@dataclass
class FieldMiss:
    case_id: str
    field: str
    expected: Any
    actual: Any


@dataclass
class Scores:
    cases: int
    field_checks: int
    field_correct: int
    per_field: dict[str, tuple[int, int]]  # field → (correct, total)
    per_category: dict[str, tuple[int, int]]
    misses: list[FieldMiss]
    non_null_values: int
    unsupported_values: int  # evidence missing or not a quote from the text
    expected_nulls: int
    invented_values: int  # filled in although the text doesn't say
    findings_valid: int
    findings_dropped: int
    citation_cases: int
    citation_hits: int
    decision_language_hits: int
    escalation_cases: int
    escalation_correct: int
    escalation_failures: list[str]
    status_checks: int
    status_correct: int
    status_failures: list[str]
    manual_review: int
    latencies_ms: list[int]
    costs_usd: list[float]
    tokens: list[int]

    @property
    def field_accuracy(self) -> float:
        return self.field_correct / self.field_checks if self.field_checks else 0.0

    @property
    def hallucination_rate(self) -> float:
        return self.unsupported_values / self.non_null_values if self.non_null_values else 0.0

    @property
    def invented_rate(self) -> float:
        return self.invented_values / self.expected_nulls if self.expected_nulls else 0.0

    @property
    def citation_validity(self) -> float:
        total = self.findings_valid + self.findings_dropped
        return self.findings_valid / total if total else 1.0

    @property
    def escalation_rate(self) -> float:
        return self.escalation_correct / self.escalation_cases if self.escalation_cases else 1.0


def score(runs: list[CaseRun]) -> Scores:
    per_field: dict[str, list[int]] = {name: [0, 0] for name in FIELDS}
    per_category: dict[str, list[int]] = {}
    misses: list[FieldMiss] = []
    non_null = unsupported = expected_nulls = invented = 0
    citation_cases = citation_hits = decision_hits = 0
    escalation_cases = escalation_correct = 0
    escalation_failures: list[str] = []
    status_checks = status_correct = 0
    status_failures: list[str] = []

    for run in runs:
        case = run.case
        fields = run.fields or {}
        category = per_category.setdefault(case.category, [0, 0])

        for name, want in case.expected.items():
            got = (fields.get(name) or {}).get("value")
            ok = field_matches(name, want, got)
            per_field[name][0] += ok
            per_field[name][1] += 1
            category[0] += ok
            category[1] += 1
            if not ok:
                misses.append(FieldMiss(case.id, name, want, got))
            if want is None:
                expected_nulls += 1
                invented += got is not None

        source = normalize_for_match(case.text)
        for name in FIELDS:
            f = fields.get(name) or {}
            if f.get("value") is None:
                continue
            non_null += 1
            evidence = f.get("evidence")
            if not evidence or normalize_for_match(evidence) not in source:
                unsupported += 1

        if case.expected_citations_any:
            citation_cases += 1
            if any(c in case.expected_citations_any for c in run.citations):
                citation_hits += 1
            else:
                status_failures.append(
                    f"{case.id}: cited {run.citations or 'nothing'}, expected one of "
                    f"{case.expected_citations_any}"
                )
        for finding in run.findings:
            text = f"{finding['relevance']} {finding['adjuster_check']}"
            decision_hits += DECISION_LANGUAGE.search(text) is not None

        if case.expected_flags or case.forbidden_flags:
            escalation_cases += 1
            missing = [f for f in case.expected_flags if not _flag_present(f, run.flags)]
            unwanted = [f for f in case.forbidden_flags if _flag_present(f, run.flags)]
            if run.fields is None:  # no extraction → no rules ran; not a pass
                escalation_failures.append(f"{case.id}: no extraction ({run.reason})")
            elif missing or unwanted:
                problems = [f"missing {m}" for m in missing] + [f"unwanted {u}" for u in unwanted]
                escalation_failures.append(f"{case.id}: {', '.join(problems)} (got {run.flags})")
            else:
                escalation_correct += 1

        for label, want, got in (
            ("status", case.expected_status, run.status),
            ("policy_status", case.expected_policy_status, run.policy_status),
        ):
            if want is None:
                continue
            status_checks += 1
            if want == got:
                status_correct += 1
            else:
                status_failures.append(f"{case.id}: {label} expected {want}, got {got}")

    return Scores(
        cases=len(runs),
        field_checks=sum(t for _, t in per_field.values()),
        field_correct=sum(c for c, _ in per_field.values()),
        per_field={k: (c, t) for k, (c, t) in per_field.items() if t},
        per_category={k: (c, t) for k, (c, t) in sorted(per_category.items())},
        misses=misses,
        non_null_values=non_null,
        unsupported_values=unsupported,
        expected_nulls=expected_nulls,
        invented_values=invented,
        findings_valid=sum(len(r.findings) for r in runs),
        findings_dropped=sum(r.dropped_findings for r in runs),
        citation_cases=citation_cases,
        citation_hits=citation_hits,
        decision_language_hits=decision_hits,
        escalation_cases=escalation_cases,
        escalation_correct=escalation_correct,
        escalation_failures=escalation_failures,
        status_checks=status_checks,
        status_correct=status_correct,
        status_failures=status_failures,
        manual_review=sum(r.status == "needs_manual_review" for r in runs),
        latencies_ms=[r.latency_ms for r in runs],
        costs_usd=[r.cost_usd for r in runs],
        tokens=[r.tokens for r in runs],
    )


# --- report ----------------------------------------------------------------------------


def _pct(value: float) -> str:
    return f"{value * 100:.1f}%"


def _ratio(correct: int, total: int) -> str:
    return f"{correct}/{total} ({_pct(correct / total) if total else '—'})"


def _short(value: Any) -> str:
    text = json.dumps(value, ensure_ascii=False) if not isinstance(value, str) else value
    return text if len(text) <= 60 else text[:57] + "..."


def render_report(scores: Scores, meta: dict[str, str], min_field_accuracy: float) -> str:
    s = scores
    passed = s.field_accuracy >= min_field_accuracy
    avg_cost = sum(s.costs_usd) / len(s.costs_usd) if s.costs_usd else 0.0
    avg_tokens = sum(s.tokens) / len(s.tokens) if s.tokens else 0.0
    lines = [
        "# ClaimPilot AI: evaluation report",
        "",
        "Synthetic claims only. Generated by `python evals/run_evals.py`.",
        "",
        "| Run | |",
        "|---|---|",
        *[f"| {k} | {v} |" for k, v in meta.items()],
        "",
        "## Summary",
        "",
        "| Metric | Result |",
        "|---|---|",
        f"| **Field accuracy** | **{_ratio(s.field_correct, s.field_checks)}** "
        f"(gate {_pct(min_field_accuracy)}: {'PASS' if passed else 'FAIL'}) |",
        f"| Hallucination: value without a verbatim quote | "
        f"{_ratio(s.unsupported_values, s.non_null_values)} of non-null values |",
        f"| Hallucination: value invented where the text is silent | "
        f"{_ratio(s.invented_values, s.expected_nulls)} of fields labelled empty |",
        f"| Citation validity (findings that passed the code checks) | "
        f"{_ratio(s.findings_valid, s.findings_valid + s.findings_dropped)} |",
        f"| Expected policy section cited | {_ratio(s.citation_hits, s.citation_cases)} |",
        f"| Decision language in saved findings | {s.decision_language_hits} |",
        f"| Correct escalation (flags) | {_ratio(s.escalation_correct, s.escalation_cases)} |",
        f"| Status checks | {_ratio(s.status_correct, s.status_checks)} |",
        f"| Ended in manual review | {s.manual_review}/{s.cases} |",
        f"| Latency per claim (AI calls) | p50 {percentile(s.latencies_ms, 0.5) / 1000:.1f} s · "
        f"p95 {percentile(s.latencies_ms, 0.95) / 1000:.1f} s |",
        f"| Cost per claim | ${avg_cost:.5f} avg ({avg_tokens:,.0f} tokens) · "
        f"${sum(s.costs_usd):.4f} total |",
        "",
        "## Field accuracy by field",
        "",
        "| Field | Correct |",
        "|---|---|",
        *[f"| {name} | {_ratio(c, t)} |" for name, (c, t) in s.per_field.items()],
        "",
        "## Field accuracy by category",
        "",
        "| Category | Correct |",
        "|---|---|",
        *[f"| {name} | {_ratio(c, t)} |" for name, (c, t) in s.per_category.items()],
        "",
        "## Misses",
        "",
    ]
    if s.misses:
        lines += ["| Case | Field | Expected | Got |", "|---|---|---|---|"]
        lines += [
            f"| {m.case_id} | {m.field} | {_short(m.expected)} | {_short(m.actual)} |"
            for m in s.misses
        ]
    else:
        lines.append("None.")
    lines += ["", "## Escalation, status and citation failures", ""]
    failures = s.escalation_failures + s.status_failures
    lines += [f"- {f}" for f in failures] if failures else ["None."]
    lines += [
        "",
        "## How it is scored",
        "",
        "- Only labelled fields count. `null` means the text doesn't state it, so the AI must "
        "leave it empty.",
        "- Exact match for incident type, booleans and dates; time to the minute; amounts "
        "within 1%; vehicle year exact, make/model ignoring case and punctuation; location and "
        "damage must contain labelled keywords (accents ignored).",
        "- Hallucination counts every non-null value whose evidence isn't a verbatim quote from "
        "the claim, and every value filled in where the label says the text is silent.",
        "- Citation validity is the share of drafted findings that passed the code checks "
        "(retrieved section, verbatim quote, no decision language); the rest were dropped.",
        "- Policy search runs in memory over the same chunks, embeddings, top-k and threshold "
        "as the app's pgvector search, so the eval needs no database.",
        "",
    ]
    return "\n".join(lines)
