from datetime import date

from app.extraction import empty_extraction_payload, extract_claim, load_prompt
from app.llm import FakeProvider
from app.llm.base import LLMError
from tests.fixtures import CLAIM_TEXT, valid_extraction

REPORTED = date(2026, 11, 24)


def test_valid_extraction() -> None:
    result = extract_claim(CLAIM_TEXT, FakeProvider([valid_extraction()]), reported_on=REPORTED)
    assert result.status == "ok"
    assert result.attempts == 1
    assert result.prompt_version == "extraction_v1"
    assert result.extraction is not None
    assert result.extraction.incident_type.value == "rear_end"
    assert result.extraction.date_of_loss.value == date(2026, 11, 23)
    assert result.extraction.estimated_repair_cost.value == 3800


def test_llm_never_sees_personal_data() -> None:
    fake = FakeProvider([valid_extraction()])
    extract_claim(CLAIM_TEXT, fake, reported_on=REPORTED)
    sent = fake.calls[0].user
    for secret in ("Jordan", "Rivera", "416-555-0142", "AUT-4821-0093", "CBRT 482"):
        assert secret not in sent
    assert "[PHONE_1]" in sent
    assert "2026-11-24" in sent  # report date, for resolving "yesterday"


def test_prompt_is_the_system_message() -> None:
    fake = FakeProvider([valid_extraction()])
    extract_claim(CLAIM_TEXT, fake)
    assert fake.calls[0].system == load_prompt().text
    assert "Never invent values" in fake.calls[0].system


def test_invalid_json_is_retried_with_the_error() -> None:
    fake = FakeProvider(["{oops", valid_extraction()])
    result = extract_claim(CLAIM_TEXT, fake)
    assert result.status == "ok"
    assert result.attempts == 2
    assert "previous answer was rejected" in fake.calls[1].user
    assert "not valid JSON" in fake.calls[1].user


def test_schema_violation_is_retried_with_details() -> None:
    bad = valid_extraction(
        incident_type={"value": "spaceship", "confidence": 0.9, "evidence": "rear-ended"}
    )
    fake = FakeProvider([bad, valid_extraction()])
    assert extract_claim(CLAIM_TEXT, fake).status == "ok"
    assert "incident_type" in fake.calls[1].user


def test_double_failure_goes_to_manual_review_without_raising() -> None:
    fake = FakeProvider(["{oops", "still not json"])
    result = extract_claim(CLAIM_TEXT, fake)
    assert result.status == "needs_manual_review"
    assert result.extraction is None
    assert result.attempts == 2
    assert result.reason and "after 2 attempts" in result.reason
    assert len(fake.calls) == 2  # no third try


def test_provider_outage_goes_to_manual_review() -> None:
    fake = FakeProvider([LLMError("timeout"), LLMError("timeout")])
    result = extract_claim(CLAIM_TEXT, fake)
    assert result.status == "needs_manual_review"
    assert result.reason and "timeout" in result.reason


def test_evidence_must_be_a_quote_from_the_text() -> None:
    invented = valid_extraction(
        police_report={"value": True, "confidence": 0.9, "evidence": "Officer Smith filed it"}
    )
    fake = FakeProvider([invented, invented])
    result = extract_claim(CLAIM_TEXT, fake)
    assert result.status == "needs_manual_review"
    assert "police_report.evidence" in fake.calls[1].user


def test_evidence_check_forgives_case_and_whitespace_only() -> None:
    sloppy = valid_extraction(
        injuries_reported={"value": False, "confidence": 0.9, "evidence": "nobody   WAS hurt."}
    )
    assert extract_claim(CLAIM_TEXT, FakeProvider([sloppy])).status == "ok"


def test_evidence_with_placeholder_is_accepted_and_restored() -> None:
    data = valid_extraction(
        damage_description={
            "value": "Smashed rear bumper",
            "confidence": 0.9,
            "evidence": "(plate [PLATE_1]) has a smashed rear bumper",
        }
    )
    result = extract_claim(CLAIM_TEXT, FakeProvider([data]))
    assert result.status == "ok"
    restored = result.restored_extraction()
    assert restored is not None
    assert restored.damage_description.evidence == "(plate CBRT 482) has a smashed rear bumper"
    assert restored.damage_description.evidence in CLAIM_TEXT


def test_value_without_evidence_is_rejected() -> None:
    data = valid_extraction(location={"value": "Toronto", "confidence": 0.9, "evidence": None})
    fake = FakeProvider([data, valid_extraction()])
    result = extract_claim(CLAIM_TEXT, fake)
    assert result.attempts == 2
    assert "evidence is required" in fake.calls[1].user


def test_null_fields_are_added_to_missing_information() -> None:
    data = valid_extraction(
        time_of_loss={"value": None, "confidence": 0, "evidence": None},
        missing_information=[],
    )
    result = extract_claim(CLAIM_TEXT, FakeProvider([data]))
    assert result.extraction is not None
    assert result.extraction.missing_information == ["time_of_loss"]


def test_empty_payload_is_a_valid_extraction() -> None:
    result = extract_claim("anything", FakeProvider([empty_extraction_payload()]))
    assert result.status == "ok"
    assert result.extraction is not None
    assert len(result.extraction.missing_information) == 10


def test_usage_is_recorded_per_attempt() -> None:
    bad = valid_extraction(incident_type={"value": "nope", "confidence": 1, "evidence": "me"})
    result = extract_claim(CLAIM_TEXT, FakeProvider([bad, valid_extraction()]))
    assert len(result.usages) == 2
    assert result.model == "fake-model"
