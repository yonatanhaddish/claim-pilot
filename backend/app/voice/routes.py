"""HTTP + WebSocket endpoints for phone intake (all the network I/O lives here).

    POST /voice/incoming   Twilio's "a call came in" webhook → TwiML that streams the audio
    WS   /voice/stream     Twilio Media Stream ⇄ OpenAI Realtime, driven by VoiceCall

Point the Twilio number's "A call comes in" webhook (HTTP POST) at
    https://<api>/voice/incoming
Needs: LLM_PROVIDER=openai, OPENAI_REALTIME_MODEL, OPENAI_TRANSCRIBE_MODEL,
TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, TWILIO_VERIFY_SERVICE_SID, PUBLIC_BASE_URL.
Missing any → the caller hears a polite "not available" message instead of a
broken call.
"""

import asyncio
import contextlib
import json
import logging
from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass, field
from typing import Any, Protocol

import psycopg
from fastapi import APIRouter, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import Response

from app.config import Settings
from app.extraction import load_prompt
from app.pipeline import AnalysisServices
from app.voice import store
from app.voice.call import CallConfig, VoiceCall
from app.voice.otp import TwilioVerify
from app.voice.twilio import (
    UNAVAILABLE,
    explain_bad_signature,
    is_valid_twilio_request,
    say_twiml,
    sign_stream_token,
    stream_twiml,
    transfer_twiml,
    verify_stream_token,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/voice", tags=["voice"])
PROMPT_NAME = store.PROMPT_NAME


class RealtimeConnection(Protocol):
    """The part of the OpenAI SDK's realtime connection we use (faked in tests)."""

    async def send(self, event: dict[str, Any]) -> None: ...

    def __aiter__(self) -> AsyncIterator[Any]: ...


Connector = Callable[[str], AbstractAsyncContextManager[RealtimeConnection]]


class OneTimeCodes(Protocol):
    """Text-message codes (Twilio Verify in production, a fake in tests). Blocking."""

    def send(self, phone: str) -> bool: ...

    def check(self, phone: str, code: str) -> bool: ...


def missing_voice_settings(settings: Settings) -> list[str]:
    checks = {
        "LLM_PROVIDER=openai": settings.llm_provider == "openai",
        "OPENAI_API_KEY": settings.openai_api_key is not None,
        "OPENAI_REALTIME_MODEL": bool(settings.openai_realtime_model),
        "OPENAI_TRANSCRIBE_MODEL": bool(settings.openai_transcribe_model),
        "TWILIO_ACCOUNT_SID": bool(settings.twilio_account_sid),
        "TWILIO_AUTH_TOKEN": settings.twilio_auth_token is not None,
        "TWILIO_VERIFY_SERVICE_SID": bool(settings.twilio_verify_service_sid),
        "PUBLIC_BASE_URL": bool(settings.public_base_url),
        "DATABASE_URL": settings.database_url is not None,
    }
    return [name for name, ok in checks.items() if not ok]


def openai_connector(settings: Settings) -> Connector:
    from openai import AsyncOpenAI

    assert settings.openai_api_key is not None
    client = AsyncOpenAI(api_key=settings.openai_api_key.get_secret_value())

    @contextlib.asynccontextmanager
    async def connect(model: str) -> AsyncIterator[RealtimeConnection]:
        async with client.realtime.connect(model=model, max_retries=0) as conn:
            yield _DictEvents(conn)

    return connect


class _DictEvents:
    """Wraps the SDK connection so events come out as plain dicts."""

    def __init__(self, conn: Any) -> None:
        self._conn = conn

    async def send(self, event: dict[str, Any]) -> None:
        await self._conn.send(event)

    async def __aiter__(self) -> AsyncIterator[dict[str, Any]]:
        async for event in self._conn:
            yield event.model_dump(mode="json", exclude_none=True)


@dataclass
class VoiceRuntime:
    """Shared by every call; built once in create_app()."""

    settings: Settings
    services: AnalysisServices | None
    connector: Connector | None = None  # None → built from settings on first call
    # Runs blocking DB work; tests can replace it to run inline.
    run_db: Callable[..., Any] = field(default=asyncio.to_thread)
    # Builds the tools for one call (tests pass fakes), and saves a finished call.
    tools_factory: Callable[["VoiceRuntime", str], Any] | None = None
    save_call: Callable[[store.CallRecord], None] | None = None
    background: set[asyncio.Task] = field(default_factory=set)

    otp: OneTimeCodes | None = None  # None → Twilio Verify, built on first use

    def db(self) -> psycopg.Connection:
        assert self.settings.database_url is not None
        return psycopg.connect(self.settings.database_url.get_secret_value(), connect_timeout=10)

    def verify(self) -> OneTimeCodes:
        if self.otp is None:
            s = self.settings
            assert s.twilio_account_sid and s.twilio_auth_token and s.twilio_verify_service_sid
            self.otp = TwilioVerify(
                s.twilio_account_sid,
                s.twilio_auth_token.get_secret_value(),
                s.twilio_verify_service_sid,
            )
        return self.otp


class DbVoiceTools:
    """VoiceTools backed by the database and (optionally) Twilio's REST API."""

    def __init__(self, runtime: VoiceRuntime, call_sid: str) -> None:
        self.runtime = runtime
        self.call_sid = call_sid
        self.claim_id: Any = None
        s = runtime.settings
        self.can_transfer = bool(s.voice_transfer_number and s.twilio_account_sid)

    async def find_policy(
        self, full_name: str, phone: str, province: str
    ) -> tuple[Any, str] | None:
        def look_up() -> tuple[Any, str] | None:
            with self.runtime.db() as conn:
                return store.find_policy_phone(conn, full_name, phone, province)

        return await self.runtime.run_db(look_up)

    def _code_phone(self, phone_on_file: str) -> str:
        # Demo only: the synthetic policies have 555 numbers that can't receive texts.
        return self.runtime.settings.voice_demo_phone or phone_on_file

    async def send_code(self, phone: str) -> bool:
        return await self.runtime.run_db(self.runtime.verify().send, self._code_phone(phone))

    async def check_code(self, phone: str, code: str) -> bool:
        return await self.runtime.run_db(self.runtime.verify().check, self._code_phone(phone), code)

    async def policy_vehicle(self, insured_policy_id: Any) -> str | None:
        def look_up() -> str | None:
            with self.runtime.db() as conn:
                return store.policy_vehicle(conn, insured_policy_id)

        return await self.runtime.run_db(look_up)

    async def register_claim(self, transcript: str, insured_policy_id: Any) -> str:
        def create() -> tuple[Any, str]:
            with self.runtime.db() as conn:
                result = store.register_claim(
                    conn, transcript, self.runtime.settings.voice_assignee_email, insured_policy_id
                )
                conn.commit()
                return result

        self.claim_id, number = await self.runtime.run_db(create)
        return number

    async def transfer(self, message: str) -> None:
        s = self.runtime.settings
        if not (self.can_transfer and s.twilio_auth_token and s.voice_transfer_number):
            return

        def update() -> None:
            from twilio.rest import Client

            client = Client(s.twilio_account_sid, s.twilio_auth_token.get_secret_value())
            client.calls(self.call_sid).update(
                twiml=transfer_twiml(s.voice_transfer_number, message)
            )

        await self.runtime.run_db(update)


# --- POST /voice/incoming -------------------------------------------------------------------


@router.post("/incoming")
async def incoming_call(request: Request) -> Response:
    settings: Settings = request.app.state.settings
    missing = missing_voice_settings(settings)
    if missing:
        logger.warning("Voice line not configured: missing %s", ", ".join(missing))
        return Response(say_twiml(UNAVAILABLE), media_type="application/xml")
    assert settings.twilio_auth_token and settings.public_base_url
    base = settings.public_base_url.rstrip("/")
    form = {k: str(v) for k, v in (await request.form()).items()}
    auth_token = settings.twilio_auth_token.get_secret_value()
    expected_url = f"{base}/voice/incoming"
    signature = request.headers.get("X-Twilio-Signature")
    if not is_valid_twilio_request(auth_token, expected_url, form, signature):
        # Behind Render's proxy, the original scheme is in X-Forwarded-Proto.
        scheme = request.headers.get("x-forwarded-proto", request.url.scheme)
        actual_url = f"{scheme}://{request.headers.get('host', '')}{request.url.path}"
        reason = explain_bad_signature(auth_token, expected_url, actual_url, form, signature)
        logger.warning("Rejected /voice/incoming: %s", reason)
        return Response("Invalid Twilio signature", status_code=403)
    call_sid = form.get("CallSid", "")
    stream_url = base.replace("https://", "wss://", 1).replace("http://", "ws://", 1)
    token = sign_stream_token(auth_token, call_sid)
    return Response(stream_twiml(f"{stream_url}/voice/stream", token), media_type="application/xml")


# --- WS /voice/stream -------------------------------------------------------------------------


@router.websocket("/stream")
async def media_stream(ws: WebSocket) -> None:
    runtime: VoiceRuntime = ws.app.state.voice
    settings = runtime.settings
    await ws.accept()
    if missing_voice_settings(settings):
        await ws.close(code=1011)
        return
    assert settings.twilio_auth_token and settings.openai_realtime_model
    start = await _wait_for_start(ws)
    if start is None:
        return
    call_sid = start["start"].get("callSid", "")
    token = (start["start"].get("customParameters") or {}).get("token", "")
    if not verify_stream_token(settings.twilio_auth_token.get_secret_value(), call_sid, token):
        logger.warning("Rejected a media stream with a bad token")
        await ws.close(code=1008)
        return

    tools = (runtime.tools_factory or DbVoiceTools)(runtime, call_sid)
    call = VoiceCall(
        CallConfig(
            instructions=load_prompt(PROMPT_NAME).text,
            model=settings.openai_realtime_model,
            transcribe_model=settings.openai_transcribe_model or "",
            voice=settings.openai_realtime_voice,
            max_call_seconds=settings.voice_max_call_seconds,
        ),
        tools,
    )
    await call.on_twilio(start)
    started = store.utc_now()
    transfer = False
    try:
        transfer = await _run_call(ws, runtime, call)
    except WebSocketDisconnect:
        pass
    except Exception:  # noqa: BLE001  log it; the call still gets saved for a human
        logger.exception("Voice call %s failed", call_sid)
    finally:
        if transfer and hasattr(tools, "transfer"):
            with contextlib.suppress(Exception):
                await tools.transfer("Connecting you to a claims representative now.")
        with contextlib.suppress(Exception):
            await ws.close()
        _save_in_background(runtime, call, tools, started)


async def _wait_for_start(ws: WebSocket) -> dict[str, Any] | None:
    try:
        while True:
            msg = json.loads(await ws.receive_text())
            if msg.get("event") == "start":
                return msg
    except (WebSocketDisconnect, json.JSONDecodeError):
        return None


async def _run_call(ws: WebSocket, runtime: VoiceRuntime, call: VoiceCall) -> bool:
    """Relay until the call ends. Returns True if the call should be transferred."""
    connector = runtime.connector or openai_connector(runtime.settings)
    done = asyncio.Event()
    result = {"transfer": False}

    async with connector(call.config.model) as openai_conn:

        async def dispatch(outs: list) -> None:
            for target, message in outs:
                if target == "twilio":
                    await ws.send_text(json.dumps(message))
                elif target == "openai":
                    await openai_conn.send(message)
                else:  # "end"
                    result["transfer"] = bool(message.get("transfer"))
                    done.set()

        async def from_twilio() -> None:
            while not done.is_set():
                await dispatch(await call.on_twilio(json.loads(await ws.receive_text())))
                if call.ended:
                    done.set()

        async def from_openai() -> None:
            async for event in openai_conn:
                if event.get("type") == "error":
                    logger.warning("Realtime error: %s", (event.get("error") or {}).get("message"))
                await dispatch(await call.on_openai(event))
            done.set()

        async def ticker() -> None:
            while not done.is_set():
                await asyncio.sleep(1)
                await dispatch(call.check_time())

        await openai_conn.send(call.session_update())
        await openai_conn.send(call.greeting())
        tasks = [asyncio.create_task(t()) for t in (from_twilio, from_openai, ticker)]
        tasks.append(asyncio.create_task(done.wait()))
        try:
            finished, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            for task in finished:
                if task.exception() and not isinstance(task.exception(), WebSocketDisconnect):
                    raise task.exception()  # type: ignore[misc]
        finally:
            for task in tasks:
                task.cancel()
    return result["transfer"]


def call_cost(usage: dict[str, int], minutes: float, s: Settings) -> float:
    """USD for one call: each kind of realtime token at its own price, plus transcription.

    Audio costs about 17x text, and re-read (cached) audio about 3% of new audio,
    so pricing every token as audio overstated calls several times over.
    """
    per_1m = {
        "audio_in": s.openai_realtime_price_input_per_1m,
        "audio_out": s.openai_realtime_price_output_per_1m,
        "cached_audio_in": s.openai_realtime_price_cached_audio_input_per_1m,
        "text_in": s.openai_realtime_price_text_input_per_1m,
        "cached_text_in": s.openai_realtime_price_cached_text_input_per_1m,
        "text_out": s.openai_realtime_price_text_output_per_1m,
    }
    tokens = sum(n * per_1m.get(kind, 0) for kind, n in usage.items()) / 1_000_000
    return tokens + minutes * s.openai_transcribe_price_per_minute


def _save_in_background(runtime: VoiceRuntime, call: VoiceCall, tools: Any, started: Any) -> None:
    ended = store.utc_now()
    minutes = max(0.0, (ended - started).total_seconds() / 60)
    record = store.CallRecord(
        call_sid=call.call_sid or "unknown",
        transcript=call.transcript_text(),
        started_at=started,
        ended_at=ended,
        claim_id=getattr(tools, "claim_id", None),
        identity_verified=call.identity_verified,
        insured_policy_id=call.insured_policy_id,
        escalation_reason=call.escalation_reason,
        summary=call.summary,
        model=call.config.model,
        tokens_in=call.tokens_in,
        tokens_out=call.tokens_out,
        cost_usd=call_cost(call.usage, minutes, runtime.settings),
    )

    def save() -> None:
        if runtime.save_call is not None:
            runtime.save_call(record)
            return
        with runtime.db() as conn:
            store.finalize_call(
                conn, record, runtime.services, runtime.settings.voice_assignee_email
            )

    async def run() -> None:
        try:
            await runtime.run_db(save)
        except Exception:  # noqa: BLE001
            logger.exception("Saving voice call %s failed", record.call_sid)

    task = asyncio.get_running_loop().create_task(run())
    runtime.background.add(task)  # keep a reference so it isn't garbage-collected
    task.add_done_callback(runtime.background.discard)
