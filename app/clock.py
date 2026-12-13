"""Time helpers. All market logic runs in US/Eastern via zoneinfo, so DST is handled."""
from __future__ import annotations

from datetime import date, datetime, time, timezone
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")
IST = ZoneInfo("Asia/Kolkata")

_now_override: datetime | None = None


def now_utc() -> datetime:
    return _now_override or datetime.now(timezone.utc)


def set_now(dt: datetime | None) -> None:
    """Tests and dry runs can freeze time."""
    global _now_override
    _now_override = dt


def now_et() -> datetime:
    return now_utc().astimezone(ET)


def today_et() -> date:
    return now_et().date()


def parse_hhmm(s: str) -> time:
    h, m = s.split(":")
    return time(int(h), int(m))


def et_at(d: date, hhmm: str) -> datetime:
    return datetime.combine(d, parse_hhmm(hhmm), tzinfo=ET)
