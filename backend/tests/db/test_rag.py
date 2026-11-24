"""Ingestion and vector search against the Supabase test project (rolled back).

Uses FakeEmbedder (bag-of-words), so "relevant" here means "shares words". That's
enough to test the plumbing: upserts, idempotency, the SQL function, the
threshold and the join. Real semantic quality is checked with scripts.try_rag.
"""

from dataclasses import replace

import psycopg

from app.llm import FakeEmbedder, FakeProvider
from app.rag.answer import answer_policy_questions
from app.rag.ingest import ingest_documents, load_documents
from app.rag.search import claim_query, search_policies
from app.schemas import ClaimExtraction
from tests.fixtures import valid_extraction


def _ingest(db: psycopg.Connection) -> FakeEmbedder:
    db.execute("delete from public.policies")  # start clean (rolled back afterwards)
    embedder = FakeEmbedder()
    ingest_documents(db, load_documents(), embedder)
    return embedder


def test_ingest_is_idempotent(db: psycopg.Connection) -> None:
    db.execute("delete from public.policies")
    docs = load_documents()
    first = ingest_documents(db, docs, FakeEmbedder())
    total = sum(len(d.sections) for d in docs)
    assert (first.embedded, first.unchanged) == (total, 0)

    embedder = FakeEmbedder()
    second = ingest_documents(db, docs, embedder)
    assert (second.embedded, second.unchanged) == (0, total)
    assert embedder.calls == []  # nothing sent to the embedding API
    count = db.execute("select count(*) from public.policy_chunks").fetchone()
    assert count == (total,)


def test_changed_and_removed_sections(db: psycopg.Connection) -> None:
    db.execute("delete from public.policies")
    docs = load_documents()
    ingest_documents(db, docs, FakeEmbedder())

    auto = next(d for d in docs if d.name == "CP-AUTO")
    edited = [
        replace(s, content=s.content + " Edited.") if s.section == "7.2" else s
        for s in auto.sections
        if s.section != "10.1"
    ]
    stats = ingest_documents(db, [replace(auto, sections=edited)], FakeEmbedder())
    assert (stats.embedded, stats.deleted) == (1, 1)
    row = db.execute(
        "select c.content from public.policy_chunks c join public.policies p"
        " on p.id = c.policy_id where p.name = 'CP-AUTO' and c.section = '7.2'"
    ).fetchone()
    assert row is not None and row[0].endswith("Edited.")


def test_rear_end_claim_retrieves_collision_section(db: psycopg.Connection) -> None:
    embedder = _ingest(db)
    query = claim_query(ClaimExtraction.model_validate(valid_extraction()))
    result = search_policies(db, embedder, query, top_k=5, threshold=0.1)
    citations = [c.citation for c in result.chunks]
    assert "CP-AUTO 7.2" in citations
    similarities = [c.similarity for c in result.chunks]
    assert similarities == sorted(similarities, reverse=True)
    assert all(s > 0.1 for s in similarities)


def test_unrelated_query_returns_nothing_above_threshold(db: psycopg.Connection) -> None:
    embedder = _ingest(db)
    result = search_policies(db, embedder, "chocolate cake recipe", top_k=5, threshold=0.1)
    assert result.chunks == []


def test_top_k_is_respected(db: psycopg.Connection) -> None:
    embedder = _ingest(db)
    result = search_policies(db, embedder, "collision damage vehicle", top_k=2, threshold=0)
    assert len(result.chunks) == 2


def test_end_to_end_with_fakes(db: psycopg.Connection) -> None:
    embedder = _ingest(db)
    provider = FakeProvider(
        [
            {
                "findings": [
                    {
                        "citation": "CP-AUTO 7.2",
                        "quote": "including a rear-end collision",
                        "relevance": "The claim describes a rear-end collision.",
                        "adjuster_check": "Confirm photos and the repair estimate.",
                    }
                ]
            }
        ]
    )
    extraction = ClaimExtraction.model_validate(valid_extraction())
    answer = answer_policy_questions(db, extraction, embedder, provider, top_k=5, threshold=0.1)
    assert answer.status == "ok"
    assert [f.citation for f in answer.findings] == ["CP-AUTO 7.2"]
    assert answer.embedding_usage is not None
