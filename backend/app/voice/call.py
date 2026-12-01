"""One phone call: the logic between Twilio's audio stream and the Realtime model.

This class has NO network code. It takes an incoming event (from Twilio or
from OpenAI) and returns the messages to send, so every decision is testable
with plain dicts (tests/test_voice_call.py). app/voice/routes.py does the I/O.

    Twilio → us          media (caller audio)      → OpenAI input_audio_buffer.append
    OpenAI → us          response.output_audio.delta → Twilio media (agent voice)
    caller starts talking while the agent speaks (barge-in):
                         Twilio "clear" (stop playback) + OpenAI truncate (so the
                         model knows what the caller actually heard)
    caller sentence transcribed → transcript + code-level escalation check
    model calls a tool   send_verification_code / check_verification_code (text-message
                         code; submit_claim is refused until it passes) / submit_claim /
                         escalate_to_human / end_call

Ending a call politely: the farewell or handoff line is spoken first, then we
send Twilio a "mark"; Twilio echoes it once that audio has finished playing,
and only then does the call end (or get transferred).
"""

import json
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

from app.voice.escalation import detect_escalation

Out = tuple[Literal["twilio", "openai", "end"], dict[str, Any]]
END_MARK = "claimpilot-end"
MAX_CODE_SENDS = 2  # the caller may correct their details once
MAX_CODE_CHECKS = 3  # wrong codes before the call is handed to a person
IDENTITY_FAILED = "identity_not_verified"
# Same answer whether or not the details matched, so callers can't probe who is insured.
CODE_SENT_REPLY = (
    "Tell the caller: if these details match a policy, a code was just texted to the phone "
    "number on file. Ask them to read the code out."
)
WRAP_UP_SECONDS = 45  # warn the model this long before the hard limit
WRAP_UP_INSTRUCTIONS = (
    "The call time limit is almost reached. In the caller's chosen language, briefly tell the "
    "caller an adjuster will call "
    "them back to finish, give the claim number if you have one, say goodbye and call end_call."
)

ESCALATION_REASONS = [
    "caller_request",
    "emergency",
    "injury",
    "at_scene",
    "distress",
    "misunderstanding",
    "out_of_scope",
]
# Danger while the caller is on the phone: the only cases where we mention 911.
EMERGENCY_REASONS = ("emergency", "at_scene")

TOOLS: list[dict[str, Any]] = [
    {
        "type": "function",
        "name": "send_verification_code",
        "description": "Identity step 1: look up the caller's policy by full name, phone number "
        "and province, and text a one-time code to the phone on file.",
        "parameters": {
            "type": "object",
            "properties": {
                "full_name": {"type": "string", "description": "e.g. Jordan Rivera"},
                "phone_number": {"type": "string", "description": "e.g. 416 555 0193"},
                "province": {"type": "string", "description": "e.g. Ontario"},
            },
            "required": ["full_name", "phone_number", "province"],
        },
    },
    {
        "type": "function",
        "name": "check_verification_code",
        "description": "Identity step 2: check the code the caller read out.",
        "parameters": {
            "type": "object",
            "properties": {"code": {"type": "string", "description": "digits only, e.g. 123456"}},
            "required": ["code"],
        },
    },
    {
        "type": "function",
        "name": "submit_claim",
        "description": "Register the claim AFTER the caller confirmed your read-back summary. "
        "Only works once the caller's identity is verified. "
        "Returns the claim number to give the caller.",
        "parameters": {
            "type": "object",
            "properties": {
                "summary": {"type": "string", "description": "The summary the caller confirmed."}
            },
            "required": ["summary"],
        },
    },
    {
        "type": "function",
        "name": "escalate_to_human",
        "description": "Hand the call to a person. Use 'emergency' for danger right now "
        "(bleeding, unconscious, trapped, fire), 'at_scene' if they're still at the scene, "
        "'injury' for any other injury; also for requests for a human, distress, repeated "
        "misunderstanding or out-of-scope requests.",
        "parameters": {
            "type": "object",
            "properties": {
                "reason": {"type": "string", "enum": ESCALATION_REASONS},
                "summary": {"type": "string", "description": "What you collected so far."},
            },
            "required": ["reason", "summary"],
        },
    },
    {
        "type": "function",
        "name": "end_call",
        "description": "End the call after saying goodbye.",
        "parameters": {"type": "object", "properties": {}},
    },
]


class VoiceTools(Protocol):
    """What a call needs from the rest of the system (DB, Twilio). Faked in tests."""

    can_transfer: bool

    # (policy id, phone on file) if name + phone + province match a policy, else None
    async def find_policy(
        self, full_name: str, phone: str, province: str
    ) -> tuple[Any, str] | None: ...

    async def send_code(self, phone: str) -> bool: ...  # text a one-time code

    async def check_code(self, phone: str, code: str) -> bool: ...

    async def policy_vehicle(self, insured_policy_id: Any) -> str | None: ...  # "2019 Honda Civic"

    async def register_claim(self, transcript: str, insured_policy_id: Any) -> str: ...


@dataclass
class CallConfig:
    instructions: str
    model: str
    transcribe_model: str
    voice: str = "marin"
    max_call_seconds: int = 300


@dataclass
class VoiceCall:
    config: CallConfig
    tools: VoiceTools
    clock: Callable[[], float] = time.monotonic

    stream_sid: str | None = None
    call_sid: str | None = None
    transcript: list[tuple[str, str]] = field(default_factory=list)  # (speaker, text)
    identity_verified: bool = False
    insured_policy_id: Any = None  # set only after a correct code
    code_sends: int = 0
    code_checks: int = 0
    claim_number: str | None = None
    summary: str | None = None
    escalation_reason: str | None = None
    ending: Literal[None, "goodbye", "transfer"] = None
    ended: bool = False
    tokens_in: int = 0
    tokens_out: int = 0
    # token counts by kind (text/audio, cached or not): they're priced very differently
    usage: dict[str, int] = field(default_factory=dict)
    started_at: float = 0.0
    _warned: bool = False
    # the policy the code was sent for; never shown to the model
    _pending: tuple[Any, str] | None = None
    # conversation order: item id → its line in `transcript` (filled in when transcribed)
    _slots: dict[str, int] = field(default_factory=dict)
    # barge-in bookkeeping
    _latest_media_ms: int = 0
    _item_id: str | None = None
    _item_started_ms: int | None = None
    _item_audio_ms: int = 0

    # --- setup ------------------------------------------------------------------------------

    def session_update(self) -> dict[str, Any]:
        return {
            "type": "session.update",
            "session": {
                "type": "realtime",
                "model": self.config.model,
                "output_modalities": ["audio"],
                "instructions": self.config.instructions,
                "audio": {
                    # Twilio sends and expects G.711 μ-law, 8 kHz: no conversion needed.
                    "input": {
                        "format": {"type": "audio/pcmu"},
                        # Semantic VAD waits until the caller has finished their thought
                        # ("low" = patient), instead of jumping in at every short pause.
                        "turn_detection": {"type": "semantic_vad", "eagerness": "low"},
                        "transcription": {"model": self.config.transcribe_model},
                    },
                    "output": {"format": {"type": "audio/pcmu"}, "voice": self.config.voice},
                },
                "tools": TOOLS,
                "tool_choice": "auto",
            },
        }

    def greeting(self) -> dict[str, Any]:
        return {"type": "response.create"}  # the instructions say what to say first

    def transcript_text(self) -> str:
        names = {"caller": "Caller", "agent": "Agent"}
        return "\n".join(f"{names[who]}: {text}" for who, text in self.transcript if text)

    # --- events from Twilio ------------------------------------------------------------------

    async def on_twilio(self, msg: dict[str, Any]) -> list[Out]:
        event = msg.get("event")
        if event == "start":
            start = msg["start"]
            self.stream_sid = start["streamSid"]
            self.call_sid = start["callSid"]
            self.started_at = self.clock()
            return []
        if event == "media":
            self._latest_media_ms = int(msg["media"].get("timestamp", 0))
            return [
                ("openai", {"type": "input_audio_buffer.append", "audio": msg["media"]["payload"]})
            ]
        if event == "mark" and msg.get("mark", {}).get("name") == END_MARK:
            return self._finish()
        if event == "stop":
            self.ended = True
            return []
        return []

    # --- events from OpenAI ------------------------------------------------------------------

    async def on_openai(self, event: dict[str, Any]) -> list[Out]:
        kind = event.get("type")
        if kind == "response.output_audio.delta":
            return self._agent_audio(event)
        if kind == "input_audio_buffer.speech_started":
            return self._barge_in()
        if kind == "conversation.item.added":
            self._reserve_line(event.get("item") or {})
            return []
        if kind == "conversation.item.input_audio_transcription.completed":
            return self._caller_said(event.get("transcript", ""), event.get("item_id"))
        if kind == "response.output_audio_transcript.done":
            if text := (event.get("transcript") or "").strip():
                self._put_line("agent", text, event.get("item_id"))
            return []
        if kind == "response.done":
            return await self._response_done(event.get("response") or {})
        return []

    def _agent_audio(self, event: dict[str, Any]) -> list[Out]:
        if event.get("item_id") != self._item_id:
            self._item_id = event.get("item_id")
            self._item_started_ms = self._latest_media_ms
            self._item_audio_ms = 0
        payload = event.get("delta", "")
        self._item_audio_ms += len(payload) * 3 // 4 // 8  # base64 → bytes; 8 bytes = 1 ms
        return [
            (
                "twilio",
                {"event": "media", "streamSid": self.stream_sid, "media": {"payload": payload}},
            )
        ]

    def _barge_in(self) -> list[Out]:
        if self._item_id is None or self._item_started_ms is None:
            return []
        heard = max(0, min(self._latest_media_ms - self._item_started_ms, self._item_audio_ms))
        out: list[Out] = [
            ("twilio", {"event": "clear", "streamSid": self.stream_sid}),
            (
                "openai",
                {
                    "type": "conversation.item.truncate",
                    "item_id": self._item_id,
                    "content_index": 0,
                    "audio_end_ms": heard,
                },
            ),
        ]
        self._item_id = self._item_started_ms = None
        return out

    def _reserve_line(self, item: dict[str, Any]) -> None:
        """Keep a place for each spoken turn in the order it happened.

        The caller's words are transcribed a moment AFTER the agent has already
        started replying, so appending on arrival would put the reply first.
        """
        speaker = {"user": "caller", "assistant": "agent"}.get(item.get("role", ""))
        if item.get("type") == "message" and speaker and item.get("id"):
            self._slots[item["id"]] = len(self.transcript)
            self.transcript.append((speaker, ""))

    def _put_line(self, speaker: str, text: str, item_id: str | None) -> None:
        slot = self._slots.get(item_id or "")
        if slot is not None and not self.transcript[slot][1]:
            self.transcript[slot] = (speaker, text)
        else:
            self.transcript.append((speaker, text))

    def _caller_said(self, text: str, item_id: str | None = None) -> list[Out]:
        text = text.strip()
        if not text:
            return []
        self._put_line("caller", text, item_id)
        found = detect_escalation(text)
        if found is None or self.escalation_reason is not None:
            return []
        # Code overrides the model: stop whatever it's saying and hand off now.
        reason = {"human_request": "caller_request"}.get(found.reason, found.reason)
        self.escalation_reason = reason
        self.summary = self.summary or f"Escalated automatically ({reason}: {found.matched!r})."
        self.ending = "transfer"
        return [
            ("openai", {"type": "response.cancel"}),
            ("twilio", {"event": "clear", "streamSid": self.stream_sid}),
            (
                "openai",
                {
                    "type": "response.create",
                    "response": {"instructions": self._handoff_line(reason)},
                },
            ),
        ]

    def _handoff_line(self, reason: str) -> str:
        line = "In the caller's language, in one or two short sentences: "
        if reason in EMERGENCY_REASONS:
            # Danger while on the phone with us: 911 first, then we follow up.
            line += "if anyone needs urgent help or is in danger, please hang up and call 911. "
        elif reason == "injury":
            # People call 911 before their insurer; an injury claim needs a specialist.
            line += "say you're sorry they were hurt; injury claims are handled by a specialist. "
        line += (
            "Then say you are connecting them to a person now. "
            if self.tools.can_transfer
            else "Then say a claims representative will call them back very shortly. "
        )
        return line + "Do not ask any more questions and do not call any tool."

    async def _response_done(self, response: dict[str, Any]) -> list[Out]:
        self._count_usage(response.get("usage") or {})

        out: list[Out] = []
        calls = [i for i in response.get("output") or [] if i.get("type") == "function_call"]
        for item in calls:
            if item.get("name") == "end_call":
                # It said goodbye in this same turn: end once that audio has played.
                self.ending = self.ending or "goodbye"
                continue
            out += await self._tool(
                item["name"], item.get("call_id", ""), item.get("arguments") or "{}"
            )
        waiting_for_tool_reply = any(m[0] == "openai" for m in out)
        if self.ending and not waiting_for_tool_reply and response.get("status") == "completed":
            # The farewell / handoff line has been generated; end once Twilio has played it.
            out.append(("twilio", self._mark()))
        return out

    def _count_usage(self, usage: dict[str, Any]) -> None:
        tokens_in = int(usage.get("input_tokens") or 0)
        tokens_out = int(usage.get("output_tokens") or 0)
        self.tokens_in += tokens_in
        self.tokens_out += tokens_out
        details_in = usage.get("input_token_details")
        details_out = usage.get("output_token_details")
        if not details_in or not details_out:  # no breakdown: count it all as audio
            counts = {"audio_in": tokens_in, "audio_out": tokens_out}
        else:
            cached = details_in.get("cached_tokens_details") or {}
            cached_text = int(cached.get("text_tokens") or 0)
            cached_audio = int(cached.get("audio_tokens") or 0)
            counts = {
                "text_in": int(details_in.get("text_tokens") or 0) - cached_text,
                "audio_in": int(details_in.get("audio_tokens") or 0) - cached_audio,
                "cached_text_in": cached_text,
                "cached_audio_in": cached_audio,
                "text_out": int(details_out.get("text_tokens") or 0),
                "audio_out": int(details_out.get("audio_tokens") or 0),
            }
        for kind, n in counts.items():
            self.usage[kind] = self.usage.get(kind, 0) + max(0, n)

    def _mark(self) -> dict[str, Any]:
        return {"event": "mark", "streamSid": self.stream_sid, "mark": {"name": END_MARK}}

    async def _tool(self, name: str, call_id: str, arguments: str) -> list[Out]:
        try:
            args = json.loads(arguments)
        except json.JSONDecodeError:
            args = {}
        result: dict[str, Any]
        follow_up: dict[str, Any] = {}
        if name == "send_verification_code":
            if self.identity_verified:
                result = {"verified": True, "note": "Already verified. Ask how you can help."}
            elif self.code_sends >= MAX_CODE_SENDS:
                return self._identity_failed(call_id)
            else:
                self.code_sends += 1
                found = await self.tools.find_policy(
                    str(args.get("full_name", "")),
                    str(args.get("phone_number", "")),
                    str(args.get("province", "")),
                )
                if found is not None and await self.tools.send_code(found[1]):
                    self._pending = found
                result = {"status": "sent_if_matched", "note": CODE_SENT_REPLY}
        elif name == "check_verification_code":
            if self.identity_verified:
                result = {"verified": True, "note": "Already verified. Ask how you can help."}
            else:
                self.code_checks += 1
                ok = self._pending is not None and await self.tools.check_code(
                    self._pending[1], str(args.get("code", ""))
                )
                if ok and self._pending is not None:
                    self.identity_verified = True
                    self.insured_policy_id = self._pending[0]
                    vehicle = await self.tools.policy_vehicle(self.insured_policy_id)
                    result = {
                        "verified": True,
                        "vehicle_on_policy": vehicle,
                        "note": "Say the identity is verified (once), then ask how you can help. "
                        "Don't ask for the vehicle: when you need it, ask a yes/no question "
                        "('Was it your <vehicle_on_policy>?'). "
                        "Ask for details only if they say no.",
                    }
                elif self.code_checks >= MAX_CODE_CHECKS:
                    return self._identity_failed(call_id)
                else:
                    result = {
                        "verified": False,
                        "attempts_left": MAX_CODE_CHECKS - self.code_checks,
                        "note": "Ask them to read the code again, or re-check their name, "
                        "phone number and province and send a new code.",
                    }
        elif name == "submit_claim":
            if not self.identity_verified:
                # Enforced here, not just in the prompt: no claim from an unverified caller.
                result = {
                    "error": "Identity not verified. Do not take the claim; "
                    "finish the code check first."
                }
            else:
                self.summary = str(args.get("summary") or self.summary or "")
                if self.claim_number is None:
                    self.claim_number = await self.tools.register_claim(
                        self.transcript_text(), self.insured_policy_id
                    )
                result = {"claim_number": self.claim_number}
        elif name == "escalate_to_human":
            reason = (
                args.get("reason") if args.get("reason") in ESCALATION_REASONS else "caller_request"
            )
            self.escalation_reason = self.escalation_reason or reason
            self.summary = str(args.get("summary") or self.summary or "")
            self.ending = "transfer"
            result = {"status": "handing off"}
            follow_up = {"instructions": self._handoff_line(self.escalation_reason)}
        else:
            result = {"error": f"unknown tool {name}"}
        return self._tool_reply(call_id, result, follow_up)

    def _identity_failed(self, call_id: str) -> list[Out]:
        """Out of attempts: hand the call to a person (decided in code, not by the model)."""
        self.escalation_reason = self.escalation_reason or IDENTITY_FAILED
        self.summary = self.summary or "The caller could not be verified by text-message code."
        self.ending = "transfer"
        line = "First say you couldn't verify their identity. Then, " + self._handoff_line(
            IDENTITY_FAILED
        )
        return self._tool_reply(call_id, {"verified": False}, {"instructions": line})

    def _tool_reply(
        self, call_id: str, result: dict[str, Any], follow_up: dict[str, Any]
    ) -> list[Out]:
        response: dict[str, Any] = {"type": "response.create"}
        if follow_up:
            response["response"] = follow_up
        return [
            (
                "openai",
                {
                    "type": "conversation.item.create",
                    "item": {
                        "type": "function_call_output",
                        "call_id": call_id,
                        "output": json.dumps(result),
                    },
                },
            ),
            ("openai", response),
        ]

    # --- time limit and ending ----------------------------------------------------------------

    def check_time(self) -> list[Out]:
        """Called about once a second. Wrap up near the limit; force the end at it."""
        if not self.started_at or self.ended:
            return []
        elapsed = self.clock() - self.started_at
        if elapsed >= self.config.max_call_seconds:
            return self._finish()
        if not self._warned and elapsed >= self.config.max_call_seconds - WRAP_UP_SECONDS:
            self._warned = True
            return [
                (
                    "openai",
                    {
                        "type": "response.create",
                        "response": {"instructions": WRAP_UP_INSTRUCTIONS},
                    },
                )
            ]
        return []

    def _finish(self) -> list[Out]:
        if self.ended:
            return []
        self.ended = True
        return [("end", {"transfer": self.ending == "transfer"})]
