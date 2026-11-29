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


def describe_api_error(exc: Exception) -> str:
    """A short, safe description of an OpenAI SDK error for users and the database.

    The SDK's own message can include fragments of the API key ("Incorrect API key
    provided: sk-ab***xyz"), and it ends up in claims.status_reason, which staff see.
    So keep only the error type and HTTP status, plus a hint for common cases.
    """
    status = getattr(exc, "status_code", None)
    hints = {
        401: "the server's OpenAI API key is invalid",
        403: "the OpenAI key lacks permission for this model",
        404: "the configured model was not found",
        429: "OpenAI rate limit or quota reached",
    }
    name = type(exc).__name__
    if status is None:
        return f"{name} (no response from OpenAI)"
    hint = hints.get(status) or ("OpenAI server error" if status >= 500 else None)
    return f"{name} (HTTP {status}{': ' + hint if hint else ''})"
