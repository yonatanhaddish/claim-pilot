"""A scripted LLM for tests and offline development.

    provider = FakeProvider([valid_dict])                       # one good answer
    provider = FakeProvider(["not json", valid_dict])          # bad, then good
    provider = FakeProvider([LLMError("timeout")])             # call fails

Each call pops the next scripted item:
- dict       → returned as the model's JSON output
- str        → treated as raw text that isn't valid JSON (raises LLMOutputError)
- Exception  → raised
When the script runs out, `default` is returned (or an error if there is none).
Every call is recorded in `.calls` so tests can check what was sent, e.g. that
no phone number reached the model.
"""

from collections import deque
from dataclasses import dataclass
from typing import Any

from app.llm.base import LLMOutputError, LLMUsage


@dataclass(frozen=True)
class FakeCall:
    system: str
    user: str
    schema_name: str


class FakeProvider:
    name = "fake"

    def __init__(
        self,
        script: list[dict[str, Any] | str | Exception] | None = None,
        default: dict[str, Any] | None = None,
        model: str = "fake-model",
    ) -> None:
        self._script = deque(script or [])
        self._default = default
        self.model = model
        self.calls: list[FakeCall] = []

    def complete_json(
        self, system: str, user: str, schema: dict[str, Any], schema_name: str
    ) -> tuple[dict[str, Any], LLMUsage]:
        self.calls.append(FakeCall(system, user, schema_name))
        usage = LLMUsage(self.model, tokens_in=len(user) // 4, tokens_out=200, latency_ms=1)

        item: dict[str, Any] | str | Exception | None
        item = self._script.popleft() if self._script else self._default
        if item is None:
            raise LLMOutputError("FakeProvider script is exhausted and has no default")
        if isinstance(item, Exception):
            raise item
        if isinstance(item, str):
            raise LLMOutputError("Output is not valid JSON", raw=item, usage=usage)
        return item, usage
