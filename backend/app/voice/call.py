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
    model calls a tool   verify_identity / submit_claim / escalate_to_human / end_call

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
MAX_IDENTITY_ATTEMPTS = 2
WRAP_UP_SECONDS = 45  # warn the model this long before the hard limit
WRAP_UP_INSTRUCTIONS = (
    "The call time limit is almost reached. In the caller's chosen language, briefly tell the "
    "caller an adjuster will call "
    "them back to finish, give the claim number if you have one, say goodbye and call end_call."
)

ESCALATION_REASONS = [
    "caller_request",
    "injury",
    "at_scene",
    "distress",
    "misunderstanding",
    "out_of_scope",
]

TOOLS: list[dict[str, Any]] = [
    {
        "type": "function",
        "name": "verify_identity",
        "description": "Check the caller's policy number and postal code against our records.",
        "parameters": {
            "type": "object",
            "properties": {
                "policy_number": {"type": "string", "description": "e.g. AUT-4821-0093"},
                "postal_code": {"type": "string", "description": "e.g. M5V 2T6"},
            },
            "required": ["policy_number", "postal_code"],
        },
    },
    {
        "type": "function",
        "name": "submit_claim",
        "description": "Register the claim AFTER the caller confirmed your read-back summary. "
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
        "description": "Hand the call to a person. Use for injuries, a caller at the scene, "
        "requests for a human, distress, repeated misunderstanding or out-of-scope requests.",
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

    async def verify_identity(self, policy_number: str, postal_code: str) -> bool: ...

    async def register_claim(self, transcript: str) -> str: ...  # returns the claim number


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
    identity_attempts: int = 0
    claim_number: str | None = None
    summary: str | None = None
    escalation_reason: str | None = None
    ending: Literal[None, "goodbye", "transfer"] = None
    ended: bool = False
    tokens_in: int = 0
    tokens_out: int = 0
    started_at: float = 0.0
    _warned: bool = False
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
                        "turn_detection": {"type": "server_vad"},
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
        return "\n".join(f"{names[who]}: {text}" for who, text in self.transcript)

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
        if kind == "conversation.item.input_audio_transcription.completed":
            return self._caller_said(event.get("transcript", ""))
        if kind == "response.output_audio_transcript.done":
            if text := (event.get("transcript") or "").strip():
                self.transcript.append(("agent", text))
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

    def _caller_said(self, text: str) -> list[Out]:
        text = text.strip()
        if not text:
            return []
        self.transcript.append(("caller", text))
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
        line = "In the caller's language, in one or two short sentences: " + (
            "you are connecting them to a person now. "
            if self.tools.can_transfer
            else "a claims representative will call them back very shortly. "
        )
        if reason in ("injury", "at_scene"):
            line += (
                "If anyone needs urgent medical help or is in danger, they should call 911 now. "
            )
        return line + "Do not ask any more questions and do not call any tool."

    async def _response_done(self, response: dict[str, Any]) -> list[Out]:
        usage = response.get("usage") or {}
        self.tokens_in += int(usage.get("input_tokens") or 0)
        self.tokens_out += int(usage.get("output_tokens") or 0)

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

    def _mark(self) -> dict[str, Any]:
        return {"event": "mark", "streamSid": self.stream_sid, "mark": {"name": END_MARK}}

    async def _tool(self, name: str, call_id: str, arguments: str) -> list[Out]:
        try:
            args = json.loads(arguments)
        except json.JSONDecodeError:
            args = {}
        result: dict[str, Any]
        follow_up: dict[str, Any] = {}
        if name == "verify_identity":
            self.identity_attempts += 1
            ok = await self.tools.verify_identity(
                str(args.get("policy_number", "")), str(args.get("postal_code", ""))
            )
            self.identity_verified = self.identity_verified or ok
            result = {"verified": ok}
            if not ok and self.identity_attempts >= MAX_IDENTITY_ATTEMPTS:
                result["note"] = "Stop asking; an adjuster will verify identity later. Continue."
        elif name == "submit_claim":
            self.summary = str(args.get("summary") or self.summary or "")
            if self.claim_number is None:
                self.claim_number = await self.tools.register_claim(self.transcript_text())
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
