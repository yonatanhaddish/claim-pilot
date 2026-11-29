"""OpenAI implementation of LLMProvider, using the Responses API.

Docs checked 2026-11-24 (developers.openai.com): Structured Outputs via
`text={"format": {"type": "json_schema", "strict": True, ...}}`; JSON arrives in
`response.output_text`; token counts in `response.usage.input_tokens/output_tokens`
(confirmed against the installed SDK's types).
"""

import json
import time
from typing import Any

import openai

from app.llm.base import LLMError, LLMOutputError, LLMUsage, describe_api_error


class OpenAIProvider:
    name = "openai"

    def __init__(
        self,
        api_key: str,
        model: str,
        reasoning_effort: str | None = None,
        timeout_seconds: float = 60,
        max_output_tokens: int = 4000,
        client: Any = None,  # injectable for tests
    ) -> None:
        self.model = model
        self.reasoning_effort = reasoning_effort
        self.max_output_tokens = max_output_tokens
        self._client = client or openai.OpenAI(
            api_key=api_key, timeout=timeout_seconds, max_retries=2
        )

    def complete_json(
        self, system: str, user: str, schema: dict[str, Any], schema_name: str
    ) -> tuple[dict[str, Any], LLMUsage]:
        kwargs: dict[str, Any] = {
            "model": self.model,
            "instructions": system,
            "input": user,
            "text": {
                "format": {
                    "type": "json_schema",
                    "name": schema_name,
                    "schema": schema,
                    "strict": True,
                }
            },
            "max_output_tokens": self.max_output_tokens,
            # Don't keep claim data on OpenAI's side after the call.
            "store": False,
        }
        if self.reasoning_effort:
            kwargs["reasoning"] = {"effort": self.reasoning_effort}

        started = time.perf_counter()
        try:
            response = self._client.responses.create(**kwargs)
        except openai.APIError as exc:  # network, auth, rate limit, server error...
            raise LLMError(f"OpenAI call failed: {describe_api_error(exc)}") from exc
        latency_ms = int((time.perf_counter() - started) * 1000)

        usage = LLMUsage(
            model=getattr(response, "model", None) or self.model,
            tokens_in=getattr(response.usage, "input_tokens", 0) if response.usage else 0,
            tokens_out=getattr(response.usage, "output_tokens", 0) if response.usage else 0,
            latency_ms=latency_ms,
        )

        if response.status != "completed":
            detail = getattr(response.incomplete_details, "reason", None) or response.status
            raise LLMOutputError(f"Response incomplete: {detail}", usage=usage)

        for item in response.output or []:
            for part in getattr(item, "content", None) or []:
                if getattr(part, "type", None) == "refusal":
                    raise LLMOutputError(f"Model refused: {part.refusal}", usage=usage)

        raw = response.output_text
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise LLMOutputError(f"Output is not valid JSON: {exc}", raw=raw, usage=usage) from exc
        if not isinstance(data, dict):
            raise LLMOutputError("Output JSON is not an object", raw=raw, usage=usage)
        return data, usage
