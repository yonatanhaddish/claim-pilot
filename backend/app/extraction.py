"""Claim text → validated, evidence-backed ClaimExtraction.

Flow:
    raw text → mask PII → LLM (strict JSON schema) → Pydantic validation
             → evidence check (every quote must really be in the text)
             → ok
    any failure → retry ONCE, telling the model exactly what was wrong
    second failure → status "needs_manual_review" (never raise, never guess)
"""

import re
from dataclasses import dataclass, field
from datetime import date
from functools import cache
from pathlib import Path
from typing import Any, Literal

from pydantic import ValidationError

from app.llm.base import LLMError, LLMProvider, LLMUsage
from app.llm.schema import strict_json_schema
from app.pii import MaskResult, mask
from app.schemas import ClaimExtraction
from app.timeutil import local_today

PROMPTS_DIR = Path(__file__).resolve().parents[1] / "prompts"
PROMPT_NAME = "extraction_v1"  # bump to extraction_v2 to change the prompt; it's logged
MAX_ATTEMPTS = 2  # first try + one retry


@dataclass(frozen=True)
class Prompt:
    version: str
    text: str


@cache
def load_prompt(name: str = PROMPT_NAME) -> Prompt:
    return Prompt(version=name, text=(PROMPTS_DIR / f"{name}.md").read_text(encoding="utf-8"))


@dataclass
class ExtractionResult:
    status: Literal["ok", "needs_manual_review"]
    masked: MaskResult
    prompt_version: str
    extraction: ClaimExtraction | None = None  # as the model saw it (placeholders kept)
    reason: str | None = None  # why manual review is needed
    attempts: int = 0
    usages: list[LLMUsage] = field(default_factory=list)

    @property
    def model(self) -> str | None:
        return self.usages[-1].model if self.usages else None

    def restored_extraction(self) -> ClaimExtraction | None:
        """The extraction with placeholders swapped back to the real values, for display."""
        if self.extraction is None:
            return None
        data = _map_strings(self.extraction.model_dump(mode="json"), self.masked.unmask)
        return ClaimExtraction.model_validate(data)


# --- evidence check --------------------------------------------------------------

_QUOTES = str.maketrans({"’": "'", "‘": "'", "“": '"', "”": '"'})


def normalize_for_match(text: str) -> str:
    """Forgive differences in case, whitespace and curly quotes, nothing else."""
    return re.sub(r"\s+", " ", text.translate(_QUOTES)).strip().casefold()


def evidence_errors(extraction: ClaimExtraction, source_text: str) -> list[str]:
    """One message per field whose evidence is not a quote from the source text."""
    source = normalize_for_match(source_text)
    errors = []
    for name in extraction.field_names():
        evidence = getattr(extraction, name).evidence
        if evidence and normalize_for_match(evidence) not in source:
            errors.append(
                f"{name}.evidence is not an exact quote from the claim text: {evidence!r}"
            )
    return errors


def _fill_missing(extraction: ClaimExtraction) -> ClaimExtraction:
    """Guarantee every null field is listed in missing_information (done in code, not trusted)."""
    missing = list(extraction.missing_information)
    for name in extraction.field_names():
        if getattr(extraction, name).value is None and name not in missing:
            missing.append(name)
    return extraction.model_copy(update={"missing_information": missing})


# --- main entry point ------------------------------------------------------------


def _user_message(masked_text: str, reported_on: date) -> str:
    return (
        f"Report date (use only to resolve relative dates like 'yesterday'): "
        f"{reported_on.isoformat()}\n\n<claim_text>\n{masked_text}\n</claim_text>"
    )


def _retry_message(original: str, problem: str) -> str:
    return (
        f"{original}\n\nYour previous answer was rejected:\n{problem}\n\n"
        "Return the full corrected JSON. Evidence must be copied exactly from the claim text; "
        "if you cannot quote it, set the value to null."
    )


def extract_claim(
    raw_text: str,
    provider: LLMProvider,
    reported_on: date | None = None,
    prompt: Prompt | None = None,
) -> ExtractionResult:
    prompt = prompt or load_prompt()
    masked = mask(raw_text)
    result = ExtractionResult(
        status="needs_manual_review", masked=masked, prompt_version=prompt.version
    )
    schema = strict_json_schema(ClaimExtraction)
    first_message = _user_message(masked.masked_text, reported_on or local_today())
    message = first_message
    problem = "no attempt made"

    for attempt in range(1, MAX_ATTEMPTS + 1):
        result.attempts = attempt
        try:
            data, usage = provider.complete_json(prompt.text, message, schema, "claim_extraction")
            result.usages.append(usage)
            extraction = ClaimExtraction.model_validate(data)
        except ValidationError as exc:
            problem = _summarize_validation_error(exc)
        except LLMError as exc:  # includes LLMOutputError (bad JSON, refusal, cut off)
            problem = str(exc)
            if getattr(exc, "usage", None):  # unusable output still cost tokens
                result.usages.append(exc.usage)
        else:
            errors = evidence_errors(extraction, masked.masked_text)
            if not errors:
                result.status = "ok"
                result.extraction = _fill_missing(extraction)
                return result
            problem = "\n".join(errors)

        message = _retry_message(first_message, problem)

    result.reason = f"Extraction failed after {MAX_ATTEMPTS} attempts: {problem}"
    return result


def _summarize_validation_error(exc: ValidationError, limit: int = 10) -> str:
    lines = [
        f"{'.'.join(str(p) for p in err['loc']) or '(root)'}: {err['msg']}"
        for err in exc.errors()[:limit]
    ]
    return "Schema validation failed:\n" + "\n".join(lines)


def _map_strings(node: Any, fn: Any) -> Any:
    if isinstance(node, str):
        return fn(node)
    if isinstance(node, list):
        return [_map_strings(item, fn) for item in node]
    if isinstance(node, dict):
        return {key: _map_strings(value, fn) for key, value in node.items()}
    return node


def empty_extraction_payload() -> dict[str, Any]:
    """An all-null extraction: what the fake provider returns by default in dev mode."""
    fields = [name for name in ClaimExtraction.model_fields if name != "missing_information"]
    payload: dict[str, Any] = {
        name: {"value": None, "confidence": 0, "evidence": None} for name in fields
    }
    payload["missing_information"] = list(fields)
    return payload
