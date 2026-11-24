"""Shared pytest fixtures."""

import uuid

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api import current_user
from app.auth import CurrentUser
from app.config import Settings
from app.main import create_app

TEST_ADJUSTER = CurrentUser(id=uuid.UUID(int=1), role="adjuster", email="adj@example.com")


def logged_in(app: FastAPI, user: CurrentUser = TEST_ADJUSTER) -> FastAPI:
    """Skip token verification + DB lookup: endpoints see `user` as the caller.

    Real token checks are tested in test_auth.py and tests/db/test_api.py.
    """
    app.dependency_overrides[current_user] = lambda: user
    return app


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
    return TestClient(logged_in(create_app(settings)))
