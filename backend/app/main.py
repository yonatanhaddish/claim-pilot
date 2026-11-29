"""FastAPI entry point.

Run locally (from backend/):  uvicorn app.main:app --reload
Interactive API docs:         http://127.0.0.1:8000/docs
"""

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import User, router
from app.auth import TokenVerifier, build_verifier
from app.claims import ClaimError
from app.config import Settings, get_settings
from app.extraction import empty_extraction_payload, extract_claim
from app.llm import Embedder, LLMProvider, build_embedder, build_provider
from app.pipeline import AnalysisServices
from app.schemas import ExtractRequest, ExtractResponse
from app.voice.routes import Connector, VoiceRuntime
from app.voice.routes import router as voice_router


def create_app(
    settings: Settings | None = None,
    provider: LLMProvider | None = None,
    embedder: Embedder | None = None,
    verifier: TokenVerifier | None = None,
    voice_connector: Connector | None = None,
) -> FastAPI:
    """App factory: lets tests build an app with custom settings, fake AI and test keys."""
    settings = settings or get_settings()
    # Built once at startup; fails fast if LLM_PROVIDER=openai but the key/model is missing.
    llm = provider or build_provider(settings, fake_default=empty_extraction_payload())
    embeddings = embedder or build_embedder(settings)

    app = FastAPI(
        title="ClaimPilot AI",
        description="Human-in-the-loop auto claims assistant. AI drafts; a human decides.",
        version="0.1.0",
    )
    # Shared objects the request handlers read (see app/api.py and app/db.py).
    app.state.settings = settings
    app.state.services = AnalysisServices.from_settings(settings, llm, embeddings)
    app.state.verifier = verifier or build_verifier(settings)
    # Phone intake (Phase 10). Inactive (polite "not available") until configured.
    app.state.voice = VoiceRuntime(settings, app.state.services, connector=voice_connector)

    @app.exception_handler(ClaimError)
    def claim_error(_: Request, exc: ClaimError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content={"detail": str(exc)})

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
    def extract(request: ExtractRequest, user: User) -> ExtractResponse:
        """Preview only: mask PII and extract fields, without saving anything.

        Login required (it spends API credit). Always returns 200:
        "needs_manual_review" is a normal outcome, not an error.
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

    app.include_router(router)
    app.include_router(voice_router)
    return app


app = create_app()
