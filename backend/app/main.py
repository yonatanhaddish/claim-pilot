"""FastAPI entry point.

Run locally (from backend/):  uvicorn app.main:app --reload
Interactive API docs:         http://127.0.0.1:8000/docs
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import Settings, get_settings


def create_app(settings: Settings | None = None) -> FastAPI:
    """App factory: lets tests build an app with custom settings."""
    settings = settings or get_settings()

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

    return app


app = create_app()
