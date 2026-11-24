"""LLM providers behind one interface. See base.py."""

from typing import Any

from app.config import Settings
from app.llm.base import LLMError, LLMOutputError, LLMProvider, LLMUsage
from app.llm.embeddings import Embedder, EmbeddingUsage, FakeEmbedder, OpenAIEmbedder
from app.llm.fake import FakeProvider
from app.llm.openai_provider import OpenAIProvider

__all__ = [
    "Embedder",
    "EmbeddingUsage",
    "FakeEmbedder",
    "FakeProvider",
    "LLMError",
    "LLMOutputError",
    "LLMProvider",
    "LLMUsage",
    "OpenAIEmbedder",
    "OpenAIProvider",
    "ProviderConfigError",
    "build_embedder",
    "build_provider",
]


class ProviderConfigError(RuntimeError):
    """LLM_PROVIDER=openai but the key or model is missing."""


def build_provider(settings: Settings, fake_default: dict[str, Any] | None = None) -> LLMProvider:
    if settings.llm_provider == "fake":
        return FakeProvider(default=fake_default)

    missing = [
        name
        for name, value in (
            ("OPENAI_API_KEY", settings.openai_api_key),
            ("OPENAI_MODEL", settings.openai_model),
        )
        if not value
    ]
    if missing:
        raise ProviderConfigError(f"LLM_PROVIDER=openai but {', '.join(missing)} not set")
    assert settings.openai_api_key and settings.openai_model
    return OpenAIProvider(
        api_key=settings.openai_api_key.get_secret_value(),
        model=settings.openai_model,
        reasoning_effort=settings.openai_reasoning_effort or None,
        timeout_seconds=settings.llm_timeout_seconds,
    )


def build_embedder(settings: Settings) -> Embedder:
    """Follows LLM_PROVIDER: fake → FakeEmbedder, openai → OpenAIEmbedder."""
    if settings.llm_provider == "fake":
        return FakeEmbedder()
    missing = [
        name
        for name, value in (
            ("OPENAI_API_KEY", settings.openai_api_key),
            ("OPENAI_EMBEDDING_MODEL", settings.openai_embedding_model),
        )
        if not value
    ]
    if missing:
        raise ProviderConfigError(f"LLM_PROVIDER=openai but {', '.join(missing)} not set")
    assert settings.openai_api_key and settings.openai_embedding_model
    return OpenAIEmbedder(
        api_key=settings.openai_api_key.get_secret_value(),
        model=settings.openai_embedding_model,
        timeout_seconds=settings.llm_timeout_seconds,
    )
