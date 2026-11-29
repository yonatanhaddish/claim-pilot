"""The call logic (VoiceCall), driven with plain event dicts: no network, no cost."""

import asyncio
import base64
import json

from app.voice.call import END_MARK, CallConfig, VoiceCall


class FakeTools:
    def __init__(self, can_transfer: bool = False, identity_ok: bool = True) -> None:
        self.can_transfer = can_transfer
        self.identity_ok = identity_ok
        self.verified: list[tuple[str, str]] = []
        self.registered: list[str] = []

    async def verify_identity(self, policy_number: str, postal_code: str) -> bool:
        self.verified.append((policy_number, postal_code))
        return self.identity_ok

    async def register_claim(self, transcript: str) -> str:
        self.registered.append(transcript)
        return "CP-10042"


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def make_call(tools: FakeTools | None = None, clock: Clock | None = None) -> VoiceCall:
    call = VoiceCall(
        CallConfig("be nice", "realtime-model", "transcribe-model", max_call_seconds=300),
        tools or FakeTools(),
        clock=clock or Clock(),
    )
    start = {"event": "start", "start": {"streamSid": "MZ1", "callSid": "CA1"}}
    asyncio.run(call.on_twilio(start))
    return call


def run(coro):  # type: ignore[no-untyped-def]
    return asyncio.run(coro)


def tool_call(name: str, args: dict, call_id: str = "c1") -> dict:
    return {
        "type": "response.done",
        "response": {
            "status": "completed",
            "usage": {"input_tokens": 100, "output_tokens": 50},
            "output": [
                {
                    "type": "function_call",
                    "name": name,
                    "call_id": call_id,
                    "arguments": json.dumps(args),
                }
            ],
        },
    }


def test_session_uses_phone_audio_and_configured_models() -> None:
    session = make_call().session_update()["session"]
    assert session["model"] == "realtime-model"
    assert session["audio"]["input"]["format"] == {"type": "audio/pcmu"}
    assert session["audio"]["output"]["format"] == {"type": "audio/pcmu"}
    assert session["audio"]["input"]["transcription"] == {"model": "transcribe-model"}
    assert {t["name"] for t in session["tools"]} == {
        "verify_identity", "submit_claim", "escalate_to_human", "end_call"
    }  # fmt: skip


def test_audio_is_relayed_both_ways() -> None:
    call = make_call()
    out = run(call.on_twilio({"event": "media", "media": {"payload": "AAAA", "timestamp": "20"}}))
    assert out == [("openai", {"type": "input_audio_buffer.append", "audio": "AAAA"})]
    out = run(
        call.on_openai({"type": "response.output_audio.delta", "item_id": "i1", "delta": "BBBB"})
    )
    assert out == [("twilio", {"event": "media", "streamSid": "MZ1", "media": {"payload": "BBBB"}})]


def test_barge_in_stops_playback_and_truncates_what_was_not_heard() -> None:
    call = make_call()
    run(call.on_twilio({"event": "media", "media": {"payload": "", "timestamp": "1000"}}))
    one_second = base64.b64encode(b"\xff" * 8000).decode()  # 8000 bytes of μ-law = 1 s
    run(
        call.on_openai(
            {"type": "response.output_audio.delta", "item_id": "i1", "delta": one_second}
        )
    )
    run(call.on_twilio({"event": "media", "media": {"payload": "", "timestamp": "1400"}}))
    out = run(call.on_openai({"type": "input_audio_buffer.speech_started"}))
    assert ("twilio", {"event": "clear", "streamSid": "MZ1"}) in out
    truncate = next(m for t, m in out if t == "openai")
    assert truncate["type"] == "conversation.item.truncate"
    assert (truncate["item_id"], truncate["content_index"], truncate["audio_end_ms"]) == (
        "i1",
        0,
        400,
    )
    # nothing playing any more → a second speech start does nothing
    assert run(call.on_openai({"type": "input_audio_buffer.speech_started"})) == []


def test_transcript_records_both_sides() -> None:
    call = make_call()
    run(call.on_openai({"type": "response.output_audio_transcript.done", "transcript": "Hello."}))
    run(
        call.on_openai(
            {
                "type": "conversation.item.input_audio_transcription.completed",
                "transcript": "Someone hit my car.",
            }
        )
    )
    assert call.transcript_text() == "Agent: Hello.\nCaller: Someone hit my car."


def test_caller_saying_im_hurt_forces_escalation_in_code() -> None:
    call = make_call()
    out = run(
        call.on_openai(
            {
                "type": "conversation.item.input_audio_transcription.completed",
                "transcript": "I'm hurt",
            }
        )
    )
    assert call.escalation_reason == "injury" and call.ending == "transfer"
    kinds = [m.get("type") or m.get("event") for _, m in out]
    assert kinds == ["response.cancel", "clear", "response.create"]
    assert "911" in out[2][1]["response"]["instructions"]
    # once the handoff line is spoken, we ask Twilio to tell us when it finished playing
    done = run(call.on_openai({"type": "response.done", "response": {"status": "completed"}}))
    assert done == [("twilio", {"event": "mark", "streamSid": "MZ1", "mark": {"name": END_MARK}})]
    # ...and then the call ends, flagged for transfer
    assert run(call.on_twilio({"event": "mark", "mark": {"name": END_MARK}})) == [
        ("end", {"transfer": True})
    ]


def test_nobody_hurt_does_not_escalate() -> None:
    call = make_call()
    run(
        call.on_openai(
            {
                "type": "conversation.item.input_audio_transcription.completed",
                "transcript": "Nobody was hurt.",
            }
        )
    )
    assert call.escalation_reason is None and call.ending is None


def test_identity_tool_and_attempt_limit() -> None:
    tools = FakeTools(identity_ok=False)
    call = make_call(tools)
    out = run(
        call.on_openai(tool_call("verify_identity", {"policy_number": "X", "postal_code": "Y"}))
    )
    result = json.loads(out[0][1]["item"]["output"])
    assert result == {"verified": False}
    assert out[1] == ("openai", {"type": "response.create"})
    out = run(
        call.on_openai(tool_call("verify_identity", {"policy_number": "X", "postal_code": "Y"}))
    )
    assert "Stop asking" in json.loads(out[0][1]["item"]["output"])["note"]
    assert not call.identity_verified and tools.verified == [("X", "Y"), ("X", "Y")]
    assert call.tokens_in == 200 and call.tokens_out == 100


def test_submit_claim_returns_a_real_claim_number_once() -> None:
    tools = FakeTools()
    call = make_call(tools)
    call.transcript.append(("caller", "rear-ended on Queen St"))
    out = run(call.on_openai(tool_call("submit_claim", {"summary": "Rear-end, Queen St."})))
    assert json.loads(out[0][1]["item"]["output"]) == {"claim_number": "CP-10042"}
    run(call.on_openai(tool_call("submit_claim", {"summary": "again"})))
    assert len(tools.registered) == 1 and "Queen St" in tools.registered[0]


def test_model_escalation_uses_simulated_handoff_without_a_transfer_number() -> None:
    call = make_call(FakeTools(can_transfer=False))
    out = run(
        call.on_openai(tool_call("escalate_to_human", {"reason": "caller_request", "summary": "s"}))
    )
    assert call.escalation_reason == "caller_request" and call.summary == "s"
    assert "call them back" in out[1][1]["response"]["instructions"]


def test_end_call_waits_for_the_goodbye_to_finish_playing() -> None:
    call = make_call()
    out = run(call.on_openai(tool_call("end_call", {})))
    assert out == [("twilio", {"event": "mark", "streamSid": "MZ1", "mark": {"name": END_MARK}})]
    assert run(call.on_twilio({"event": "mark", "mark": {"name": END_MARK}})) == [
        ("end", {"transfer": False})
    ]


def test_time_limit_warns_then_ends() -> None:
    clock = Clock()
    call = make_call(clock=clock)
    clock.now += 100
    assert call.check_time() == []
    clock.now += 160  # 260 s: inside the wrap-up window
    warning = call.check_time()
    assert warning and "time limit" in warning[0][1]["response"]["instructions"]
    assert call.check_time() == []  # warned only once
    clock.now += 50  # past 300 s
    assert call.check_time() == [("end", {"transfer": False})]
