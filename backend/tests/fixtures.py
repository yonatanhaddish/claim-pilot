"""Shared test data: a synthetic claim and a correct extraction for it."""

from copy import deepcopy
from typing import Any

CLAIM_TEXT = (
    "Hi, this is Jordan Rivera, policy AUT-4821-0093. Yesterday around 5:30pm I was "
    "stopped at a red light on Queen St W in Toronto when another car rear-ended me. "
    "My 2019 Honda Civic (plate CBRT 482) has a smashed rear bumper and the trunk "
    "won't close. Nobody was hurt. Police attended and gave me a report number. "
    "The body shop quoted about $3,800. Call me at 416-555-0142."
)

_VALID: dict[str, Any] = {
    "incident_type": {
        "value": "rear_end",
        "confidence": 0.97,
        "evidence": "another car rear-ended me",
    },
    "date_of_loss": {"value": "2026-11-23", "confidence": 0.8, "evidence": "Yesterday"},
    "time_of_loss": {"value": "17:30", "confidence": 0.7, "evidence": "around 5:30pm"},
    "location": {
        "value": "Queen St W, Toronto",
        "confidence": 0.9,
        "evidence": "on Queen St W in Toronto",
    },
    "vehicle": {
        "value": {"year": 2019, "make": "Honda", "model": "Civic"},
        "confidence": 0.95,
        "evidence": "My 2019 Honda Civic",
    },
    "damage_description": {
        "value": "Smashed rear bumper; trunk won't close",
        "confidence": 0.9,
        "evidence": "has a smashed rear bumper and the trunk won't close",
    },
    "estimated_repair_cost": {
        "value": 3800,
        "confidence": 0.8,
        "evidence": "The body shop quoted about $3,800",
    },
    "injuries_reported": {"value": False, "confidence": 0.95, "evidence": "Nobody was hurt."},
    "police_report": {
        "value": True,
        "confidence": 0.9,
        "evidence": "Police attended and gave me a report number",
    },
    "other_party_involved": {"value": True, "confidence": 0.95, "evidence": "another car"},
    "missing_information": ["other driver's insurance details"],
}


def valid_extraction(**overrides: Any) -> dict[str, Any]:
    """A fresh copy of a correct extraction; overrides replace whole fields."""
    data = deepcopy(_VALID)
    data.update(overrides)
    return data
