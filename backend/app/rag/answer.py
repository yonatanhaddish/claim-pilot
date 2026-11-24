"""Retrieved policy sections + claim facts → cited policy findings (the "G" in RAG).

The LLM drafts findings; code decides which ones survive:
    1. citation must be one of the sections we actually retrieved
       (the model can't cite "Section 12.9" from memory or invent one)
    2. quote must really appear in that section's text
    3. no decision language ("covered", "denied", "payout"...) in the model's own
       words: it points to wording, a human decides
Invalid findings get one retry with the exact problems listed. After that they
are dropped, and every drop is recorded so the adjuster can see what was removed.

Statuses:
    ok                   findings (possibly none) passed validation
    no_relevant_policy   nothing scored above the similarity threshold. The LLM
                         isn't called, and the adjuster checks the policy manually.
    needs_manual_review  the LLM or embedding call failed, or every finding was invalid
"""

import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Literal

import psycopg
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.extraction import Prompt, load_prompt, normalize_for_match
from app.llm.base import LLMError, LLMProvider, LLMUsage
from app.llm.embeddings import Embedder, EmbeddingUsage
from app.llm.schema import strict_json_schema
from app.rag.search import RetrievedChunk, SearchResult, claim_query, search_policies
from app.schemas import ClaimExtraction

PROMPT_NAME = "policy_findings_v1"
MAX_ATTEMPTS = 2
MAX_FINDINGS = 5


class PolicyFinding(BaseModel):
    model_config = ConfigDict(extra="forbid")

    citation: str = Field(description="Citation id copied exactly, e.g. 'CP-AUTO 7.2'.")
    quote: str = Field(description="Short passage copied word for word from that section.")
    relevance: str = Field(description="Why this wording matters for this claim's facts.")
    adjuster_check: str = Field(description="What the adjuster should confirm or collect.")


class PolicyFindingsOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    findings: list[PolicyFinding]


@dataclass(frozen=True)
class DroppedFinding:
    finding: PolicyFinding
    reason: str


@dataclass
class PolicyAnswer:
    status: Literal["ok", "no_relevant_policy", "needs_manual_review"]
    prompt_version: str
    query: str = ""
    chunks: list[RetrievedChunk] = field(default_factory=list)
    findings: list[PolicyFinding] = field(default_factory=list)
    dropped: list[DroppedFinding] = field(default_factory=list)
    reason: str | None = None
    attempts: int = 0
    usages: list[LLMUsage] = field(default_factory=list)
    embedding_usage: EmbeddingUsage | None = None

    def chunk_for(self, finding: PolicyFinding) -> RetrievedChunk | None:
        return next((c for c in self.chunks if c.citation == finding.citation), None)


# --- validation (all in code, none of it trusted to the model) ----------------------

# The model's own sentences must not read like a decision. The quote is exempt:
# policy wording itself legitimately says things like "we pay for".
DECISION_LANGUAGE = re.compile(
    r"\b(approv\w*|den(y|ies|ied|ial)|reject\w*|payout|pay(able|ment)|settle\w*"
    r"|(is|are|be|not|fully|partially) covered|coverage (applies|does not apply)"
    r"|is excluded|will be paid)\b",
    re.IGNORECASE,
)


def finding_problems(finding: PolicyFinding, chunks: list[RetrievedChunk]) -> list[str]:
    """Everything wrong with one finding; an empty list means it's valid."""
    chunk = next((c for c in chunks if c.citation == finding.citation.strip()), None)
    if chunk is None:
        allowed = ", ".join(c.citation for c in chunks)
        return [f"citation {finding.citation!r} was not retrieved (allowed: {allowed})"]
    problems = []
    if not finding.quote.strip() or normalize_for_match(finding.quote) not in normalize_for_match(
        chunk.content
    ):
        problems.append(f"quote for {chunk.citation} is not copied word for word from that section")
    for text in (finding.relevance, finding.adjuster_check):
        match = DECISION_LANGUAGE.search(text)
        if match:
            problems.append(
                f"{chunk.citation}: decision language {match.group(0)!r}. "
                "Describe the wording; don't decide coverage or payment"
            )
    return problems


def validate_findings(
    findings: list[PolicyFinding], chunks: list[RetrievedChunk]
) -> tuple[list[PolicyFinding], list[DroppedFinding]]:
    valid: list[PolicyFinding] = []
    dropped: list[DroppedFinding] = []
    seen: set[str] = set()
    for finding in findings:
        problems = finding_problems(finding, chunks)
        if not problems and finding.citation.strip() in seen:
            problems = [f"duplicate finding for {finding.citation}"]
        if problems:
            dropped.append(DroppedFinding(finding, "; ".join(problems)))
            continue
        seen.add(finding.citation.strip())
        valid.append(finding.model_copy(update={"citation": finding.citation.strip()}))
    if len(valid) > MAX_FINDINGS:
        dropped += [DroppedFinding(f, "over the finding limit") for f in valid[MAX_FINDINGS:]]
        valid = valid[:MAX_FINDINGS]
    return valid, dropped


# --- prompt assembly -------------------------------------------------------------------


def claim_facts(extraction: ClaimExtraction) -> str:
    """The facts the model may reason about: no names, contact details or location."""
    facts = {
        "incident_type": extraction.incident_type.value,
        "date_of_loss": (
            extraction.date_of_loss.value.isoformat() if extraction.date_of_loss.value else None
        ),
        "damage_description": extraction.damage_description.value,
        "injuries_reported": extraction.injuries_reported.value,
        "police_report": extraction.police_report.value,
        "other_party_involved": extraction.other_party_involved.value,
    }
    return json.dumps(facts, ensure_ascii=False)


def _user_message(extraction: ClaimExtraction, chunks: list[RetrievedChunk]) -> str:
    sections = "\n\n".join(
        f'<section citation="{c.citation}" title="{c.title}">\n{c.content}\n</section>'
        for c in chunks
    )
    return (
        f"<claim>\n{claim_facts(extraction)}\n</claim>\n\n"
        f"<policy_sections>\n{sections}\n</policy_sections>"
    )


# --- entry points ------------------------------------------------------------------------


def draft_findings(
    extraction: ClaimExtraction,
    chunks: list[RetrievedChunk],
    provider: LLMProvider,
    prompt: Prompt | None = None,
) -> PolicyAnswer:
    """Ask the LLM for findings about already-retrieved chunks, then validate them."""
    prompt = prompt or load_prompt(PROMPT_NAME)
    answer = PolicyAnswer(status="needs_manual_review", prompt_version=prompt.version)
    answer.chunks = list(chunks)
    if not chunks:
        answer.status = "no_relevant_policy"
        answer.reason = "No policy section matched this claim closely enough. Check manually."
        return answer

    schema = strict_json_schema(PolicyFindingsOutput)
    first_message = _user_message(extraction, chunks)
    message = first_message
    problem = "no attempt made"
    got_output = False

    for attempt in range(1, MAX_ATTEMPTS + 1):
        answer.attempts = attempt
        try:
            data, usage = provider.complete_json(prompt.text, message, schema, "policy_findings")
            answer.usages.append(usage)
            output = PolicyFindingsOutput.model_validate(data)
        except (ValidationError, LLMError) as exc:
            problem = str(exc)
            if getattr(exc, "usage", None):  # unusable output still cost tokens
                answer.usages.append(exc.usage)
            message = f"{first_message}\n\nYour previous answer failed: {problem}"
            continue  # keeps any findings from an earlier attempt

        got_output = True
        answer.findings, answer.dropped = validate_findings(output.findings, chunks)
        if not answer.dropped:
            break
        problem = "\n".join(f"- {d.reason}" for d in answer.dropped)
        message = (
            f"{first_message}\n\nSome findings in your previous answer were rejected:\n"
            f"{problem}\nReturn the full corrected list."
        )

    if not got_output:
        answer.reason = f"Policy findings failed after {MAX_ATTEMPTS} attempts: {problem}"
        return answer

    if answer.dropped and not answer.findings:
        answer.reason = "Every drafted finding failed validation. Check the policy manually."
        return answer
    answer.status = "ok"
    return answer


def answer_policy_questions(
    conn: psycopg.Connection,
    extraction: ClaimExtraction,
    embedder: Embedder,
    provider: LLMProvider,
    top_k: int = 5,
    threshold: float = 0.3,
) -> PolicyAnswer:
    """Search the policy chunks in Postgres (pgvector) + draft. Never raises for AI failures."""
    return answer_with_search(
        extraction,
        lambda query: search_policies(conn, embedder, query, top_k=top_k, threshold=threshold),
        provider,
    )


def answer_with_search(
    extraction: ClaimExtraction,
    search: Callable[[str], SearchResult],
    provider: LLMProvider,
) -> PolicyAnswer:
    """Query → `search` → draft + validate findings.

    `search` is the pgvector search in the app, and an in-memory index in the
    evals (app/rag/memory_index.py), so both run exactly the same steps.
    """
    query = claim_query(extraction)
    if not query:
        return PolicyAnswer(
            status="no_relevant_policy",
            prompt_version=PROMPT_NAME,
            reason="Not enough detail about what happened to search the policy. Check manually.",
        )
    try:
        result = search(query)
    except LLMError as exc:
        return PolicyAnswer(
            status="needs_manual_review",
            prompt_version=PROMPT_NAME,
            query=query,
            reason=f"Policy search failed: {exc}",
        )
    answer = draft_findings(extraction, result.chunks, provider)
    answer.query = query
    answer.embedding_usage = result.usage
    return answer
