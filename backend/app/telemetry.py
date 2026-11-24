"""Telemetry: what every AI call cost, how long it took, and which prompt made it.

Why bother: "is this worth running on every claim?" is a business question.
With per-call rows we can answer "average cost per claim", "p50 latency", and
"did extraction_v2 cut tokens vs v1?" with plain SQL.

Cost is an *estimate* computed when the call is recorded, from the prices in
settings (OPENAI_PRICE_* env vars, USD per 1M tokens).
"""

from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

import psycopg
from psycopg.rows import dict_row

from app.config import Settings
from app.llm.base import LLMUsage
from app.llm.embeddings import EmbeddingUsage

Step = Literal["extraction", "policy_findings", "embedding"]


@dataclass(frozen=True)
class Prices:
    input_per_1m: float = 0
    output_per_1m: float = 0
    embedding_per_1m: float = 0

    @classmethod
    def from_settings(cls, settings: Settings) -> "Prices":
        return cls(
            settings.openai_price_input_per_1m,
            settings.openai_price_output_per_1m,
            settings.openai_embedding_price_per_1m,
        )

    def llm_cost(self, usage: LLMUsage) -> float:
        return (
            usage.tokens_in * self.input_per_1m + usage.tokens_out * self.output_per_1m
        ) / 1_000_000

    def embedding_cost(self, usage: EmbeddingUsage) -> float:
        return usage.tokens * self.embedding_per_1m / 1_000_000


def record_llm_call(
    conn: psycopg.Connection,
    claim_id: UUID,
    step: Step,
    usage: LLMUsage,
    prompt_version: str,
    prices: Prices,
) -> float:
    cost = prices.llm_cost(usage)
    conn.execute(
        """
        insert into public.llm_calls
          (claim_id, step, model, prompt_version, tokens_in, tokens_out, latency_ms, cost_usd)
        values (%s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (
            claim_id,
            step,
            usage.model,
            prompt_version,
            usage.tokens_in,
            usage.tokens_out,
            usage.latency_ms,
            round(cost, 6),
        ),
    )
    return cost


def record_embedding_call(
    conn: psycopg.Connection, claim_id: UUID, usage: EmbeddingUsage, prices: Prices
) -> float:
    cost = prices.embedding_cost(usage)
    conn.execute(
        """
        insert into public.llm_calls
          (claim_id, step, model, tokens_in, latency_ms, cost_usd)
        values (%s, 'embedding', %s, %s, %s, %s)
        """,
        (claim_id, usage.model, usage.tokens, usage.latency_ms, round(cost, 6)),
    )
    return cost


def _num(value: Any) -> float:
    return float(value) if isinstance(value, Decimal | int | float) else 0.0


def metrics(conn: psycopg.Connection) -> dict[str, Any]:
    """Aggregates for GET /metrics. All-time; small data, so plain SQL is fine."""
    cur = conn.cursor(row_factory=dict_row)
    by_status = {
        row["status"]: row["n"]
        for row in cur.execute(
            "select status::text as status, count(*) as n from public.claims group by status"
        )
    }

    # Per analyzed claim: total AI latency, cost and tokens across all its calls.
    per_claim = cur.execute(
        """
        with per_claim as (
          select claim_id, sum(latency_ms) as latency_ms, sum(cost_usd) as cost_usd,
                 sum(tokens_in + tokens_out) as tokens
          from public.llm_calls where claim_id is not null group by claim_id
        )
        select count(*) as claims,
               avg(latency_ms) as avg_latency_ms,
               percentile_cont(0.5) within group (order by latency_ms) as p50_latency_ms,
               percentile_cont(0.95) within group (order by latency_ms) as p95_latency_ms,
               avg(cost_usd) as avg_cost_usd,
               sum(cost_usd) as total_cost_usd,
               avg(tokens) as avg_tokens
        from per_claim
        """
    ).fetchone()
    assert per_claim is not None

    # Manual-review rate = share of analysis runs that ended in manual review.
    runs = cur.execute(
        """
        select count(*) as runs,
               count(*) filter (where after ->> 'status' = 'needs_manual_review') as manual
        from public.review_events where action = 'analyzed'
        """
    ).fetchone()
    assert runs is not None

    by_step = [
        {
            "step": row["step"],
            "model": row["model"],
            "prompt_version": row["prompt_version"],
            "calls": row["calls"],
            "avg_latency_ms": round(_num(row["avg_latency_ms"])),
            "avg_tokens_in": round(_num(row["avg_tokens_in"])),
            "avg_tokens_out": round(_num(row["avg_tokens_out"])),
            "total_cost_usd": round(_num(row["total_cost_usd"]), 6),
        }
        for row in cur.execute(
            """
            select step, model, prompt_version, count(*) as calls,
                   avg(latency_ms) as avg_latency_ms, avg(tokens_in) as avg_tokens_in,
                   avg(tokens_out) as avg_tokens_out, sum(cost_usd) as total_cost_usd
            from public.llm_calls
            group by step, model, prompt_version
            order by step, model, prompt_version
            """
        )
    ]

    return {
        "claims_total": sum(by_status.values()),
        "claims_by_status": by_status,
        "analyzed_claims": per_claim["claims"],
        "avg_latency_ms": round(_num(per_claim["avg_latency_ms"])),
        "p50_latency_ms": round(_num(per_claim["p50_latency_ms"])),
        "p95_latency_ms": round(_num(per_claim["p95_latency_ms"])),
        "avg_cost_usd": round(_num(per_claim["avg_cost_usd"]), 6),
        "total_cost_usd": round(_num(per_claim["total_cost_usd"]), 6),
        "avg_tokens_per_claim": round(_num(per_claim["avg_tokens"])),
        "analysis_runs": runs["runs"],
        "manual_review_rate": round(runs["manual"] / runs["runs"], 3) if runs["runs"] else 0.0,
        "by_step": by_step,
    }
