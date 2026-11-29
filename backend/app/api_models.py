"""Request/response shapes for the claims API.

These become the OpenAPI schema at /docs, and in Phase 7 the frontend's
TypeScript types are generated from that schema.
"""

from datetime import date, datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field

ClaimStatus = Literal["new", "analyzed", "needs_manual_review", "in_review", "approved"]


class CreateClaimRequest(BaseModel):
    text: str = Field(min_length=1, max_length=10_000, description="Raw claim description.")
    channel: Literal["web", "voice"] = "web"
    assigned_to: UUID | None = Field(
        default=None,
        description="Supervisors only. Adjusters' new claims are assigned to themselves.",
    )


class ReviewRequest(BaseModel):
    action: Literal["edit", "approve", "comment"] = Field(
        description='"edit": correct fields; "approve": the human decision; '
        '"comment": add a note to the audit log without changing anything.'
    )
    field_edits: dict[str, Any] = Field(
        default_factory=dict,
        description='For "edit": field name → corrected value, '
        'e.g. {"date_of_loss": "2026-11-20"}.',
    )
    note: str | None = Field(default=None, max_length=2000)


class ClaimSummary(BaseModel):
    id: UUID
    claim_number: str
    channel: str
    status: ClaimStatus
    status_reason: str | None
    policy_status: str | None
    assigned_to: UUID | None
    flag_count: int
    flag_actions: list[str] = Field(
        default_factory=list,
        description="Distinct open flag types, most urgent first: "
        "priority_handling, senior_review, verify.",
    )
    created_at: datetime
    updated_at: datetime


class InsuredPolicyOut(BaseModel):
    policy_number: str
    effective_from: date
    effective_to: date
    vehicle_year: int | None
    vehicle_make: str | None
    vehicle_model: str | None


class ExtractionOut(BaseModel):
    fields: dict[str, Any]  # a ClaimExtraction with real values restored
    model: str  # 'human' when the latest version is an adjuster's edit
    prompt_version: str
    edited_by_adjuster: bool
    created_at: datetime


class RuleResultOut(BaseModel):
    rule_id: str
    outcome: Literal["pass", "flag", "skipped"]
    message: str
    action: str | None


class PolicyFindingOut(BaseModel):
    citation: str
    section_title: str
    quote: str
    relevance: str
    adjuster_check: str
    similarity: float


class EventOut(BaseModel):
    action: str
    actor_id: UUID | None  # None = the system
    before: dict[str, Any] | None
    after: dict[str, Any] | None
    created_at: datetime


class TelemetryOut(BaseModel):
    calls: int
    tokens_in: int
    tokens_out: int
    latency_ms: int
    cost_usd: float


class ClaimDetail(ClaimSummary):
    raw_text: str
    masked_text: str | None
    insured_policy: InsuredPolicyOut | None
    extraction: ExtractionOut | None
    rule_results: list[RuleResultOut]
    flags: list[RuleResultOut]  # only the flagged ones, most urgent first
    policy_findings: list[PolicyFindingOut]
    events: list[EventOut]
    telemetry: TelemetryOut


class MeOut(BaseModel):
    """The logged-in staff user. The role comes from the profiles table, not the token."""

    id: UUID
    role: Literal["adjuster", "supervisor"]
    email: str | None


class StepMetricsOut(BaseModel):
    step: str
    model: str
    prompt_version: str | None
    calls: int
    avg_latency_ms: int
    avg_tokens_in: int
    avg_tokens_out: int
    total_cost_usd: float


class MetricsOut(BaseModel):
    claims_total: int
    claims_by_status: dict[str, int]
    analyzed_claims: int
    avg_latency_ms: int
    p50_latency_ms: int
    p95_latency_ms: int
    avg_cost_usd: float
    total_cost_usd: float
    avg_tokens_per_claim: int
    analysis_runs: int
    manual_review_rate: float
    by_step: list[StepMetricsOut]
