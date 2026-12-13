"""US trading-day counting from Alpaca's market calendar (G15, G17). Cached in the DB."""
from __future__ import annotations

from datetime import date, timedelta

from ..db import kv_get, kv_set


def load_calendar(broker, start: date, end: date) -> list[dict]:
    """Returns [{date, open, close}] and caches it. Falls back to cache if Alpaca errors."""
    key = "calendar"
    try:
        cal = broker.calendar(start, end)
        days = [{"date": d["date"], "open": d["open"], "close": d["close"]} for d in cal]
        kv_set(key, days)
        return days
    except Exception:
        return kv_get(key, []) or []


def trading_days(cal: list[dict]) -> list[date]:
    return sorted(date.fromisoformat(d["date"]) for d in cal)


def is_trading_day(cal: list[dict], d: date) -> bool:
    return d in set(trading_days(cal))


def session(cal: list[dict], d: date) -> dict | None:
    for x in cal:
        if x["date"] == d.isoformat():
            return x
    return None


def nth_trading_day(cal_days: list[date], start: date, n: int) -> date | None:
    """Day n counting `start` as day 1 (start must be a trading day)."""
    future = [d for d in cal_days if d >= start]
    return future[n - 1] if len(future) >= n else None


def trading_days_held(cal_days: list[date], entry: date, today: date) -> int:
    """Entry day counts as day 1."""
    return len([d for d in cal_days if entry <= d <= today])


def exit_deadline(cal_days: list[date], entry: date, max_hold: int, pilot_end: date) -> date:
    """Last trading day the position may be held: min(day `max_hold`, pilot end)."""
    d = nth_trading_day(cal_days, entry, max_hold) or pilot_end
    return min(d, pilot_end)


def weekday_fallback_days(start: date, end: date) -> list[date]:
    """Only for tests/offline: weekdays without holidays."""
    out, d = [], start
    while d <= end:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out
