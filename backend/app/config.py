"""Application settings, loaded from environment variables.

Why pydantic-settings: it reads env vars (and an optional `.env` file), converts
them to the right Python types, and fails fast at startup if a value is invalid
(e.g. LLM_PROVIDER=gpt instead of openai|fake). One typed object replaces
scattered `os.getenv` calls.

Model names are deliberately *not* hardcoded anywhere in the code: they come
from OPENAI_MODEL / OPENAI_EMBEDDING_MODEL / OPENAI_REALTIME_MODEL.
"""

from functools import lru_cache
from typing import Any, Literal

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",  # backend/.env when running from backend/
        env_file_encoding="utf-8",
        extra="ignore",  # unknown env vars are not an error
    )

    @field_validator("*", mode="before")
    @classmethod
    def _strip_whitespace(cls, value: Any) -> Any:
        """Ignore spaces/line breaks around every value.

        Values pasted into a hosting dashboard often carry an invisible trailing
        space or newline. "https://x.supabase.co " then looks right but can't be
        resolved, and "10.00 " isn't a number. Stripping here fixes all of them.
        """
        if not isinstance(value, str):
            return value
        # str.strip() misses zero-width characters (U+200B-U+200D, U+FEFF) that
        # sneak in when copying from a web page; remove those too.
        return value.strip().strip("\u200b\u200c\u200d\ufeff").strip()

    # --- LLM ---
    # "fake" = canned responses, no network, no cost. Default so tests and
    # fresh clones work without an API key.
    llm_provider: Literal["openai", "fake"] = "fake"
    # SecretStr hides the value in logs/reprs: str(settings) shows '**********'.
    openai_api_key: SecretStr | None = None
    openai_model: str | None = None
    openai_embedding_model: str | None = None
    openai_realtime_model: str | None = None
    # For reasoning models: none | low | medium | high ... Empty = don't send it.
    # Extraction is a "read and copy" task, so low effort is usually enough.
    openai_reasoning_effort: str | None = "low"
    llm_timeout_seconds: float = 60

    # --- Database / Supabase ---
    # Postgres connection string (Supabase "Connect" > session pooler, port 5432).
    database_url: SecretStr | None = None
    supabase_url: str | None = None
    # New-style secret key (sb_secret_...). Replaces the legacy service_role JWT,
    # which Supabase is deprecating by the end of 2026. Server-side only: it
    # bypasses RLS.
    supabase_secret_key: SecretStr | None = None

    # --- Rules ---
    # Repair estimates above this (CAD) are flagged for senior review.
    senior_review_threshold_cad: float = 10_000
    # Business timezone: "today" in a claim means the day it was reported HERE,
    # not on the server's UTC clock.
    app_timezone: str = "America/Toronto"

    # --- Policy search (RAG) ---
    # How many policy sections to retrieve per claim, and the minimum cosine
    # similarity (0..1) for a section to count as relevant at all.
    rag_top_k: int = 5
    rag_match_threshold: float = 0.3

    # --- Cost estimates (USD per 1M tokens) ---
    # Prices change, so they're config, not code. 0 = unknown (cost shows as 0).
    openai_price_input_per_1m: float = 0
    openai_price_output_per_1m: float = 0
    openai_embedding_price_per_1m: float = 0

    # --- Voice intake (Phase 10: Twilio phone number ↔ OpenAI Realtime) ---
    # The realtime model is OPENAI_REALTIME_MODEL above (default to the mini one:
    # it costs about a third). The caller's words are transcribed by this model:
    openai_transcribe_model: str | None = None
    openai_realtime_voice: str = "marin"
    # Realtime prices per 1M tokens (0 = not counted). The first two are AUDIO.
    openai_realtime_price_input_per_1m: float = 0
    openai_realtime_price_output_per_1m: float = 0
    openai_realtime_price_cached_audio_input_per_1m: float = 0
    openai_realtime_price_text_input_per_1m: float = 0
    openai_realtime_price_cached_text_input_per_1m: float = 0
    openai_realtime_price_text_output_per_1m: float = 0
    openai_transcribe_price_per_minute: float = 0
    twilio_account_sid: str | None = None
    # Verifies that webhooks come from Twilio and signs the stream token. Secret.
    twilio_auth_token: SecretStr | None = None
    # The public https base URL of this API (e.g. https://x.onrender.com). Twilio
    # signs the exact URL it called, and the stream URL is built from it.
    public_base_url: str | None = None
    # E.164 number to transfer escalated calls to (e.g. +14165550100). Empty =
    # simulated transfer: the agent says a person will call back, the call ends.
    voice_transfer_number: str | None = None
    voice_max_call_seconds: int = 300  # Twilio trial calls are cut at 10 minutes
    # Phone claims are assigned to this staff member (email); empty = unassigned
    # (then only supervisors see them).
    voice_assignee_email: str | None = None
    # Identity check by text-message code: a Twilio Verify Service (VA...).
    twilio_verify_service_sid: str | None = None
    # DEMO ONLY: the synthetic policies have 555 numbers that can't receive texts,
    # so codes go to this E.164 number instead (your own, verified, mobile).
    # Leave empty in a real deployment: codes then go to the phone on the policy.
    voice_demo_phone: str | None = None

    # --- Demo data (seed script) ---
    demo_user_password: SecretStr | None = None
    demo_email_domain: str = "example.com"

    # --- Web ---
    # Comma-separated list allowed, e.g. "http://localhost:3000,https://x.vercel.app"
    frontend_origin: str = "http://localhost:3000"

    @property
    def cors_origins(self) -> list[str]:
        return [o.strip() for o in self.frontend_origin.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    """Cached singleton. Use as a FastAPI dependency so tests can override it."""
    return Settings()
