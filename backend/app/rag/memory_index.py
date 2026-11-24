"""Policy search without a database: embed every section once, keep the
vectors in memory, rank by cosine similarity.

Used by the evals (evals/run_evals.py) so they need only an OpenAI key, not a
Supabase connection. It mirrors the SQL search on purpose:
    - same chunks (one per section, parsed by app/rag/ingest.py)
    - same embedded text (Section.embedding_text)
    - same scoring (cosine similarity, like pgvector's `1 - (a <=> b)`)
    - same top-k and threshold
The only difference is exact search here vs the approximate HNSW index in
Postgres, which for 32 sections returns the same results.
"""

import math

from app.llm.embeddings import Embedder, EmbeddingUsage
from app.rag.ingest import PolicyDocument
from app.rag.search import RetrievedChunk, SearchResult


def cosine_similarity(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    norm = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return dot / norm if norm else 0.0


class InMemoryPolicyIndex:
    def __init__(self, documents: list[PolicyDocument], embedder: Embedder) -> None:
        """Embeds every section now (one batched call). Raises LLMError on failure."""
        self.embedder = embedder
        self._chunks: list[RetrievedChunk] = []
        texts: list[str] = []
        for doc in documents:
            for s in doc.sections:
                self._chunks.append(RetrievedChunk(doc.name, s.section, s.title, s.content, 0.0))
                texts.append(s.embedding_text(doc.title))
        self.vectors, self.build_usage = embedder.embed(texts) if texts else ([], None)

    def __len__(self) -> int:
        return len(self._chunks)

    def search(self, query: str, top_k: int = 5, threshold: float = 0.3) -> SearchResult:
        """Top-k sections with similarity > threshold, best first (like match_policy_chunks)."""
        if not query.strip():
            return SearchResult(query, [], EmbeddingUsage(self.embedder.model, 0, 0))
        [vector], usage = self.embedder.embed([query])
        scored = [
            (cosine_similarity(vector, v), chunk)
            for v, chunk in zip(self.vectors, self._chunks, strict=True)
        ]
        scored.sort(key=lambda pair: pair[0], reverse=True)
        chunks = [
            RetrievedChunk(c.policy_name, c.section, c.title, c.content, round(score, 4))
            for score, c in scored[:top_k]
            if score > threshold
        ]
        return SearchResult(query, chunks, usage)
