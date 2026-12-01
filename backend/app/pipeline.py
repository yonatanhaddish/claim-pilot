"""The full analysis of one claim, saved to the database.

    raw text → mask PII → extract (LLM) → find insured policy (code)
             → rule checks (code) → policy search + cited findings (embeddings + LLM)
             → save everything + telemetry + audit event

Status after analysis:
    analyzed             every AI step produced validated output (rule FLAGS don't
                         change this: they're work items for the adjuster)
    needs_manual_review  extraction or the policy step failed, or something
                         unexpected broke. The reason is saved on the claim.

Never raises for AI problems, and never leaves a claim half-saved: the steps run
inside a savepoint, so an unexpected error rolls back the partial analysis and
the claim is marked needs_manual_review instead.

The AI never sets status 'approved'. Only POST /claims/{id}/review (a human) can.
"""

import logging
from dataclasses import dataclass, field
from datetime import date, datetime
from uuid import UUID

import psycopg
from psycopg.types.json import Jsonb

from app.auth import CurrentUser
from app.config import Settings
from app.extraction import ExtractionResult, extract_claim
from app.llm.base import LLMProvider
from app.llm.embeddings import Embedder
from app.policies import find_insured_policy_with_id, get_insured_policy, policy_numbers
from app.rag.answer import PolicyAnswer, answer_policy_questions
from app.rules import InsuredPolicy, RuleResult, flags, run_rules
from app.telemetry import Prices, record_embedding_call, record_llm_call
from app.timeutil import DEFAULT_TIMEZONE, local_date

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class AnalysisServices:
    """Everything the pipeline needs besides the DB connection. Built once at startup."""

    provider: LLMProvider
    embedder: Embedder
    prices: Prices = Prices()
    top_k: int = 5
    match_threshold: float = 0.3
    senior_review_threshold: float = 10_000
    timezone: str = DEFAULT_TIMEZONE

    def reported_on(self, created_at: datetime) -> date:
        """The day a claim was reported, in the business timezone ("today" in its text)."""
        return local_date(created_at, self.timezone)

    @classmethod
    def from_settings(
        cls, settings: Settings, provider: LLMProvider, embedder: Embedder
    ) -> "AnalysisServices":
        return cls(
            provider=provider,
            embedder=embedder,
            prices=Prices.from_settings(settings),
            top_k=settings.rag_top_k,
            match_threshold=settings.rag_match_threshold,
            senior_review_threshold=settings.senior_review_threshold_cad,
            timezone=settings.app_timezone,
        )


@dataclass
class ClaimAnalysis:
    claim_id: UUID
    status: str = "needs_manual_review"
    reasons: list[str] = field(default_factory=list)
    extraction: ExtractionResult | None = None
    policy: InsuredPolicy | None = None
    rules: list[RuleResult] = field(default_factory=list)
    policy_answer: PolicyAnswer | None = None
    cost_usd: float = 0.0
    latency_ms: int = 0

    @property
    def status_reason(self) -> str | None:
        return "; ".join(self.reasons) or None


def add_event(
    conn: psycopg.Connection,
    claim_id: UUID,
    actor: CurrentUser | None,
    action: str,
    before: dict | None = None,
    after: dict | None = None,
) -> None:
    """Append to the audit trail (actor None = the system)."""
    conn.execute(
        "insert into public.review_events (claim_id, actor_id, action, before, after)"
        " values (%s, %s, %s, %s, %s)",
        (
            claim_id,
            actor.id if actor else None,
            action,
            Jsonb(before) if before is not None else None,
            Jsonb(after) if after is not None else None,
        ),
    )


def create_claim(
    conn: psycopg.Connection,
    raw_text: str,
    channel: str,
    actor: CurrentUser | None,
    assigned_to: UUID | None = None,
) -> UUID:
    row = conn.execute(
        "insert into public.claims (channel, raw_text, assigned_to) values (%s, %s, %s)"
        " returning id, claim_number",
        (channel, raw_text, assigned_to),
    ).fetchone()
    assert row is not None
    add_event(conn, row[0], actor, "created", after={"status": "new", "channel": channel})
    return row[0]


def save_rule_results(conn: psycopg.Connection, claim_id: UUID, results: list[RuleResult]) -> None:
    """Replace the claim's rule results (they're derived data; history is in the audit log)."""
    conn.execute("delete from public.rule_results where claim_id = %s", (claim_id,))
    for r in results:
        conn.execute(
            "insert into public.rule_results (claim_id, rule_id, passed, message, outcome, action)"
            " values (%s, %s, %s, %s, %s, %s)",
            (claim_id, r.rule_id, r.passed, r.message, r.outcome, r.action),
        )


def _run(
    conn: psycopg.Connection,
    analysis: ClaimAnalysis,
    raw_text: str,
    linked_policy_id: UUID | None,
    services: AnalysisServices,
    today: date,
) -> None:
    claim_id = analysis.claim_id
    # Re-analysis replaces derived rows; extractions are kept as history.
    conn.execute("delete from public.policy_findings where claim_id = %s", (claim_id,))
    conn.execute("delete from public.rule_results where claim_id = %s", (claim_id,))

    # 1. Mask + extract
    result = extract_claim(raw_text, services.provider, reported_on=today)
    analysis.extraction = result
    conn.execute(
        "update public.claims set masked_text = %s where id = %s",
        (result.masked.masked_text, claim_id),
    )
    for usage in result.usages:
        analysis.cost_usd += record_llm_call(
            conn, claim_id, "extraction", usage, result.prompt_version, services.prices
        )
        analysis.latency_ms += usage.latency_ms

    restored = result.restored_extraction()
    if result.extraction is None or restored is None:
        analysis.reasons.append(result.reason or "Extraction failed")
        return

    conn.execute(
        """
        insert into public.extractions
          (claim_id, fields, model, prompt_version, tokens_in, tokens_out, latency_ms, cost_usd)
        values (%s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (
            claim_id,
            Jsonb(restored.model_dump(mode="json")),
            result.model or "unknown",
            result.prompt_version,
            sum(u.tokens_in for u in result.usages),
            sum(u.tokens_out for u in result.usages),
            sum(u.latency_ms for u in result.usages),
            round(sum(services.prices.llm_cost(u) for u in result.usages), 6),
        ),
    )

    # 2. Insured policy: the number quoted in the text, else one staff already linked.
    found = find_insured_policy_with_id(conn, policy_numbers(result.masked))
    if found:
        conn.execute(
            "update public.claims set insured_policy_id = %s where id = %s", (found[0], claim_id)
        )
        analysis.policy = found[1]
    elif linked_policy_id:
        analysis.policy = get_insured_policy(conn, linked_policy_id)

    # 3. Deterministic rules
    analysis.rules = run_rules(restored, analysis.policy, today, services.senior_review_threshold)
    save_rule_results(conn, claim_id, analysis.rules)

    # 4. Policy search + cited findings. Gets the MASKED extraction: no real
    #    names or numbers go to the embedding or LLM APIs.
    answer = answer_policy_questions(
        conn,
        result.extraction,
        services.embedder,
        services.provider,
        top_k=services.top_k,
        threshold=services.match_threshold,
    )
    analysis.policy_answer = answer
    if answer.embedding_usage and answer.embedding_usage.tokens:
        analysis.cost_usd += record_embedding_call(
            conn, claim_id, answer.embedding_usage, services.prices
        )
        analysis.latency_ms += answer.embedding_usage.latency_ms
    for usage in answer.usages:
        analysis.cost_usd += record_llm_call(
            conn, claim_id, "policy_findings", usage, answer.prompt_version, services.prices
        )
        analysis.latency_ms += usage.latency_ms
    for finding in answer.findings:
        chunk = answer.chunk_for(finding)
        assert chunk is not None  # validate_findings guarantees it
        conn.execute(
            """
            insert into public.policy_findings
              (claim_id, citation, section_title, quote, relevance, adjuster_check,
               similarity, prompt_version)
            values (%s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                claim_id,
                finding.citation,
                chunk.title,
                finding.quote,
                finding.relevance,
                finding.adjuster_check,
                chunk.similarity,
                answer.prompt_version,
            ),
        )
    conn.execute(
        "update public.claims set policy_status = %s where id = %s", (answer.status, claim_id)
    )
    if answer.status == "needs_manual_review":
        analysis.reasons.append(answer.reason or "Policy findings failed")


def analyze_claim(
    conn: psycopg.Connection,
    claim_id: UUID,
    services: AnalysisServices,
    actor: CurrentUser | None = None,
    today: date | None = None,
) -> ClaimAnalysis:
    """Run every step for one claim and save the results. The caller commits."""
    row = conn.execute(
        "select raw_text, insured_policy_id, created_at from public.claims"
        " where id = %s for update",
        (claim_id,),
    ).fetchone()
    if row is None:
        raise LookupError(f"claim {claim_id} not found")
    raw_text, linked_policy_id, created_at = row
    # Re-running later must not move "today": it's the day the claim was reported.
    reported_on = today or services.reported_on(created_at)

    analysis = ClaimAnalysis(claim_id)
    try:
        with conn.transaction():  # savepoint: all-or-nothing for the analysis rows
            _run(conn, analysis, raw_text, linked_policy_id, services, reported_on)
    except Exception as exc:  # noqa: BLE001  never crash the request; a human takes over
        logger.exception("Analysis of claim %s failed", claim_id)
        # The savepoint rolled back this run; don't leave an older run's results
        # looking current either.
        conn.execute("delete from public.policy_findings where claim_id = %s", (claim_id,))
        conn.execute("delete from public.rule_results where claim_id = %s", (claim_id,))
        conn.execute("update public.claims set policy_status = null where id = %s", (claim_id,))
        analysis = ClaimAnalysis(
            claim_id,
            reasons=[f"Unexpected error during analysis ({type(exc).__name__}). Review manually."],
        )

    analysis.status = "needs_manual_review" if analysis.reasons else "analyzed"
    conn.execute(
        "update public.claims set status = %s, status_reason = %s where id = %s",
        (analysis.status, analysis.status_reason, claim_id),
    )
    add_event(
        conn,
        claim_id,
        actor,
        "analyzed",
        after={
            "status": analysis.status,
            "reasons": analysis.reasons,
            "flags": [f"{r.action}:{r.rule_id}" for r in flags(analysis.rules)],
            "policy_status": analysis.policy_answer.status if analysis.policy_answer else None,
            "cost_usd": round(analysis.cost_usd, 6),
            "latency_ms": analysis.latency_ms,
        },
    )
    return analysis
