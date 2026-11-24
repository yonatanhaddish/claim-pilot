"""Shared pytest fixtures."""

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


@pytest.fixture
def settings() -> Settings:
    # _env_file=None: ignore any local backend/.env so tests are reproducible
    # and never pick up a real API key.
    return Settings(
        _env_file=None,
        llm_provider="fake",
        frontend_origin="http://localhost:3000",
    )


@pytest.fixture
def client(settings: Settings) -> TestClient:
    return TestClient(create_app(settings))
