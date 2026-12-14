"""Read-side helpers shared by the dashboard API and the daily report."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from sqlalchemy import func, select

from ..clock import today_et
from ..config import settings
from ..db import emails, engine, events, llm_calls, proposals, trades, trust_log
from ..risk import rules as R
from ..trust.scores import SOURCES

ACTIVE = ("pending", "open", "closing")


def all_trades() -> list[dict]:
    with engine().begin() as c:
        return [dict(r) for r in c.execute(select(trades).where(trades.c.status != "cancelled")
                                           .order_by(trades.c.id.desc())).mappings()]


def closed(ts: list[dict]) -> list[dict]:
    return [t for t in ts if t["status"] == "closed"]


def win_rate(ts: list[dict]) -> float | None:
    c = closed(ts)
    return round(sum(1 for t in c if (t["pnl"] or 0) > 0) / len(c) * 100, 1) if c else None


def costs_by_day() -> list[dict]:
    s = settings()
    with engine().begin() as c:
        rows = c.execute(select(llm_calls.c.date_et, func.sum(llm_calls.c.cost), func.count())
                         .group_by(llm_calls.c.date_et).order_by(llm_calls.c.date_et)).all()
    by = {d: (float(cost or 0), n) for d, cost, n in rows}
    start = date.fromisoformat(s.pilot["start"]) - timedelta(days=3)
    end = max(today_et(), start)
    out, d = [], start
    while d <= end:
        llm, n = by.get(d.isoformat(), (0.0, 0))
        if d >= start:
            h, data = s.costs["hosting_usd_per_day"], s.costs["data_usd_per_day"]
            out.append({"date": d.isoformat(), "llm": round(llm, 4), "data": data, "hosting": h,
                        "total": round(llm + data + h, 4), "llm_calls": n})
        d += timedelta(days=1)
    # drop leading empty days before anything happened
    while len(out) > 1 and out[0]["llm_calls"] == 0 and out[0]["date"] < s.pilot["start"]:
        out.pop(0)
    return out


def _private_email_event(e) -> bool:
    """Email events about anyone other than the assessor are never shown (the mailbox may be personal)."""
    msg = (e["message"] or "").lower()
    about_mail = e["kind"] == "email" or msg.startswith("reply to ")
    from ..mail.prefs import instruction_senders
    return about_mail and not any(a in msg for a in instruction_senders())


def recent_events(limit: int = 200, date_et: str | None = None) -> list[dict]:
    q = select(events).order_by(events.c.id.desc()).limit(limit + 100)
    if date_et:
        q = select(events).where(events.c.date_et == date_et).order_by(events.c.id)
    with engine().begin() as c:
        rows = [dict(r) for r in c.execute(q).mappings() if not _private_email_event(r)]
    return rows if date_et else rows[:limit]


def _senders() -> list[str]:
    from ..mail.prefs import instruction_senders
    return instruction_senders()


def inbox(limit: int = 100) -> list[dict]:
    with engine().begin() as c:
        return [dict(r) for r in c.execute(select(emails).where(func.lower(emails.c.from_addr).in_(_senders()))
                                           .order_by(emails.c.id.desc()).limit(limit)).mappings()]


def trust_history() -> dict[str, list[dict]]:
    with engine().begin() as c:
        rows = [dict(r) for r in c.execute(select(trust_log).order_by(trust_log.c.id)).mappings()]
    out: dict[str, list[dict]] = {}
    for r in rows:
        out.setdefault(r["source_key"], []).append(r)
    return out


def proposals_on(date_et: str) -> list[dict]:
    with engine().begin() as c:
        rows = [dict(r) for r in c.execute(select(proposals).order_by(proposals.c.id)).mappings()]
    from zoneinfo import ZoneInfo
    et = ZoneInfo("America/New_York")
    return [r for r in rows if r["created_at"] and r["created_at"].astimezone(et).date().isoformat() == date_et]


def source_label(k: str) -> str:
    return SOURCES.get(k, (k,))[0]


def gauges(acct: dict | None, positions: list[dict]) -> list[dict]:
    p = R.params()
    if not acct:
        return []
    eq = float(acct["equity"]) or 1
    cash_pct = float(acct["cash"]) / eq * 100
    expo = sum(float(x["market_value"]) for x in positions) / eq * 100
    largest = max([float(x["market_value"]) / eq * 100 for x in positions] or [0])
    dd = (eq - float(acct["last_equity"])) / float(acct["last_equity"]) * 100 if float(acct["last_equity"]) else 0

    def lvl_max(v, lim):
        return "breach" if v > lim else ("warn" if v > 0.8 * lim else "ok")

    def lvl_min(v, lim):
        return "breach" if v < lim else ("warn" if v < lim * 1.5 else "ok")

    return [
        {"key": "cash", "label": "Cash vs floor", "value": round(cash_pct, 2), "limit": p["cash_floor_pct"], "unit": "%",
         "level": lvl_min(cash_pct, p["cash_floor_pct"]), "direction": "min", "help": "Cash must stay above the floor"},
        {"key": "exposure", "label": "Invested vs cap", "value": round(expo, 2), "limit": p["max_gross_exposure_pct"], "unit": "%",
         "level": lvl_max(expo, p["max_gross_exposure_pct"]), "direction": "max", "help": "Share of the portfolio in stocks"},
        {"key": "largest", "label": "Largest position", "value": round(largest, 2), "limit": p["max_position_pct"], "unit": "%",
         "level": lvl_max(largest, p["max_position_pct"]), "direction": "max", "help": "No single stock above the cap"},
        {"key": "drawdown", "label": "Today's drawdown", "value": round(min(dd, 0) * -1, 2), "limit": p["daily_drawdown_halt_pct"],
         "unit": "%", "level": lvl_max(-min(dd, 0), p["daily_drawdown_halt_pct"]), "direction": "max",
         "help": "New entries halt for the day at the limit"},
        {"key": "positions", "label": "Open positions", "value": len(positions), "limit": p["max_open_positions"], "unit": "count",
         "level": lvl_max(len(positions), p["max_open_positions"]), "direction": "max", "help": "Maximum simultaneous positions"},
    ]


def iso(d) -> str | None:
    if d is None:
        return None
    if isinstance(d, datetime):
        return (d if d.tzinfo else d.replace(tzinfo=timezone.utc)).astimezone(timezone.utc).isoformat()
    return str(d)
