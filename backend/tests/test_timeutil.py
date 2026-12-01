"""Report dates use the business timezone, not the server's UTC clock."""

from datetime import UTC, datetime

from app.llm import FakeEmbedder, FakeProvider
from app.pipeline import AnalysisServices
from app.timeutil import local_date


def test_evening_in_toronto_is_still_today_there() -> None:
    # 9:18 p.m. on Nov 30 in Toronto = 02:18 on Dec 1 in UTC (the server's clock)
    created = datetime(2026, 12, 1, 2, 18, tzinfo=UTC)
    assert local_date(created).isoformat() == "2026-11-30"
    assert local_date(created, "UTC").isoformat() == "2026-12-01"


def test_a_claim_is_dated_by_when_it_was_reported() -> None:
    services = AnalysisServices(provider=FakeProvider([]), embedder=FakeEmbedder())
    created = datetime(2026, 12, 1, 2, 18, tzinfo=UTC)
    assert services.reported_on(created).isoformat() == "2026-11-30"
    vancouver = AnalysisServices(
        provider=FakeProvider([]), embedder=FakeEmbedder(), timezone="America/Vancouver"
    )
    assert vancouver.reported_on(created).isoformat() == "2026-11-30"
