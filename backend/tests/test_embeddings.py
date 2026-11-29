"""Embedders: the fake's properties, and the OpenAI one against a stub client (no network)."""

import math
from types import SimpleNamespace
from typing import Any

import httpx
import openai
import pytest

from app.config import Settings
from app.llm import (
    FakeEmbedder,
    LLMError,
    OpenAIEmbedder,
    ProviderConfigError,
    build_embedder,
)
from app.llm.base import describe_api_error
from app.llm.embeddings import EMBEDDING_DIMENSIONS


def cosine(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b, strict=True))  # vectors are unit length


# --- FakeEmbedder ---------------------------------------------------------------------


def test_fake_vectors_have_db_dimensions_and_unit_length() -> None:
    [vector], usage = FakeEmbedder().embed(["rear-end collision on the highway"])
    assert len(vector) == EMBEDDING_DIMENSIONS
    assert math.isclose(math.sqrt(sum(x * x for x in vector)), 1.0)
    assert usage.model == "fake-embedding"


def test_fake_is_deterministic() -> None:
    a, _ = FakeEmbedder().embed(["hail damage to the roof"])
    b, _ = FakeEmbedder().embed(["hail damage to the roof"])
    assert a == b


def test_fake_similarity_follows_shared_words() -> None:
    (query, related, unrelated), _ = FakeEmbedder().embed(
        [
            "rear-end collision damage",
            "Collision coverage pays for collision damage including rear-end",
            "Chocolate cake recipe with flour and sugar",
        ]
    )
    assert cosine(query, related) > 0.5
    assert cosine(query, unrelated) < 0.1


def test_fake_handles_text_without_words() -> None:
    [vector], _ = FakeEmbedder().embed(["!!!"])
    assert math.isclose(sum(x * x for x in vector), 1.0)  # never all zeros


# --- OpenAIEmbedder with a stub client ------------------------------------------------


class StubEmbeddings:
    def __init__(self, dims: int = EMBEDDING_DIMENSIONS, error: Exception | None = None):
        self.dims, self.error = dims, error
        self.calls: list[dict[str, Any]] = []

    def create(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        if self.error:
            raise self.error
        texts = kwargs["input"]
        # Return items in reverse order to prove the embedder sorts by index.
        data = [
            SimpleNamespace(index=i, embedding=[float(i)] * self.dims)
            for i in reversed(range(len(texts)))
        ]
        return SimpleNamespace(data=data, usage=SimpleNamespace(prompt_tokens=3 * len(texts)))


def make_embedder(stub: StubEmbeddings) -> OpenAIEmbedder:
    return OpenAIEmbedder(
        api_key="sk-test", model="text-embedding-3-small", client=SimpleNamespace(embeddings=stub)
    )


def test_openai_embedder_sends_model_and_keeps_order() -> None:
    stub = StubEmbeddings()
    vectors, usage = make_embedder(stub).embed(["a", "b", "c"])
    assert stub.calls[0] == {"model": "text-embedding-3-small", "input": ["a", "b", "c"]}
    assert [v[0] for v in vectors] == [0.0, 1.0, 2.0]
    assert usage.tokens == 9


def test_openai_embedder_batches_large_inputs() -> None:
    stub = StubEmbeddings()
    vectors, usage = make_embedder(stub).embed([f"t{i}" for i in range(250)])
    assert [len(c["input"]) for c in stub.calls] == [100, 100, 50]
    assert len(vectors) == 250
    assert usage.tokens == 750


def test_wrong_dimensions_are_an_error_not_a_db_crash_later() -> None:
    with pytest.raises(LLMError, match="3072 dimensions"):
        make_embedder(StubEmbeddings(dims=3072)).embed(["a"])


def test_api_errors_become_llm_errors() -> None:
    request = httpx.Request("POST", "https://api.openai.com/v1/embeddings")
    error = openai.APIConnectionError(request=request)
    with pytest.raises(LLMError, match="Embedding call failed"):
        make_embedder(StubEmbeddings(error=error)).embed(["a"])


def test_auth_errors_never_carry_key_fragments() -> None:
    request = httpx.Request("POST", "https://api.openai.com/v1/embeddings")
    response = httpx.Response(401, request=request)
    error = openai.AuthenticationError(
        "Incorrect API key provided: sk-abc***********wxyz.", response=response, body=None
    )
    with pytest.raises(LLMError) as caught:
        make_embedder(StubEmbeddings(error=error)).embed(["a"])
    message = str(caught.value)
    assert "sk-abc" not in message and "wxyz" not in message
    assert "HTTP 401" in message and "API key is invalid" in message


def test_describe_api_error_without_a_response() -> None:
    request = httpx.Request("POST", "https://api.openai.com/v1/responses")
    message = describe_api_error(openai.APIConnectionError(request=request))
    assert message == "APIConnectionError (no response from OpenAI)"


# --- build_embedder -------------------------------------------------------------------


def test_build_embedder_fake_by_default(settings: Settings) -> None:
    assert isinstance(build_embedder(settings), FakeEmbedder)


def test_build_embedder_openai_requires_model() -> None:
    settings = Settings(_env_file=None, llm_provider="openai", openai_api_key="sk-x")  # type: ignore[call-arg]
    with pytest.raises(ProviderConfigError, match="OPENAI_EMBEDDING_MODEL"):
        build_embedder(settings)


def test_build_embedder_openai() -> None:
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        llm_provider="openai",
        openai_api_key="sk-x",  # type: ignore[arg-type]
        openai_embedding_model="text-embedding-3-small",
    )
    embedder = build_embedder(settings)
    assert isinstance(embedder, OpenAIEmbedder)
    assert embedder.model == "text-embedding-3-small"
