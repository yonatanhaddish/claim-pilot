from types import SimpleNamespace
from typing import Any

import httpx
import openai
import pytest

from app.config import Settings
from app.llm import FakeProvider, OpenAIProvider, ProviderConfigError, build_provider
from app.llm.base import LLMError, LLMOutputError
from app.llm.schema import strict_json_schema
from app.schemas import ClaimExtraction

# --- strict schema -------------------------------------------------------------------


def _objects(node: Any) -> list[dict]:
    found = []
    if isinstance(node, dict):
        if node.get("type") == "object" and "properties" in node:
            found.append(node)
        for value in node.values():
            found.extend(_objects(value))
    elif isinstance(node, list):
        for value in node:
            found.extend(_objects(value))
    return found


def test_strict_schema_rules() -> None:
    objects = _objects(strict_json_schema(ClaimExtraction))
    assert len(objects) > 5
    for obj in objects:
        assert obj["additionalProperties"] is False
        assert set(obj["required"]) == set(obj["properties"])


def test_strict_schema_drops_unclear_keywords() -> None:
    text = str(strict_json_schema(ClaimExtraction))
    for keyword in ("'title'", "'default'", "'minimum'", "'maximum'", "'format'"):
        assert keyword not in text


# --- fake provider --------------------------------------------------------------------


def test_fake_provider_follows_script_and_records_calls() -> None:
    fake = FakeProvider(["not json", {"ok": True}])
    with pytest.raises(LLMOutputError):
        fake.complete_json("sys", "first", {}, "s")
    data, usage = fake.complete_json("sys", "second", {}, "s")
    assert data == {"ok": True}
    assert usage.model == "fake-model"
    assert [c.user for c in fake.calls] == ["first", "second"]


def test_fake_provider_without_default_errors_when_exhausted() -> None:
    with pytest.raises(LLMOutputError):
        FakeProvider().complete_json("s", "u", {}, "n")


# --- OpenAI provider, with a stand-in client (no network) ------------------------------


class StubResponses:
    def __init__(self, response: Any = None, error: Exception | None = None) -> None:
        self.response = response
        self.error = error
        self.kwargs: dict[str, Any] = {}

    def create(self, **kwargs: Any) -> Any:
        self.kwargs = kwargs
        if self.error:
            raise self.error
        return self.response


def _response(text: str = '{"a": 1}', status: str = "completed", refusal: str | None = None) -> Any:
    content = [SimpleNamespace(type="refusal", refusal=refusal)] if refusal else []
    return SimpleNamespace(
        model="gpt-test-2026",
        status=status,
        output_text=text,
        incomplete_details=SimpleNamespace(reason="max_output_tokens"),
        output=[SimpleNamespace(type="message", content=content)],
        usage=SimpleNamespace(input_tokens=120, output_tokens=45),
    )


def _provider(responses: StubResponses, effort: str | None = "low") -> OpenAIProvider:
    client = SimpleNamespace(responses=responses)
    return OpenAIProvider(
        api_key="sk-test", model="gpt-test", reasoning_effort=effort, client=client
    )


def test_openai_provider_sends_strict_schema_and_parses_output() -> None:
    stub = StubResponses(_response())
    data, usage = _provider(stub).complete_json("system", "user", {"type": "object"}, "x")
    assert data == {"a": 1}
    assert (usage.model, usage.tokens_in, usage.tokens_out) == ("gpt-test-2026", 120, 45)
    assert stub.kwargs["text"]["format"]["strict"] is True
    assert stub.kwargs["store"] is False
    assert stub.kwargs["instructions"] == "system"
    assert stub.kwargs["reasoning"] == {"effort": "low"}


def test_openai_provider_omits_reasoning_when_not_configured() -> None:
    stub = StubResponses(_response())
    _provider(stub, effort=None).complete_json("s", "u", {}, "x")
    assert "reasoning" not in stub.kwargs


@pytest.mark.parametrize(
    "response",
    [
        _response(text="not json"),
        _response(text="[1, 2]"),
        _response(status="incomplete"),
        _response(refusal="I can't help with that"),
    ],
)
def test_openai_provider_unusable_output(response: Any) -> None:
    with pytest.raises(LLMOutputError):
        _provider(StubResponses(response)).complete_json("s", "u", {}, "x")


def test_openai_provider_wraps_api_errors() -> None:
    request = httpx.Request("POST", "https://api.openai.com/v1/responses")
    error = openai.APIConnectionError(request=request)
    with pytest.raises(LLMError, match="APIConnectionError"):
        _provider(StubResponses(error=error)).complete_json("s", "u", {}, "x")


# --- factory ----------------------------------------------------------------------------


def test_build_provider_fake_by_default() -> None:
    assert build_provider(Settings(_env_file=None)).name == "fake"


def test_build_provider_openai_requires_key_and_model() -> None:
    with pytest.raises(ProviderConfigError, match="OPENAI_API_KEY, OPENAI_MODEL"):
        build_provider(Settings(_env_file=None, llm_provider="openai"))


def test_build_provider_openai() -> None:
    settings = Settings(
        _env_file=None, llm_provider="openai", openai_api_key="sk-x", openai_model="m"
    )
    assert build_provider(settings).name == "openai"
