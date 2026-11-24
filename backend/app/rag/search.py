"""Find the policy sections most relevant to a claim (the "R" in RAG).

    claim extraction → search query → embedding → match_policy_chunks() in Postgres
                     → top-k sections above a similarity threshold

The query is built only from non-identifying fields (incident type, damage,
injuries, police, other party). Embedding is an external API call too, so names,
addresses and policy numbers never go into it.

The threshold matters as much as top-k: without it, a claim about something the
policy doesn't mention would still "retrieve" its 5 least-unrelated sections, and
the next step would cite wording that has nothing to do with the claim.
"""

from dataclasses import dataclass

import psycopg

from app.llm.embeddings import Embedder, EmbeddingUsage
from app.rag.ingest import to_pgvector
from app.schemas import ClaimExtraction

# Plain-language phrasing per incident type: richer text gives a better embedding
# than the enum value "rear_end".
_INCIDENT_PHRASES = {
    "rear_end": "rear-end collision, my vehicle was struck from behind by another vehicle",
    "side_impact": "side impact collision with another vehicle at an intersection",
    "single_vehicle": "single vehicle collision with an object such as a pole or guardrail",
    "theft": "vehicle theft, the car or its parts were stolen",
    "vandalism": "vandalism, malicious damage to the parked vehicle",
    "weather": "weather damage such as hail, windstorm, flood or a falling tree",
    "other": "",
}


@dataclass(frozen=True)
class RetrievedChunk:
    policy_name: str  # "CP-AUTO"
    section: str  # "7.2"
    title: str
    content: str
    similarity: float  # 0..1, higher = closer in meaning

    @property
    def citation(self) -> str:
        """The id the LLM must use and code validates, e.g. 'CP-AUTO 7.2'."""
        return f"{self.policy_name} {self.section}"


@dataclass(frozen=True)
class SearchResult:
    query: str
    chunks: list[RetrievedChunk]
    usage: EmbeddingUsage


def claim_query(extraction: ClaimExtraction) -> str:
    """A search query describing the claim, without personal details.

    Returns "" when we don't know *what happened* (incident type unknown or
    "other", and no damage description). The side facts alone ("someone was
    injured") would match generic auto wording and cite sections that may have
    nothing to do with the claim, so the search is skipped and an adjuster looks
    manually.
    """
    subject: list[str] = []
    incident = extraction.incident_type.value
    if incident and _INCIDENT_PHRASES.get(incident):
        subject.append(_INCIDENT_PHRASES[incident])
    damage = (extraction.damage_description.value or "").strip().rstrip(".")
    if damage:
        subject.append(f"Damage: {damage}")
    if not subject:
        return ""

    details: list[str] = []
    if extraction.injuries_reported.value is True:
        details.append("Someone was injured")
    if extraction.police_report.value is True:
        details.append("Police attended and made a report")
    if extraction.other_party_involved.value is True:
        details.append("Another party was involved")
    return ". ".join(subject + details)


def search_policies(
    conn: psycopg.Connection,
    embedder: Embedder,
    query: str,
    top_k: int = 5,
    threshold: float = 0.3,
) -> SearchResult:
    """Top-k sections with similarity above `threshold`, best first.

    Raises LLMError if the embedding call fails (the caller decides what to do).
    """
    if not query.strip():
        return SearchResult(query, [], EmbeddingUsage(embedder.model, 0, 0))
    [vector], usage = embedder.embed([query])
    rows = conn.execute(
        """
        select p.name, m.section, m.title, m.content, m.similarity
        from public.match_policy_chunks(%s::extensions.vector, %s, %s) m
        join public.policies p on p.id = m.policy_id
        order by m.similarity desc
        """,
        (to_pgvector(vector), top_k, threshold),
    ).fetchall()
    return SearchResult(query, [RetrievedChunk(*row) for row in rows], usage)
