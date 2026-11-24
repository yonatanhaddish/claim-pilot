"""LLM providers behind one interface. See base.py."""

from typing import Any

from app.config import Settings
from app.llm.base import LLMError, LLMOutputError, LLMProvider, LLMUsage
from app.llm.fake import FakeProvider
from app.llm.openai_provider import OpenAIProvider

__all__ = [
    "FakeProvider",
    "LLMError",
    "LLMOutputError",
    "LLMProvider",
    "LLMUsage",
    "OpenAIProvider",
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
