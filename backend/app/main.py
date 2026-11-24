"""FastAPI entry point.

Run locally (from backend/):  uvicorn app.main:app --reload
Interactive API docs:         http://127.0.0.1:8000/docs
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import Settings, get_settings
from app.extraction import empty_extraction_payload, extract_claim
from app.llm import LLMProvider, build_provider
from app.schemas import ExtractRequest, ExtractResponse


def create_app(settings: Settings | None = None, provider: LLMProvider | None = None) -> FastAPI:
    """App factory: lets tests build an app with custom settings and a fake LLM."""
    settings = settings or get_settings()
    # Built once at startup; fails fast if LLM_PROVIDER=openai but the key/model is missing.
    llm = provider or build_provider(settings, fake_default=empty_extraction_payload())

    app = FastAPI(
        title="ClaimPilot AI",
        description="Human-in-the-loop auto claims assistant. AI drafts; a human decides.",
        version="0.1.0",
    )

    # CORS: browsers only let the frontend call this API if its origin is listed.
    # We allow only FRONTEND_ORIGIN, never "*".
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )

    @app.get("/health", tags=["meta"])
    def health() -> dict[str, str]:
        """Liveness check used by Render and uptime pings. No DB/LLM calls."""
        return {"status": "ok", "llm_provider": settings.llm_provider}

    @app.post("/claims/extract", response_model=ExtractResponse, tags=["claims"])
    def extract(request: ExtractRequest) -> ExtractResponse:
        """Mask PII, then extract structured fields with evidence and confidence.

        Always returns 200: "needs_manual_review" is a normal outcome, not an error.
        Nothing is saved yet (that's Phase 6).
        """
        result = extract_claim(request.text, llm, reported_on=request.reported_on)
        return ExtractResponse(
            status=result.status,
            reason=result.reason,
            extraction=result.restored_extraction(),
            masked_text=result.masked.masked_text,
            pii_found=result.masked.counts(),
            prompt_version=result.prompt_version,
            model=result.model,
            attempts=result.attempts,
            tokens_in=sum(u.tokens_in for u in result.usages),
            tokens_out=sum(u.tokens_out for u in result.usages),
            latency_ms=sum(u.latency_ms for u in result.usages),
        )

    return app


app = create_app()
