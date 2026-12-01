"""Dates in the business's timezone, not the server's.

The server runs in UTC (Render). At 9 p.m. in Toronto it's already tomorrow in
UTC, so a caller's "today" would resolve to the wrong date. The day a claim was
reported is its creation time converted to APP_TIMEZONE (default Toronto).
"""

from datetime import date, datetime
from zoneinfo import ZoneInfo

DEFAULT_TIMEZONE = "America/Toronto"


def local_date(moment: datetime, tz: str = DEFAULT_TIMEZONE) -> date:
    """The calendar date of `moment` (timezone-aware) in `tz`."""
    return moment.astimezone(ZoneInfo(tz)).date()


def local_today(tz: str = DEFAULT_TIMEZONE) -> date:
    return datetime.now(ZoneInfo(tz)).date()
