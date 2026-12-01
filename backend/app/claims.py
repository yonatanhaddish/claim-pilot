"""Reading claims and the human review step, with roles enforced in code.

The backend's DB connection bypasses RLS, so EVERY query here filters by role
the same way the RLS policies do (migration 0500):
    supervisor → every claim
    adjuster   → only claims assigned to them
A claim the user can't see returns "not found" (404), not "forbidden", so
existence isn't leaked.

Review rules (the human-in-the-loop part):
- "edit": corrected field values are saved as a NEW extraction version
  (model 'human'). The AI's draft is kept. Rules re-run on the edited values.
- "comment": a note for the audit log only; no field or status change.
- "approve": only a human, through this function. Blocked for adjusters when a
  senior_review flag is open (a supervisor must approve). A claim that needed
  manual review needs a note explaining the decision.
- Approved claims are final (409 on further review).
Every review action is written to the append-only audit log.
"""

from datetime import date
from typing import Any
from uuid import UUID

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from pydantic import ValidationError

from app.api_models import ClaimDetail, ClaimSummary, ReviewRequest
from app.auth import CurrentUser
from app.extraction import empty_extraction_payload
from app.pipeline import AnalysisServices, add_event, save_rule_results
from app.policies import get_insured_policy
from app.rules import RuleResult, flags, run_rules
from app.schemas import ClaimExtraction

REVIEWABLE = ("analyzed", "needs_manual_review", "in_review")
EDIT_EVIDENCE = "[entered by adjuster]"


class ClaimError(Exception):
    """A request the API should refuse; carries the HTTP status code."""

    def __init__(self, message: str, status_code: int) -> None:
        super().__init__(message)
        self.status_code = status_code


def _visibility(user: CurrentUser, alias: str = "c") -> tuple[str, tuple]:
    """SQL condition + params: the same rule as the claims RLS policy."""
    if user.is_supervisor:
        return "true", ()
    return f"{alias}.assigned_to = %s", (user.id,)


_SUMMARY_COLUMNS = """
    c.id, c.claim_number, c.channel::text as channel, c.status::text as status,
    c.status_reason, c.policy_status, c.assigned_to, c.created_at, c.updated_at,
    (select count(*) from public.rule_results r
      where r.claim_id = c.id and r.outcome = 'flag') as flag_count,
    -- distinct flag types, most urgent first (same order as rules.flags())
    array(
      select a from (
        select distinct coalesce(r.action::text, 'verify') as a from public.rule_results r
        where r.claim_id = c.id and r.outcome = 'flag'
      ) d
      order by case a when 'priority_handling' then 0 when 'senior_review' then 1 else 2 end
    ) as flag_actions
"""


def list_claims(
    conn: psycopg.Connection, user: CurrentUser, status: str | None = None, limit: int = 50
) -> list[ClaimSummary]:
    condition, params = _visibility(user)
    sql = f"select {_SUMMARY_COLUMNS} from public.claims c where {condition}"
    if status:
        sql += " and c.status::text = %s"
        params = (*params, status)
    sql += " order by c.created_at desc limit %s"
    rows = conn.cursor(row_factory=dict_row).execute(sql, (*params, limit)).fetchall()
    return [ClaimSummary(**row) for row in rows]


def get_visible_claim(conn: psycopg.Connection, user: CurrentUser, claim_id: UUID) -> dict:
    """The claim row, or ClaimError 404 if it doesn't exist OR the user can't see it."""
    condition, params = _visibility(user)
    row = (
        conn.cursor(row_factory=dict_row)
        .execute(
            f"select {_SUMMARY_COLUMNS}, c.raw_text, c.masked_text, c.insured_policy_id"
            f" from public.claims c where c.id = %s and {condition}",
            (claim_id, *params),
        )
        .fetchone()
    )
    if row is None:
        raise ClaimError("Claim not found", 404)
    return row


def _latest_extraction(conn: psycopg.Connection, claim_id: UUID) -> dict | None:
    return (
        conn.cursor(row_factory=dict_row)
        .execute(
            "select fields, model, prompt_version, created_at from public.extractions"
            " where claim_id = %s order by created_at desc limit 1",
            (claim_id,),
        )
        .fetchone()
    )


def _rule_results(conn: psycopg.Connection, claim_id: UUID) -> list[RuleResult]:
    rows = conn.execute(
        "select rule_id, outcome, message, action from public.rule_results"
        " where claim_id = %s order by created_at, rule_id",
        (claim_id,),
    ).fetchall()
    return [RuleResult(rule_id=r[0], outcome=r[1], message=r[2], action=r[3]) for r in rows]


def get_claim_detail(conn: psycopg.Connection, user: CurrentUser, claim_id: UUID) -> ClaimDetail:
    claim = get_visible_claim(conn, user, claim_id)
    cur = conn.cursor(row_factory=dict_row)

    policy = None
    if claim["insured_policy_id"]:
        found = get_insured_policy(conn, claim["insured_policy_id"])
        policy = found.model_dump() if found else None

    extraction = _latest_extraction(conn, claim_id)
    if extraction:
        extraction["edited_by_adjuster"] = extraction["model"] == "human"

    rules = _rule_results(conn, claim_id)
    findings = cur.execute(
        "select citation, section_title, quote, relevance, adjuster_check, similarity"
        " from public.policy_findings where claim_id = %s order by similarity desc",
        (claim_id,),
    ).fetchall()
    events = cur.execute(
        "select action, actor_id, before, after, created_at from public.review_events"
        " where claim_id = %s order by id",
        (claim_id,),
    ).fetchall()
    telemetry = cur.execute(
        """
        select count(*) as calls, coalesce(sum(tokens_in), 0) as tokens_in,
               coalesce(sum(tokens_out), 0) as tokens_out,
               coalesce(sum(latency_ms), 0) as latency_ms,
               coalesce(sum(cost_usd), 0)::float as cost_usd
        from public.llm_calls where claim_id = %s
        """,
        (claim_id,),
    ).fetchone()

    return ClaimDetail(
        **{k: v for k, v in claim.items() if k != "insured_policy_id"},
        insured_policy=policy,
        extraction=extraction,
        rule_results=[r.model_dump() for r in rules],
        flags=[r.model_dump() for r in flags(rules)],
        policy_findings=findings,
        events=events,
        telemetry=telemetry,
    )


# --- review -------------------------------------------------------------------------


def _apply_edits(fields: dict[str, Any], edits: dict[str, Any]) -> ClaimExtraction:
    allowed = [name for name in ClaimExtraction.model_fields if name != "missing_information"]
    unknown = sorted(set(edits) - set(allowed))
    if unknown:
        raise ClaimError(f"Unknown field(s): {', '.join(unknown)}. Allowed: {allowed}", 422)
    if not edits:
        raise ClaimError('"edit" needs at least one entry in field_edits', 422)

    updated = dict(fields)
    missing = [m for m in updated.get("missing_information", []) if m not in edits]
    for name, value in edits.items():
        updated[name] = {
            "value": value,
            "confidence": 1.0,
            "evidence": EDIT_EVIDENCE if value is not None else None,
        }
        if value is None:
            missing.append(name)
    updated["missing_information"] = missing
    try:
        return ClaimExtraction.model_validate(updated)
    except ValidationError as exc:
        details = "; ".join(
            f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in exc.errors()[:5]
        )
        raise ClaimError(f"Invalid field value: {details}", 422) from exc


def review_claim(
    conn: psycopg.Connection,
    user: CurrentUser,
    claim_id: UUID,
    request: ReviewRequest,
    services: AnalysisServices,
    today: date | None = None,
) -> None:
    """Apply one human review action. The caller commits."""
    claim = get_visible_claim(conn, user, claim_id)
    # Lock the row so two reviewers can't race (e.g. edit while approving).
    conn.execute("select 1 from public.claims where id = %s for update", (claim_id,))
    status = claim["status"]
    if status == "approved":
        raise ClaimError("Claim is already approved", 409)
    if status not in REVIEWABLE:
        raise ClaimError(f"Claim must be analyzed before review (status: {status})", 409)

    if request.action == "comment":
        note = (request.note or "").strip()
        if not note:
            raise ClaimError('"comment" needs a note', 422)
        if request.field_edits:
            raise ClaimError('"comment" cannot change fields; use "edit" for that', 422)
        add_event(conn, claim_id, user, "note_added", after={"status": status, "note": note})
        return

    if request.action == "edit":
        latest = _latest_extraction(conn, claim_id)
        fields = latest["fields"] if latest else empty_extraction_payload()
        edited = _apply_edits(fields, request.field_edits)
        conn.execute(
            "insert into public.extractions (claim_id, fields, model, prompt_version)"
            " values (%s, %s, 'human', 'adjuster_edit')",
            (claim_id, Jsonb(edited.model_dump(mode="json"))),
        )
        policy = (
            get_insured_policy(conn, claim["insured_policy_id"])
            if claim["insured_policy_id"]
            else None
        )
        reported_on = today or services.reported_on(claim["created_at"])
        results = run_rules(edited, policy, reported_on, services.senior_review_threshold)
        save_rule_results(conn, claim_id, results)
        conn.execute("update public.claims set status = 'in_review' where id = %s", (claim_id,))
        before_values = {
            name: (fields.get(name) or {}).get("value") for name in request.field_edits
        }
        add_event(
            conn,
            claim_id,
            user,
            "field_edited",
            before={"status": status, "fields": before_values},
            after={
                "status": "in_review",
                "fields": edited.model_dump(mode="json", include=set(request.field_edits)),
                "note": request.note,
            },
        )
        return

    # approve
    open_flags = flags(_rule_results(conn, claim_id))
    if any(f.action == "senior_review" for f in open_flags) and not user.is_supervisor:
        raise ClaimError("This claim is flagged for senior review: a supervisor must approve", 403)
    if status == "needs_manual_review" and not (request.note and request.note.strip()):
        raise ClaimError("A note is required to approve a claim that needed manual review", 422)
    conn.execute("update public.claims set status = 'approved' where id = %s", (claim_id,))
    add_event(
        conn,
        claim_id,
        user,
        "approved",
        before={"status": status},
        after={
            "status": "approved",
            "note": request.note,
            "open_flags": [f"{f.action}:{f.rule_id}" for f in open_flags],
        },
    )
