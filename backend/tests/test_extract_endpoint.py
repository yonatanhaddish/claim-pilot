from fastapi.testclient import TestClient

from app.config import Settings
from app.llm import FakeProvider
from app.main import create_app
from tests.conftest import logged_in
from tests.fixtures import CLAIM_TEXT, valid_extraction


def client_with(fake: FakeProvider, settings: Settings) -> TestClient:
    return TestClient(logged_in(create_app(settings, provider=fake)))


def test_extract_returns_restored_extraction(settings: Settings) -> None:
    client = client_with(FakeProvider([valid_extraction()]), settings)
    response = client.post(
        "/claims/extract", json={"text": CLAIM_TEXT, "reported_on": "2026-11-24"}
    )
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["prompt_version"] == "extraction_v1"
    assert body["extraction"]["incident_type"]["value"] == "rear_end"
    assert "416-555-0142" not in body["masked_text"]
    assert body["pii_found"] == {"POLICY": 1, "PHONE": 1, "PLATE": 1, "NAME": 1}
    # every evidence quote can be highlighted in the ORIGINAL text
    for name, field in body["extraction"].items():
        if name != "missing_information" and field["evidence"]:
            assert field["evidence"].casefold() in CLAIM_TEXT.casefold()


def test_extract_manual_review_is_still_200(settings: Settings) -> None:
    client = client_with(FakeProvider(["bad", "bad"]), settings)
    response = client.post("/claims/extract", json={"text": CLAIM_TEXT})
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "needs_manual_review"
    assert body["extraction"] is None
    assert body["attempts"] == 2


def test_extract_rejects_empty_text(settings: Settings) -> None:
    client = client_with(FakeProvider(), settings)
    assert client.post("/claims/extract", json={"text": ""}).status_code == 422


def test_default_fake_mode_returns_all_missing(client: TestClient) -> None:
    body = client.post("/claims/extract", json={"text": "my car was hit"}).json()
    assert body["status"] == "ok"
    assert body["model"] == "fake-model"
    assert len(body["extraction"]["missing_information"]) == 10


def test_extract_requires_login_infrastructure(settings: Settings) -> None:
    # No override: without a DB / auth configured, protected endpoints refuse (503),
    # rather than running unauthenticated.
    client = TestClient(create_app(settings, provider=FakeProvider()))
    assert client.post("/claims/extract", json={"text": "x"}).status_code == 503
    assert client.get("/claims").status_code == 503
    assert client.get("/health").status_code == 200  # public
