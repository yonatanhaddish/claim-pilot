"""Deterministic rule checks: plain code, no AI.

The split of work: the LLM turns messy language into fields; these rules make
hard yes/no checks on those fields. Rules are cheap, instant, fully testable and
explainable ("flagged because 12,400 > 10,000"), which an LLM is not.

Every rule is a pure function: same inputs → same output, no I/O. "Today" is a
parameter, so tests can pin the date.

Outcomes:
  pass     no issue found
  flag     a human must act (see `action`)
  skipped  couldn't check, e.g. the date is unknown. Never silently treated as
           a pass: the message says why, and the missing data itself is
           flagged by `required_fields`.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from typing import Literal

from pydantic import BaseModel

from app.schemas import ClaimExtraction

Outcome = Literal["pass", "flag", "skipped"]
Action = Literal["priority_handling", "senior_review", "verify"]

DEFAULT_SENIOR_REVIEW_THRESHOLD = 10_000.0  # CAD
REQUIRED_FIELDS = ("date_of_loss", "location", "incident_type")


class InsuredPolicy(BaseModel):
    """The synthetic insurance contract a claim is checked against."""

    policy_number: str
    effective_from: date
    effective_to: date  # inclusive
    vehicle_year: int | None = None
    vehicle_make: str | None = None
    vehicle_model: str | None = None


class RuleResult(BaseModel):
    rule_id: str
    outcome: Outcome
    message: str
    action: Action | None = None

    @property
    def passed(self) -> bool:
        """True unless a human needs to act (matches the DB column)."""
        return self.outcome != "flag"


@dataclass(frozen=True)
class RuleContext:
    extraction: ClaimExtraction
    policy: InsuredPolicy | None
    today: date
    senior_review_threshold: float = DEFAULT_SENIOR_REVIEW_THRESHOLD


def _pass(rule_id: str, message: str) -> RuleResult:
    return RuleResult(rule_id=rule_id, outcome="pass", message=message)


def _flag(rule_id: str, message: str, action: Action) -> RuleResult:
    return RuleResult(rule_id=rule_id, outcome="flag", message=message, action=action)


def _skip(rule_id: str, message: str) -> RuleResult:
    return RuleResult(rule_id=rule_id, outcome="skipped", message=message)


# --- the rules ------------------------------------------------------------------------


def policy_found(ctx: RuleContext) -> RuleResult:
    rid = "policy_found"
    if ctx.policy is None:
        return _flag(rid, "No matching insured policy found. Verify the policy number.", "verify")
    return _pass(rid, f"Matched policy {ctx.policy.policy_number}.")


def date_within_policy_period(ctx: RuleContext) -> RuleResult:
    rid = "date_within_policy_period"
    loss = ctx.extraction.date_of_loss.value
    if ctx.policy is None:
        return _skip(rid, "Not checked: no insured policy.")
    if loss is None:
        return _skip(rid, "Not checked: date of loss unknown.")
    start, end = ctx.policy.effective_from, ctx.policy.effective_to
    if start <= loss <= end:
        return _pass(rid, f"Date of loss {loss} is within the policy period {start} to {end}.")
    return _flag(
        rid, f"Date of loss {loss} is outside the policy period {start} to {end}.", "verify"
    )


def date_not_in_future(ctx: RuleContext) -> RuleResult:
    rid = "date_not_in_future"
    loss = ctx.extraction.date_of_loss.value
    if loss is None:
        return _skip(rid, "Not checked: date of loss unknown.")
    if loss > ctx.today:
        return _flag(rid, f"Date of loss {loss} is after today ({ctx.today}).", "verify")
    return _pass(rid, f"Date of loss {loss} is not in the future.")


def required_fields(ctx: RuleContext) -> RuleResult:
    rid = "required_fields"
    missing = [name for name in REQUIRED_FIELDS if getattr(ctx.extraction, name).value is None]
    if missing:
        return _flag(rid, f"Missing required information: {', '.join(missing)}.", "verify")
    return _pass(rid, "Date of loss, location and incident type are present.")


def injury_priority(ctx: RuleContext) -> RuleResult:
    rid = "injury_priority"
    injured = ctx.extraction.injuries_reported.value
    if injured is True:
        return _flag(
            rid, "Injury reported: route for priority human handling.", "priority_handling"
        )
    if injured is None:
        return _skip(rid, "Injuries not stated. Confirm with the claimant.")
    return _pass(rid, "No injuries reported.")


def repair_estimate_threshold(ctx: RuleContext) -> RuleResult:
    rid = "repair_estimate_threshold"
    cost = ctx.extraction.estimated_repair_cost.value
    limit = ctx.senior_review_threshold
    if cost is None:
        return _skip(rid, "No repair estimate given.")
    if cost > limit:
        return _flag(
            rid, f"Estimate ${cost:,.0f} is above ${limit:,.0f}: senior review.", "senior_review"
        )
    return _pass(rid, f"Estimate ${cost:,.0f} is within ${limit:,.0f}.")


# Common short forms. Comparison is on normalized text, so add lowercase keys.
_MAKE_ALIASES = {
    "chevy": "chevrolet",
    "vw": "volkswagen",
    "merc": "mercedesbenz",
    "mercedes": "mercedesbenz",
    "benz": "mercedesbenz",
}


def _norm(text: str) -> str:
    """'CX-5' → 'cx5', 'Model 3' → 'model3', 'Mercedes-Benz' → 'mercedesbenz'."""
    return re.sub(r"[^a-z0-9]", "", text.casefold())


def _norm_make(make: str) -> str:
    n = _norm(make)
    return _MAKE_ALIASES.get(n, n)


def _norm_model(model: str, make: str | None) -> str:
    # "Mazda3" on the policy vs "3" in the claim: drop a leading make name.
    n = _norm(model)
    if make and n.startswith(_norm_make(make)) and n != _norm_make(make):
        n = n[len(_norm_make(make)) :]
    return n


def vehicle_matches_policy(ctx: RuleContext) -> RuleResult:
    rid = "vehicle_matches_policy"
    reported = ctx.extraction.vehicle.value
    policy = ctx.policy
    if policy is None:
        return _skip(rid, "Not checked: no insured policy.")
    if reported is None or not (reported.year or reported.make or reported.model):
        return _skip(rid, "Not checked: vehicle not described.")

    on_policy = " ".join(
        str(p) for p in (policy.vehicle_year, policy.vehicle_make, policy.vehicle_model) if p
    )
    mismatches = []
    # Compare only what both sides state; a missing piece is not a mismatch.
    if reported.year and policy.vehicle_year and reported.year != policy.vehicle_year:
        mismatches.append(f"year {reported.year} vs {policy.vehicle_year}")
    if (
        reported.make
        and policy.vehicle_make
        and (_norm_make(reported.make) != _norm_make(policy.vehicle_make))
    ):
        mismatches.append(f"make {reported.make} vs {policy.vehicle_make}")
    if reported.model and policy.vehicle_model:
        make = policy.vehicle_make or reported.make
        if _norm_model(reported.model, make) != _norm_model(policy.vehicle_model, make):
            mismatches.append(f"model {reported.model} vs {policy.vehicle_model}")

    if mismatches:
        return _flag(
            rid,
            f"Reported vehicle differs from the policy ({on_policy}): {'; '.join(mismatches)}.",
            "verify",
        )
    return _pass(rid, f"Reported vehicle is consistent with the policy ({on_policy}).")


RULES: list[Callable[[RuleContext], RuleResult]] = [
    policy_found,
    required_fields,
    date_not_in_future,
    date_within_policy_period,
    vehicle_matches_policy,
    injury_priority,
    repair_estimate_threshold,
]


def run_rules(
    extraction: ClaimExtraction,
    policy: InsuredPolicy | None,
    today: date,
    senior_review_threshold: float = DEFAULT_SENIOR_REVIEW_THRESHOLD,
) -> list[RuleResult]:
    ctx = RuleContext(extraction, policy, today, senior_review_threshold)
    return [rule(ctx) for rule in RULES]


def flags(results: list[RuleResult]) -> list[RuleResult]:
    """Only the results a human must act on, most urgent first."""
    order = {"priority_handling": 0, "senior_review": 1, "verify": 2}
    flagged = [r for r in results if r.outcome == "flag"]
    return sorted(flagged, key=lambda r: order[r.action or "verify"])
