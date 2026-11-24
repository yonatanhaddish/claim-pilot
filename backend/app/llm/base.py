"""The provider interface every LLM backend implements.

Why an interface: the rest of the app calls `provider.complete_json(...)` and
never imports `openai` directly. That gives us:
- tests with FakeProvider (no network, no key, no cost, deterministic)
- swapping OpenAI for Claude later by adding one class
"""

from dataclasses import dataclass
from typing import Any, Protocol


@dataclass(frozen=True)
class LLMUsage:
    model: str
    tokens_in: int
    tokens_out: int
    latency_ms: int


class LLMError(Exception):
    """The call failed (network, auth, rate limit, timeout...)."""


class LLMOutputError(LLMError):
    """The call worked but the output is unusable (not JSON, refusal, cut off)."""

    def __init__(
        self, message: str, raw: str | None = None, usage: "LLMUsage | None" = None
    ) -> None:
        super().__init__(message)
        self.raw = raw
        # The call still cost tokens: keep the usage so telemetry can count it.
        self.usage = usage


class LLMProvider(Protocol):
    name: str

    def complete_json(
        self, system: str, user: str, schema: dict[str, Any], schema_name: str
    ) -> tuple[dict[str, Any], LLMUsage]:
        """Return the model's JSON output parsed into a dict, plus usage.

        `schema` is a JSON Schema the output must follow (see schema.py).
        Raises LLMOutputError for unusable output, LLMError for failed calls.
        """
        ...
