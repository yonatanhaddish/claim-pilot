"""Pydantic models: the shape of the AI's output, and of API requests/responses.

Pydantic plays the role Zod plays in TypeScript: it validates data at runtime and
gives typed objects. Here it's the main guard against bad LLM output: if the
model returns a wrong type, an unknown incident type or a confidence of 1.7,
validation fails and we retry or route to manual review.
"""

from datetime import date, time
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

IncidentType = Literal[
    "rear_end", "side_impact", "single_vehicle", "theft", "vandalism", "weather", "other"
]


class _Strict(BaseModel):
    # Unknown keys are an error, not silently dropped.
    model_config = ConfigDict(extra="forbid")


class ExtractedField[T](_Strict):
    """One extracted value plus how sure the model is and where it found it."""

    value: T | None = Field(description="The value, or null if the text does not state it.")
    confidence: float = Field(
        ge=0, le=1, description="0 to 1. How clearly the text supports the value."
    )
    evidence: str | None = Field(
        description="Exact quote copied from the claim text that supports the value. "
        "Null only when value is null."
    )

    @model_validator(mode="after")
    def _value_needs_evidence(self) -> "ExtractedField[T]":
        if self.value is not None and not (self.evidence and self.evidence.strip()):
            raise ValueError("evidence is required when value is not null")
        return self


class Vehicle(_Strict):
    year: int | None = Field(description="Model year, e.g. 2019.")
    make: str | None = Field(description="Manufacturer, e.g. Honda.")
    model: str | None = Field(description="Model name, e.g. Civic.")


class ClaimExtraction(_Strict):
    incident_type: ExtractedField[IncidentType]
    date_of_loss: ExtractedField[date] = Field(description="ISO date YYYY-MM-DD.")
    time_of_loss: ExtractedField[time] = Field(description="24-hour time HH:MM.")
    location: ExtractedField[str]
    vehicle: ExtractedField[Vehicle] = Field(description="The claimant's own vehicle.")
    damage_description: ExtractedField[str]
    estimated_repair_cost: ExtractedField[float] = Field(
        description="Amount in CAD as a number, only if the text states one."
    )
    injuries_reported: ExtractedField[bool]
    police_report: ExtractedField[bool] = Field(
        description="True if police attended or a police report/occurrence number exists."
    )
    other_party_involved: ExtractedField[bool]
    missing_information: list[str] = Field(
        description="Names of fields whose value is null, plus other facts an adjuster "
        "would need but the text does not give."
    )

    def field_names(self) -> list[str]:
        """Names of the ExtractedField attributes (everything except missing_information)."""
        return [name for name in type(self).model_fields if name != "missing_information"]


# --- API ---------------------------------------------------------------------


class ExtractRequest(BaseModel):
    text: str = Field(min_length=1, max_length=10_000, description="Raw claim description.")
    reported_on: date | None = Field(
        default=None, description="Date the claim was reported; used to resolve 'yesterday'."
    )


class ExtractResponse(BaseModel):
    status: Literal["ok", "needs_manual_review"]
    reason: str | None = None
    extraction: ClaimExtraction | None = None  # values/evidence restored to original text
    masked_text: str  # exactly what the LLM saw
    pii_found: dict[str, int]  # e.g. {"PHONE": 1, "NAME": 1}
    prompt_version: str
    model: str | None
    attempts: int
    tokens_in: int
    tokens_out: int
    latency_ms: int
