"""Every rule, including edge cases. Pure functions: no DB, no LLM, pinned 'today'."""

from datetime import date
from typing import Any

import pytest

from app.rules import (
    InsuredPolicy,
    RuleContext,
    date_not_in_future,
    date_within_policy_period,
    flags,
    injury_priority,
    policy_found,
    repair_estimate_threshold,
    required_fields,
    run_rules,
    vehicle_matches_policy,
)
from app.schemas import ClaimExtraction
from tests.fixtures import valid_extraction

TODAY = date(2026, 11, 24)
POLICY = InsuredPolicy(
    policy_number="AUT-4821-0093",
    effective_from=date(2026, 3, 1),
    effective_to=date(2027, 2, 28),
    vehicle_year=2019,
    vehicle_make="Honda",
    vehicle_model="Civic",
)


def field(value: Any, evidence: str = "quote") -> dict[str, Any]:
    return {"value": value, "confidence": 0.9, "evidence": evidence if value is not None else None}


def ctx(policy: InsuredPolicy | None = POLICY, **fields: Any) -> RuleContext:
    """Context from the valid fixture, with selected fields replaced."""
    data = valid_extraction(**{name: field(value) for name, value in fields.items()})
    return RuleContext(ClaimExtraction.model_validate(data), policy, TODAY)


# --- policy_found -----------------------------------------------------------------------


def test_policy_found() -> None:
    assert policy_found(ctx()).outcome == "pass"


def test_policy_missing_is_flagged_for_verification() -> None:
    result = policy_found(ctx(policy=None))
    assert (result.outcome, result.action) == ("flag", "verify")


# --- date_within_policy_period ---------------------------------------------------------


@pytest.mark.parametrize(
    ("loss", "outcome"),
    [
        ("2026-11-23", "pass"),
        ("2026-03-01", "pass"),  # first day is covered
        ("2027-02-28", "pass"),  # last day is covered (inclusive)
        ("2026-02-28", "flag"),  # day before the policy starts
        ("2027-03-01", "flag"),  # day after it ends
    ],
)
def test_policy_period_boundaries(loss: str, outcome: str) -> None:
    assert date_within_policy_period(ctx(date_of_loss=loss)).outcome == outcome


def test_policy_period_skipped_without_date_or_policy() -> None:
    assert date_within_policy_period(ctx(date_of_loss=None)).outcome == "skipped"
    assert date_within_policy_period(ctx(policy=None)).outcome == "skipped"


# --- date_not_in_future ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("loss", "outcome"),
    [("2026-11-23", "pass"), ("2026-11-24", "pass"), ("2026-11-25", "flag")],
)
def test_date_not_in_future(loss: str, outcome: str) -> None:
    assert date_not_in_future(ctx(date_of_loss=loss)).outcome == outcome


def test_date_not_in_future_skipped_when_unknown() -> None:
    assert date_not_in_future(ctx(date_of_loss=None)).outcome == "skipped"


# --- required_fields -------------------------------------------------------------------


def test_required_fields_present() -> None:
    assert required_fields(ctx()).outcome == "pass"


def test_required_fields_lists_every_missing_one() -> None:
    result = required_fields(ctx(location=None, incident_type=None))
    assert result.outcome == "flag"
    assert "location" in result.message and "incident_type" in result.message
    assert "date_of_loss" not in result.message


def test_missing_optional_field_is_not_required() -> None:
    assert required_fields(ctx(time_of_loss=None)).outcome == "pass"


# --- injury_priority ---------------------------------------------------------------------


def test_injury_is_flagged_for_priority_handling() -> None:
    result = injury_priority(ctx(injuries_reported=True))
    assert (result.outcome, result.action) == ("flag", "priority_handling")


def test_no_injury_passes() -> None:
    assert injury_priority(ctx(injuries_reported=False)).outcome == "pass"


def test_unknown_injury_is_skipped_not_passed() -> None:
    result = injury_priority(ctx(injuries_reported=None))
    assert result.outcome == "skipped"
    assert "Confirm" in result.message


# --- repair_estimate_threshold -----------------------------------------------------------


@pytest.mark.parametrize(
    ("cost", "outcome"),
    [(3800, "pass"), (10_000, "pass"), (10_000.01, "flag"), (45_000, "flag")],
)
def test_repair_threshold(cost: float, outcome: str) -> None:
    result = repair_estimate_threshold(ctx(estimated_repair_cost=cost))
    assert result.outcome == outcome
    if outcome == "flag":
        assert result.action == "senior_review"


def test_repair_threshold_is_configurable() -> None:
    context = ctx(estimated_repair_cost=3800)
    custom = RuleContext(context.extraction, POLICY, TODAY, senior_review_threshold=2500)
    assert repair_estimate_threshold(custom).outcome == "flag"


def test_repair_threshold_skipped_without_estimate() -> None:
    assert repair_estimate_threshold(ctx(estimated_repair_cost=None)).outcome == "skipped"


# --- vehicle_matches_policy ----------------------------------------------------------------


def vehicle(year: int | None, make: str | None, model: str | None) -> dict[str, Any]:
    return {"year": year, "make": make, "model": model}


def test_vehicle_matches() -> None:
    assert vehicle_matches_policy(ctx()).outcome == "pass"


@pytest.mark.parametrize(
    ("policy_vehicle", "reported"),
    [
        (("Mazda", "CX-5"), ("mazda", "cx5")),  # case and punctuation
        (("Chevrolet", "Malibu"), ("Chevy", "Malibu")),  # alias
        (("Volkswagen", "Golf"), ("VW", "golf")),
        (("Mazda", "Mazda3"), ("Mazda", "3")),  # make repeated in the model name
        (("Tesla", "Model 3"), ("Tesla", "Model3")),
    ],
)
def test_vehicle_match_tolerates_formatting(
    policy_vehicle: tuple[str, str], reported: tuple[str, str]
) -> None:
    policy = POLICY.model_copy(
        update={"vehicle_make": policy_vehicle[0], "vehicle_model": policy_vehicle[1]}
    )
    context = ctx(policy=policy, vehicle=vehicle(2019, *reported))
    assert vehicle_matches_policy(context).outcome == "pass"


@pytest.mark.parametrize(
    ("reported", "mentions"),
    [
        (vehicle(2019, "Toyota", "Corolla"), "make Toyota"),
        (vehicle(2018, "Honda", "Civic"), "year 2018"),
        (vehicle(2019, "Honda", "Accord"), "model Accord"),
    ],
)
def test_vehicle_mismatch_is_flagged(reported: dict[str, Any], mentions: str) -> None:
    result = vehicle_matches_policy(ctx(vehicle=reported))
    assert (result.outcome, result.action) == ("flag", "verify")
    assert mentions in result.message


def test_partial_vehicle_info_compares_only_known_parts() -> None:
    assert vehicle_matches_policy(ctx(vehicle=vehicle(None, "Honda", None))).outcome == "pass"


def test_vehicle_check_skipped_when_unknown_or_no_policy() -> None:
    assert vehicle_matches_policy(ctx(vehicle=None)).outcome == "skipped"
    assert vehicle_matches_policy(ctx(policy=None)).outcome == "skipped"


# --- run_rules / flags ------------------------------------------------------------------------


def test_clean_claim_has_no_flags() -> None:
    context = ctx()
    results = run_rules(context.extraction, POLICY, TODAY)
    assert len(results) == 7
    assert len({r.rule_id for r in results}) == 7
    assert flags(results) == []
    assert all(r.passed for r in results)


def test_flags_are_sorted_most_urgent_first() -> None:
    context = ctx(
        injuries_reported=True, estimated_repair_cost=25_000, vehicle=vehicle(2019, "Ford", None)
    )
    results = run_rules(context.extraction, POLICY, TODAY)
    assert [r.action for r in flags(results)] == ["priority_handling", "senior_review", "verify"]


def test_skipped_counts_as_passed_but_is_visible() -> None:
    context = ctx(injuries_reported=None)
    result = next(
        r for r in run_rules(context.extraction, POLICY, TODAY) if r.rule_id == "injury_priority"
    )
    assert result.passed is True
    assert result.outcome == "skipped"
