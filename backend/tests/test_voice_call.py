"""The call logic (VoiceCall), driven with plain event dicts: no network, no cost."""

import asyncio
import base64
import json

from app.voice.call import END_MARK, CallConfig, VoiceCall

POLICY_ID = "policy-1"
GOOD_CODE = "123456"


class FakeTools:
    """Stands in for the DB + Twilio Verify. Only 'Jordan Rivera' is on file."""

    def __init__(self, can_transfer: bool = False) -> None:
        self.can_transfer = can_transfer
        self.texts_sent: list[str] = []
        self.registered: list[tuple[str, object]] = []

    async def find_policy(self, full_name: str, phone: str, province: str):  # type: ignore[no-untyped-def]
        if full_name == "Jordan Rivera" and phone == "416 555 0193" and province == "Ontario":
            return POLICY_ID, "+14165550193"
        return None

    async def send_code(self, phone: str) -> bool:
        self.texts_sent.append(phone)
        return True

    async def check_code(self, phone: str, code: str) -> bool:
        return phone == "+14165550193" and code == GOOD_CODE

    async def policy_vehicle(self, insured_policy_id: object) -> str | None:
        return "2019 Honda Civic" if insured_policy_id == POLICY_ID else None

    async def register_claim(self, transcript: str, insured_policy_id: object) -> str:
        self.registered.append((transcript, insured_policy_id))
        return "CP-10042"


JORDAN = {"full_name": "Jordan Rivera", "phone_number": "416 555 0193", "province": "Ontario"}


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
        "send_verification_code", "check_verification_code", "submit_claim",
        "escalate_to_human", "end_call",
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
    handoff = out[2][1]["response"]["instructions"]
    assert "specialist" in handoff and "911" not in handoff  # people call 911 first
    # once the handoff line is spoken, we ask Twilio to tell us when it finished playing
    done = run(call.on_openai({"type": "response.done", "response": {"status": "completed"}}))
    assert done == [("twilio", {"event": "mark", "streamSid": "MZ1", "mark": {"name": END_MARK}})]
    # ...and then the call ends, flagged for transfer
    assert run(call.on_twilio({"event": "mark", "mark": {"name": END_MARK}})) == [
        ("end", {"transfer": True})
    ]


def test_only_danger_right_now_mentions_911() -> None:
    for words, reason in [
        ("My passenger is bleeding", "emergency"),
        ("I'm still at the scene on the 401", "at_scene"),
    ]:
        call = make_call()
        out = run(
            call.on_openai(
                {
                    "type": "conversation.item.input_audio_transcription.completed",
                    "transcript": words,
                }
            )
        )
        assert call.escalation_reason == reason
        assert "call 911" in out[2][1]["response"]["instructions"]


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


def reply(out: list) -> dict:  # type: ignore[type-arg]
    """The tool result we sent back to the model."""
    return json.loads(out[0][1]["item"]["output"])


def verify(call: VoiceCall, details: dict | None = None, code: str = GOOD_CODE) -> dict:  # type: ignore[type-arg]
    run(call.on_openai(tool_call("send_verification_code", details or JORDAN)))
    return reply(run(call.on_openai(tool_call("check_verification_code", {"code": code}))))


def test_correct_code_verifies_the_caller_and_links_their_policy() -> None:
    tools = FakeTools()
    call = make_call(tools)
    out = run(call.on_openai(tool_call("send_verification_code", JORDAN)))
    assert reply(out)["status"] == "sent_if_matched"
    assert tools.texts_sent == ["+14165550193"]  # the phone ON FILE gets the code
    out = run(call.on_openai(tool_call("check_verification_code", {"code": GOOD_CODE})))
    assert reply(out)["verified"] is True
    assert reply(out)["vehicle_on_policy"] == "2019 Honda Civic"  # confirm it, don't ask
    assert call.identity_verified and call.insured_policy_id == POLICY_ID


def test_unknown_caller_gets_the_same_reply_and_no_text() -> None:
    tools = FakeTools()
    call = make_call(tools)
    stranger = {"full_name": "Someone Else", "phone_number": "416 555 0000", "province": "Ontario"}
    known = reply(run(call.on_openai(tool_call("send_verification_code", JORDAN))))
    unknown = reply(run(make_call(tools).on_openai(tool_call("send_verification_code", stranger))))
    assert known == unknown  # can't be used to find out who is insured
    assert tools.texts_sent == ["+14165550193"]


def test_no_claim_is_taken_before_verification() -> None:
    tools = FakeTools()
    call = make_call(tools)
    out = run(call.on_openai(tool_call("submit_claim", {"summary": "Rear-end."})))
    assert "not verified" in reply(out)["error"]
    assert tools.registered == [] and call.claim_number is None


def test_three_wrong_codes_hand_the_call_to_a_person() -> None:
    call = make_call()
    run(call.on_openai(tool_call("send_verification_code", JORDAN)))
    for _ in range(2):
        out = run(call.on_openai(tool_call("check_verification_code", {"code": "000000"})))
        assert reply(out)["verified"] is False and call.ending is None
    out = run(call.on_openai(tool_call("check_verification_code", {"code": "000000"})))
    assert call.escalation_reason == "identity_not_verified" and call.ending == "transfer"
    assert "couldn't verify" in out[1][1]["response"]["instructions"]
    assert not call.identity_verified


def test_codes_can_be_resent_once_then_hand_off() -> None:
    tools = FakeTools()
    call = make_call(tools)
    typo = {**JORDAN, "phone_number": "416 555 0199"}
    run(call.on_openai(tool_call("send_verification_code", typo)))  # no match: nothing sent
    run(call.on_openai(tool_call("send_verification_code", JORDAN)))  # corrected: sent
    assert tools.texts_sent == ["+14165550193"]
    run(call.on_openai(tool_call("send_verification_code", JORDAN)))  # third request
    assert call.escalation_reason == "identity_not_verified"


def test_submit_claim_returns_a_real_claim_number_once() -> None:
    tools = FakeTools()
    call = make_call(tools)
    verify(call)
    call.transcript.append(("caller", "rear-ended on Queen St"))
    out = run(call.on_openai(tool_call("submit_claim", {"summary": "Rear-end, Queen St."})))
    assert reply(out) == {"claim_number": "CP-10042"}
    run(call.on_openai(tool_call("submit_claim", {"summary": "again"})))
    assert len(tools.registered) == 1
    transcript, policy_id = tools.registered[0]
    assert "Queen St" in transcript and policy_id == POLICY_ID
    assert call.tokens_in > 0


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


def test_turn_detection_waits_for_the_caller_to_finish() -> None:
    session = make_call().session_update()["session"]
    assert session["audio"]["input"]["turn_detection"] == {
        "type": "semantic_vad",
        "eagerness": "low",
    }


def test_transcript_keeps_the_order_people_spoke_in() -> None:
    call = make_call()

    def added(item_id: str, role: str) -> dict:  # type: ignore[type-arg]
        return {
            "type": "conversation.item.added",
            "item": {"id": item_id, "type": "message", "role": role},
        }

    run(call.on_openai(added("u1", "user")))  # caller reads the code
    run(call.on_openai(added("a1", "assistant")))  # agent starts replying
    # the agent's words arrive BEFORE the caller's transcription
    run(
        call.on_openai(
            {
                "type": "response.output_audio_transcript.done",
                "item_id": "a1",
                "transcript": "Verified.",
            }
        )
    )
    run(
        call.on_openai(
            {
                "type": "conversation.item.input_audio_transcription.completed",
                "item_id": "u1",
                "transcript": "885178",
            }
        )
    )
    assert call.transcript_text().splitlines() == ["Caller: 885178", "Agent: Verified."]


def test_usage_is_counted_by_token_kind() -> None:
    call = make_call()
    usage = {
        "input_tokens": 1000,
        "output_tokens": 300,
        "input_token_details": {
            "text_tokens": 600,
            "audio_tokens": 400,
            "cached_tokens": 500,
            "cached_tokens_details": {"text_tokens": 400, "audio_tokens": 100},
        },
        "output_token_details": {"text_tokens": 50, "audio_tokens": 250},
    }
    run(
        call.on_openai(
            {"type": "response.done", "response": {"status": "completed", "usage": usage}}
        )
    )
    assert call.usage == {
        "text_in": 200,
        "audio_in": 300,
        "cached_text_in": 400,
        "cached_audio_in": 100,
        "text_out": 50,
        "audio_out": 250,
    }
    assert (call.tokens_in, call.tokens_out) == (1000, 300)
