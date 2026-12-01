"""Twilio webhook + media stream, with a fake Twilio client and a fake OpenAI."""

import contextlib
import json
from collections.abc import AsyncIterator
from typing import Any
from xml.etree import ElementTree

from fastapi.testclient import TestClient
from twilio.request_validator import RequestValidator

from app.config import Settings
from app.llm import FakeProvider
from app.main import create_app
from app.voice.store import CallRecord
from app.voice.twilio import (
    explain_bad_signature,
    sign_stream_token,
    stream_twiml,
    verify_stream_token,
)

AUTH_TOKEN = "test-auth-token"
BASE = "https://claims.example.com"


def voice_settings(**overrides: Any) -> Settings:
    values: dict[str, Any] = {
        "llm_provider": "openai",
        "openai_api_key": "sk-test",
        "openai_model": "m",
        "openai_embedding_model": "e",
        "openai_realtime_model": "realtime-mini",
        "openai_transcribe_model": "transcribe",
        "twilio_account_sid": "AC-test",
        "twilio_auth_token": AUTH_TOKEN,
        "twilio_verify_service_sid": "VA-test",
        "public_base_url": BASE,
        "database_url": "postgresql://unused",
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)  # type: ignore[call-arg]


# --- tokens and TwiML ------------------------------------------------------------------------


def test_stream_token_is_bound_to_the_call_and_expires() -> None:
    token = sign_stream_token("secret", "CA1", now=1000)
    assert verify_stream_token("secret", "CA1", token, now=1050)
    assert not verify_stream_token("secret", "CA2", token, now=1050)  # other call
    assert not verify_stream_token("other", "CA1", token, now=1050)  # other secret
    assert not verify_stream_token("secret", "CA1", token, now=1000 + 121)  # expired
    assert not verify_stream_token("secret", "CA1", "garbage", now=1000)


def test_twiml_connects_a_stream_and_escapes_values() -> None:
    xml = stream_twiml("wss://x/voice/stream", 'a"b')
    assert '<Connect><Stream url="wss://x/voice/stream">' in xml
    param = ElementTree.fromstring(xml).find("./Connect/Stream/Parameter")
    assert param is not None and param.get("value") == 'a"b'  # escaped, parses back intact
    assert xml.index("</Connect>") < xml.index("<Say>")  # goodbye after the stream ends


# --- POST /voice/incoming ----------------------------------------------------------------------


def post_incoming(client: TestClient, form: dict[str, str], signature: str | None) -> Any:
    headers = {"X-Twilio-Signature": signature} if signature else {}
    return client.post("/voice/incoming", data=form, headers=headers)


def make_client(settings: Settings, **voice: Any) -> TestClient:
    app = create_app(
        settings, provider=FakeProvider([]), voice_connector=voice.pop("connector", None)
    )
    for key, value in voice.items():
        setattr(app.state.voice, key, value)
    return TestClient(app)


def test_signed_webhook_gets_a_stream_with_a_valid_token() -> None:
    form = {"CallSid": "CA123", "From": "+14165550100"}
    signature = RequestValidator(AUTH_TOKEN).compute_signature(f"{BASE}/voice/incoming", form)
    response = post_incoming(make_client(voice_settings()), form, signature)
    assert response.status_code == 200
    assert 'url="wss://claims.example.com/voice/stream"' in response.text
    token = response.text.split('name="token" value="')[1].split('"')[0]
    assert verify_stream_token(AUTH_TOKEN, "CA123", token)


def test_unsigned_or_forged_webhooks_are_rejected() -> None:
    client = make_client(voice_settings())
    form = {"CallSid": "CA123"}
    assert post_incoming(client, form, None).status_code == 403
    assert post_incoming(client, form, "forged").status_code == 403
    # signed for a different URL (e.g. someone replaying it elsewhere)
    wrong = RequestValidator(AUTH_TOKEN).compute_signature(
        "https://evil.example/voice/incoming", form
    )
    assert post_incoming(client, form, wrong).status_code == 403


def test_agent_prompt_lets_the_caller_choose_english_or_french() -> None:
    from app.extraction import load_prompt
    from app.voice.routes import PROMPT_NAME

    text = load_prompt(PROMPT_NAME).text
    assert "For English, say English" in text and "Pour le français, dites français" in text
    assert "use ONLY that language" in text
    assert "send_verification_code" in text and "check_verification_code" in text
    assert "ONE question per turn" in text and "confirm ONLY that answer" in text
    assert "do NOT ask for the year, make or model" in text
    assert "I'm an AI assistant" in text and "enregistré" in text  # disclosure in both


class FakeVerify:
    def __init__(self) -> None:
        self.sent: list[str] = []

    def send(self, phone: str) -> bool:
        self.sent.append(phone)
        return True

    def check(self, phone: str, code: str) -> bool:
        return code == "123456"


def test_demo_phone_receives_the_codes_for_synthetic_policies() -> None:
    import asyncio

    from app.voice.routes import DbVoiceTools, VoiceRuntime

    async def inline(func: Any, *args: Any) -> Any:
        return func(*args)

    def tools_for(settings: Settings) -> tuple[DbVoiceTools, FakeVerify]:
        verify = FakeVerify()
        runtime = VoiceRuntime(settings, None, run_db=inline, otp=verify)
        return DbVoiceTools(runtime, "CA1"), verify

    demo, verify = tools_for(voice_settings(voice_demo_phone="+14165550100"))
    assert asyncio.run(demo.send_code("+14165550193"))
    assert verify.sent == ["+14165550100"]  # 555 numbers can't get texts: demo phone does
    assert asyncio.run(demo.check_code("+14165550193", "123456"))
    real, verify = tools_for(voice_settings())
    asyncio.run(real.send_code("+14165550193"))
    assert verify.sent == ["+14165550193"]  # no demo phone: the number on the policy


def test_bad_signature_is_explained_without_revealing_the_token() -> None:
    token = "0123456789abcdef0123456789abcdef"
    form = {"CallSid": "CA1"}
    real = "https://api.example.com/voice/incoming"
    signature = RequestValidator(token).compute_signature(real, form)
    typo = "https://api.example.co/voice/incoming"
    assert "PUBLIC_BASE_URL is wrong" in explain_bad_signature(token, typo, real, form, signature)
    wrong_token = explain_bad_signature("x" * 10, real, real, form, signature)
    assert "TWILIO_AUTH_TOKEN" in wrong_token and "10 characters" in wrong_token
    assert token not in explain_bad_signature(token + " ", real, real, form, "forged")
    assert "no X-Twilio-Signature" in explain_bad_signature(token, real, real, form, None)


def test_unconfigured_line_politely_says_not_available() -> None:
    response = post_incoming(make_client(voice_settings(twilio_auth_token=None)), {}, None)
    assert response.status_code == 200
    assert "not available" in response.text and "<Stream" not in response.text


# --- WS /voice/stream: a whole (fake) call -------------------------------------------------------


class FakeRealtime:
    """Plays a scripted conversation; records what we sent to it."""

    def __init__(self, events: list[dict[str, Any]]) -> None:
        self.events = events
        self.sent: list[dict[str, Any]] = []

    async def send(self, event: dict[str, Any]) -> None:
        self.sent.append(event)

    async def __aiter__(self) -> AsyncIterator[dict[str, Any]]:
        for event in self.events:
            yield event


class FakeTools:
    def __init__(self, runtime: Any, call_sid: str) -> None:
        self.can_transfer = False
        self.claim_id = None

    async def find_policy(self, full_name: str, phone: str, province: str) -> tuple[Any, str]:
        return "policy-1", "+14165550193"

    async def send_code(self, phone: str) -> bool:
        return True

    async def check_code(self, phone: str, code: str) -> bool:
        return True

    async def policy_vehicle(self, insured_policy_id: Any) -> str | None:
        return "2019 Honda Civic"

    async def register_claim(self, transcript: str, insured_policy_id: Any) -> str:
        return "CP-10099"


def start_message(token: str, call_sid: str = "CA9") -> str:
    return json.dumps(
        {
            "event": "start",
            "start": {
                "streamSid": "MZ9",
                "callSid": call_sid,
                "customParameters": {"token": token},
            },
        }
    )


def test_a_full_fake_call_relays_audio_and_saves_the_transcript() -> None:
    realtime = FakeRealtime(
        [
            {
                "type": "response.output_audio_transcript.done",
                "transcript": "Hello, how can I help?",
            },
            {"type": "response.output_audio.delta", "item_id": "i1", "delta": "QUFB"},
            {
                "type": "conversation.item.input_audio_transcription.completed",
                "transcript": "I was rear-ended on Queen Street yesterday. Nobody was hurt.",
            },
            {
                "type": "response.done",
                "response": {
                    "status": "completed",
                    "usage": {"input_tokens": 1000, "output_tokens": 500},
                    "output": [
                        {
                            "type": "function_call",
                            "name": "end_call",
                            "call_id": "c1",
                            "arguments": "{}",
                        }
                    ],
                },
            },
        ]
    )

    @contextlib.asynccontextmanager
    async def connect(model: str) -> AsyncIterator[FakeRealtime]:
        assert model == "realtime-mini"
        yield realtime

    saved: list[CallRecord] = []
    settings = voice_settings(
        openai_realtime_price_input_per_1m=10, openai_realtime_price_output_per_1m=20
    )
    client = make_client(
        settings, connector=connect, tools_factory=FakeTools, save_call=saved.append
    )
    with client.websocket_connect("/voice/stream") as ws:
        ws.send_text(json.dumps({"event": "connected"}))
        ws.send_text(start_message(sign_stream_token(AUTH_TOKEN, "CA9")))
        agent_audio = json.loads(ws.receive_text())
        assert agent_audio == {"event": "media", "streamSid": "MZ9", "media": {"payload": "QUFB"}}
        mark = json.loads(ws.receive_text())
        assert mark["event"] == "mark"  # end_call → wait for the goodbye to finish playing
        ws.send_text(json.dumps({"event": "mark", "mark": {"name": mark["mark"]["name"]}}))

    assert realtime.sent[0]["type"] == "session.update"
    assert realtime.sent[1] == {"type": "response.create"}  # the agent speaks first
    client.close()  # waits for the background save
    assert len(saved) == 1
    record = saved[0]
    assert record.call_sid == "CA9" and record.escalation_reason is None
    assert record.transcript.splitlines() == [
        "Agent: Hello, how can I help?",
        "Caller: I was rear-ended on Queen Street yesterday. Nobody was hurt.",
    ]
    assert record.cost_usd == (1000 * 10 + 500 * 20) / 1_000_000


def test_stream_with_a_bad_token_is_refused_before_any_ai_call() -> None:
    connected: list[str] = []

    @contextlib.asynccontextmanager
    async def connect(model: str) -> AsyncIterator[FakeRealtime]:
        connected.append(model)
        yield FakeRealtime([])

    client = make_client(voice_settings(), connector=connect, tools_factory=FakeTools)
    with client.websocket_connect("/voice/stream") as ws:
        ws.send_text(start_message("bad-token"))
        assert ws.receive()["type"] == "websocket.close"
    assert connected == []  # no OpenAI session was opened (no cost)


def test_call_cost_prices_each_token_kind_separately() -> None:
    from app.voice.routes import call_cost

    s = voice_settings(
        openai_realtime_price_input_per_1m=10,
        openai_realtime_price_output_per_1m=20,
        openai_realtime_price_cached_audio_input_per_1m=0.3,
        openai_realtime_price_text_input_per_1m=0.6,
        openai_realtime_price_cached_text_input_per_1m=0.06,
        openai_realtime_price_text_output_per_1m=2.4,
        openai_transcribe_price_per_minute=0.0045,
    )
    usage = {"audio_in": 1_000_000, "cached_audio_in": 1_000_000, "text_in": 1_000_000}
    assert round(call_cost(usage, 2, s), 4) == round(10 + 0.3 + 0.6 + 2 * 0.0045, 4)
    assert call_cost({}, 0, s) == 0
