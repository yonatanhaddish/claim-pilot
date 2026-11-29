"""Embeddings: text → a list of 1536 numbers that captures its meaning.

Texts with similar meaning get vectors that point in similar directions, so
"rear-ended at a red light" lands close to "Collision or Upset Coverage" even
though they share few words. Postgres (pgvector) then finds the nearest sections.

Same pattern as LLMProvider: the app depends on the `Embedder` interface.
- OpenAIEmbedder: the real thing (text-embedding-3-small via OPENAI_EMBEDDING_MODEL)
- FakeEmbedder:   deterministic bag-of-words vectors for tests, with no network, key
                  or cost. Texts that share words come out similar, which is enough
                  to test retrieval logic.

Docs checked 2026-11-24 (developers.openai.com, embeddings guide + API reference):
text-embedding-3-small returns 1536 dimensions by default; up to 2048 inputs and
300k tokens per request; usage is reported as usage.prompt_tokens.
"""

import hashlib
import math
import re
import time
from dataclasses import dataclass
from typing import Any, Protocol

import openai

from app.llm.base import LLMError, describe_api_error

# Must match the vector(1536) column in policy_chunks (migration 0400).
EMBEDDING_DIMENSIONS = 1536


@dataclass(frozen=True)
class EmbeddingUsage:
    model: str
    tokens: int
    latency_ms: int


class Embedder(Protocol):
    name: str
    model: str

    def embed(self, texts: list[str]) -> tuple[list[list[float]], EmbeddingUsage]:
        """One vector per input text, in the same order. Raises LLMError on failure."""
        ...


class OpenAIEmbedder:
    name = "openai"
    BATCH_SIZE = 100  # well under the API's 2048-inputs-per-request limit

    def __init__(
        self, api_key: str, model: str, timeout_seconds: float = 60, client: Any = None
    ) -> None:
        self.model = model
        self._client = client or openai.OpenAI(
            api_key=api_key, timeout=timeout_seconds, max_retries=2
        )

    def embed(self, texts: list[str]) -> tuple[list[list[float]], EmbeddingUsage]:
        vectors: list[list[float]] = []
        tokens = 0
        started = time.perf_counter()
        for start in range(0, len(texts), self.BATCH_SIZE):
            batch = texts[start : start + self.BATCH_SIZE]
            try:
                response = self._client.embeddings.create(model=self.model, input=batch)
            except openai.APIError as exc:
                raise LLMError(f"Embedding call failed: {describe_api_error(exc)}") from exc
            # Sort by index: the API documents order, but be explicit about it.
            vectors.extend(item.embedding for item in sorted(response.data, key=lambda d: d.index))
            tokens += response.usage.prompt_tokens if response.usage else 0
        latency_ms = int((time.perf_counter() - started) * 1000)

        if len(vectors) != len(texts):
            raise LLMError(f"Expected {len(texts)} embeddings, got {len(vectors)}")
        wrong = {len(v) for v in vectors} - {EMBEDDING_DIMENSIONS}
        if wrong:
            raise LLMError(
                f"Model {self.model} returned {wrong.pop()} dimensions; the database expects "
                f"{EMBEDDING_DIMENSIONS}. Use text-embedding-3-small or add a migration."
            )
        return vectors, EmbeddingUsage(self.model, tokens, latency_ms)


_STOPWORDS = frozenset(
    {
        "the", "a", "an", "and", "or", "of", "to", "in", "on", "at", "for", "by", "with",
        "from", "is", "are", "was", "were", "be", "been", "it", "its", "this", "that", "as",
        "not", "no", "any", "my", "your", "our", "we", "you", "i", "me", "he", "she", "they",
        "them",
    }
)  # fmt: skip


class FakeEmbedder:
    """Hashed bag-of-words: each word adds 1 to one of 1536 slots, then length → 1.

    Cosine similarity between two texts then reflects how many words they share.
    Deterministic across runs and machines (md5, not Python's randomized hash()).
    """

    name = "fake"

    def __init__(self, model: str = "fake-embedding") -> None:
        self.model = model
        self.calls: list[list[str]] = []

    @staticmethod
    def _words(text: str) -> list[str]:
        words = re.findall(r"[a-z0-9]+", text.casefold())
        # Crude singular form so "collisions" matches "collision".
        return [w.removesuffix("s") for w in words if w not in _STOPWORDS and len(w) > 1]

    def _vector(self, text: str) -> list[float]:
        vector = [0.0] * EMBEDDING_DIMENSIONS
        for word in self._words(text):
            slot = int(hashlib.md5(word.encode()).hexdigest(), 16) % EMBEDDING_DIMENSIONS
            vector[slot] += 1.0
        norm = math.sqrt(sum(x * x for x in vector))
        if norm == 0:
            # pgvector can't compute cosine distance for an all-zero vector.
            vector[0], norm = 1.0, 1.0
        return [x / norm for x in vector]

    def embed(self, texts: list[str]) -> tuple[list[list[float]], EmbeddingUsage]:
        self.calls.append(list(texts))
        tokens = sum(len(t.split()) for t in texts)
        return [self._vector(t) for t in texts], EmbeddingUsage(self.model, tokens, 1)
