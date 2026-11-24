"""The in-memory policy index used by the evals mirrors the SQL search."""

import pytest

from app.llm import FakeEmbedder
from app.rag.ingest import load_documents
from app.rag.memory_index import InMemoryPolicyIndex, cosine_similarity


def test_cosine_similarity() -> None:
    assert cosine_similarity([1, 0], [1, 0]) == pytest.approx(1)
    assert cosine_similarity([1, 0], [0, 1]) == pytest.approx(0)
    assert cosine_similarity([0, 0], [1, 0]) == 0


def test_index_embeds_every_section_once_in_one_batch() -> None:
    embedder = FakeEmbedder()
    index = InMemoryPolicyIndex(load_documents(), embedder)
    assert len(index) == 32
    assert len(embedder.calls) == 1 and len(embedder.calls[0]) == 32


def test_search_is_ranked_limited_and_thresholded() -> None:
    index = InMemoryPolicyIndex(load_documents(), FakeEmbedder())
    result = index.search("my car was stolen from the driveway overnight", top_k=3, threshold=-1)
    scores = [c.similarity for c in result.chunks]
    assert len(result.chunks) == 3 and scores == sorted(scores, reverse=True)
    # only sections strictly above the threshold, like match_policy_chunks
    above_zero = index.search("my car was stolen from the driveway overnight", 32, threshold=0)
    assert above_zero.chunks and all(c.similarity > 0 for c in above_zero.chunks)
    assert len(above_zero.chunks) < len(index)
    assert index.search("my car was stolen", top_k=5, threshold=0.999).chunks == []


def test_empty_query_makes_no_embedding_call() -> None:
    embedder = FakeEmbedder()
    index = InMemoryPolicyIndex(load_documents(), embedder)
    assert index.search("   ").chunks == []
    assert len(embedder.calls) == 1  # only the index build
