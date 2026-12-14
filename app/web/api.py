"""Read-only dashboard API (docs/API.md). Never returns secrets, prompts or raw email bodies (G26)."""
from __future__ import annotations

import time
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, HTTPException

from ..clock import now_utc, today_et
from ..config import settings
from ..db import kv_get
from ..ledger import stats as S
from ..risk import rules as R
from ..trust import scores as T

router = APIRouter()
_cache: dict[str, tuple[float, object]] = {}


def cached(key: str, ttl: float, fn):
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < ttl:
        return hit[1]
    val = fn()
    _cache[key] = (time.time(), val)
    return val


def _broker_state() -> dict:
    from ..engine.scheduler import broker
    try:
        b = broker()
        acct = b.account()
        positions = b.positions()
        clk = b.clock()
        try:
            ph = b.portfolio_history("1M", "1H")
        except Exception:
            ph = {}
        return {"ok": True, "acct": acct, "positions": positions, "clock": clk, "ph": ph}
    except Exception as e:
        return {"ok": False, "error": type(e).__name__, "acct": None, "positions": [], "clock": {}, "ph": {}}


def meta() -> dict:
    s = settings()
    start, end = date.fromisoformat(s.pilot["start"]), date.fromisoformat(s.pilot["end"])
    d = today_et()
    idx = ((d - start).days + 1) if start <= d <= end else None
    return {"as_of": now_utc().isoformat(),
            "pilot": {"start": s.pilot["start"], "end": s.pilot["end"], "day_index": idx, "days_total": 5}}


def _equity_curve(st: dict) -> list[dict]:
    s = settings()
    ph = st.get("ph") or {}
    out = []
    start = datetime.fromisoformat(s.pilot["start"]).replace(tzinfo=timezone.utc) - timedelta(days=3)
    for t, e in zip(ph.get("timestamp") or [], ph.get("equity") or []):
        if e is None:
            continue
        ts = datetime.fromtimestamp(t, tz=timezone.utc)
        if ts >= start:
            out.append({"t": ts.isoformat(), "equity": round(float(e), 2)})
    if st["acct"]:
        out.append({"t": now_utc().isoformat(), "equity": round(float(st["acct"]["equity"]), 2)})
    return out


def _trade_json(t: dict, pos: dict | None, cal_today: date) -> dict:
    from ..broker.calendar import trading_days_held
    cal = [date.fromisoformat(x["date"]) for x in (kv_get("calendar", []) or [])]
    hold = trading_days_held(cal, date.fromisoformat(t["entry_date"]), date.fromisoformat(S.iso(t["exit_at"])[:10]) if t["exit_at"] else cal_today) if t["entry_date"] and cal else 0
    pnl, ret = t["pnl"], t["return_pct"]
    if t["status"] in ("open", "closing") and pos:
        pnl, ret = round(float(pos["unrealized_pl"]), 2), round(float(pos["unrealized_plpc"]) * 100, 3)
    return {
        "id": t["id"], "ticker": t["ticker"], "side": "long", "status": t["status"], "qty": t["qty"],
        "entry_price": t["entry_price"], "entry_at": S.iso(t["entry_at"]), "exit_price": t["exit_price"],
        "exit_at": S.iso(t["exit_at"]), "exit_reason": t["exit_reason"], "pnl": pnl, "return_pct": ret,
        "hold_days": hold, "deadline": t["deadline"], "event_type": t["event_type"], "source": t["source_key"],
        "source_label": S.source_label(t["source_key"]), "news_title": t["news_title"] or "", "news_url": t["news_url"],
        "news_published_at": S.iso(t["published_at"]), "reason": t["reason"], "llm_confidence": t["llm_confidence"],
        "trust_at_entry": t["trust_at_entry"], "combined_confidence": t["combined"],
        "position_pct_at_entry": t["position_pct"], "stop_price": t["stop_price"],
        "entry_order_id": t["entry_order_id"], "entry_client_order_id": t["entry_client_order_id"],
        "exit_order_id": t["exit_order_id"], "stop_order_id": t["stop_order_id"], "checks": t["checks"] or [],
    }


def _rule_json(r: dict) -> dict:
    return {"version": r["version"], "created_at": S.iso(r["created_at"]), "source": r["source"], "summary": r["summary"] or "",
            "params": r["params"], "email_subject": r.get("email_subject")}


def build_dashboard() -> dict:
    s = settings()
    st = _broker_state()
    acct = st["acct"]
    base = s.pilot["baseline"]
    eq = float(acct["equity"]) if acct else base
    last = float(acct["last_equity"]) if acct else base
    ts = S.all_trades()
    pos_by = {p["symbol"]: p for p in st["positions"]}
    today = today_et()
    trades_json = [_trade_json(t, pos_by.get(t["ticker"]), today) for t in ts]
    alerts = []
    if not st["ok"]:
        alerts.append({"id": "broker", "level": "warn", "title": "Broker not connected",
                       "detail": "Live account data is unavailable right now; showing the last known ledger.", "at": now_utc().isoformat()})
    from ..engine.trading import kill_switch, trading_allowed
    allowed, why = trading_allowed()
    ks = kill_switch()
    if ks.get("tripped"):
        alerts.append({"id": "kill", "level": "critical", "title": "Kill switch tripped", "detail": ks.get("reason") or "",
                       "at": ks.get("at") or now_utc().isoformat()})
    for e in S.recent_events(60):
        if e["level"] == "error" and e["at"] > now_utc() - timedelta(hours=12):
            alerts.append({"id": f"ev{e['id']}", "level": "warn", "title": e["kind"].replace("_", " ").title(),
                           "detail": e["message"][:240], "at": S.iso(e["at"])})
            if len(alerts) >= 4:
                break
    markers = []
    for t in trades_json:
        if t["entry_at"]:
            markers.append({"t": t["entry_at"], "trade_id": t["id"], "side": "buy", "ticker": t["ticker"], "price": t["entry_price"]})
        if t["exit_at"]:
            markers.append({"t": t["exit_at"], "trade_id": t["id"], "side": "sell", "ticker": t["ticker"], "price": t["exit_price"]})
    open_trades = {t["ticker"]: t for t in trades_json if t["status"] in ("open", "closing")}
    from ..broker.calendar import trading_days
    cal = [date.fromisoformat(x["date"]) for x in (kv_get("calendar", []) or [])]
    positions = []
    for p in st["positions"]:
        t = open_trades.get(p["symbol"])
        dl = t["deadline"] if t else today.isoformat()
        left = len([d for d in cal if today < d <= date.fromisoformat(dl)]) if dl else 0
        positions.append({"ticker": p["symbol"], "qty": int(float(p["qty"])), "market_value": round(float(p["market_value"]), 2),
                          "weight_pct": round(float(p["market_value"]) / eq * 100, 2), "unrealized_pl": round(float(p["unrealized_pl"]), 2),
                          "unrealized_plpc": round(float(p["unrealized_plpc"]) * 100, 3), "days_held": t["hold_days"] if t else 0,
                          "days_left": left, "deadline": dl, "trade_id": t["id"] if t else None})
    costs = S.costs_by_day()
    closed = S.closed(ts)
    cum = round(sum(c["total"] for c in costs), 2)
    hist = S.trust_history()
    trust = []
    for r in T.all_scores():
        h = hist.get(r["source_key"], [])
        trust.append({"key": r["source_key"], "label": r["label"], "tier": r["tier"], "score": round(r["score"], 3),
                      "prior": r["prior"], "samples": r["n"], "wins": r["wins"], "losses": r["losses"],
                      "history": [{"t": S.iso(r["updated_at"]), "score": r["prior"], "trade_id": None, "reason": "prior"}] +
                                 [{"t": S.iso(x["at"]), "score": round(x["new"], 3), "trade_id": x["trade_id"], "reason": x["reason"]} for x in h]})
    hist_rules = R.history()
    act = R.active()
    return {
        "meta": meta(),
        "market": {"is_open": bool(st["clock"].get("is_open")), "next_open": st["clock"].get("next_open"),
                   "next_close": st["clock"].get("next_close")},
        "alerts": alerts,
        "account": {"equity": round(eq, 2), "cash": round(float(acct["cash"]), 2) if acct else base,
                    "long_market_value": round(float(acct.get("long_market_value") or 0), 2) if acct else 0,
                    "last_equity": round(last, 2), "baseline": base},
        "hero": {"equity": round(eq, 2), "baseline": base, "pnl_total": round(eq - base, 2),
                 "pnl_total_pct": round((eq / base - 1) * 100, 3), "pnl_day": round(eq - last, 2),
                 "pnl_day_pct": round((eq / last - 1) * 100, 3) if last else 0, "win_rate_pct": S.win_rate(ts),
                 "completed_trades": len(closed), "target_trades": s.pilot["target_trades"],
                 "open_positions": len(st["positions"])},
        "equity_curve": _equity_curve(st),
        "markers": markers,
        "trades": trades_json,
        "guardrails": {"gauges": S.gauges(acct, st["positions"]), "positions": positions, "trading_enabled": allowed,
                       "kill_reason": None if allowed else why,
                       "entries_halted_today": kv_get("entries_halted") == today.isoformat()},
        "costs": {"days": costs, "cumulative": cum, "cost_per_trade": round(cum / len(closed), 2) if closed else None,
                  "daily_cap": s.llm_daily_cap},
        "trust": trust,
        "rules": {"active": _rule_json(next(r for r in hist_rules if r["version"] == act["version"])) if hist_rules else
                  {"version": 1, "created_at": now_utc().isoformat(), "source": "defaults", "summary": "", "params": R.params(), "email_subject": None},
                  "history": [_rule_json(r) for r in hist_rules]},
        "inbox": [{"id": m["id"], "received_at": S.iso(m["received_at"]), "from": m["from_addr"], "subject": m["subject"],
                   "verified": bool(m["verified"]), "classification": m["classification"], "action": m["action"],
                   "detail": m["detail"]} for m in S.inbox()],
        "activity": [{"id": e["id"], "at": S.iso(e["at"]), "level": e["level"], "kind": e["kind"], "message": e["message"]}
                     for e in S.recent_events(200)],
    }


def build_family(dash: dict) -> dict:
    s = settings()
    share = s.family["share_pct"] / 100
    eq = dash["account"]["equity"]
    base = dash["account"]["baseline"]
    contrib = []
    for t in dash["trades"]:
        if t["pnl"] is not None:
            contrib.append({"ticker": t["ticker"], "amount": round(t["pnl"] * share, 2),
                            "status": "closed" if t["status"] == "closed" else "open"})
    closed = [t for t in dash["trades"] if t["status"] == "closed"]
    wins = sum(1 for t in closed if (t["pnl"] or 0) > 0)
    gain = (eq - base) * share
    summary = (f"This week the pooled portfolio made {len(closed)} completed trades, each based on a specific, "
               f"published company announcement and each sold within three trading days. {wins} of them made money. "
               f"Your family's share is worth ${eq * share:,.2f}, {'up' if gain >= 0 else 'down'} ${abs(gain):,.2f} "
               f"from ${base * share:,.2f} at the start. The system always keeps part of the money in cash and limits how much "
               f"goes into any one company.") if closed else (
               f"No trades have completed yet. Your family's share of the pooled portfolio is ${eq * share:,.2f}. "
               "The system only buys when a specific, checkable piece of company news justifies it.")
    return {"meta": dash["meta"],
            "family": {"id": s.family["id"], "name": s.family["name"], "share_pct": s.family["share_pct"], "illustrative": True,
                       "note": "Illustrative: the brief does not define each family's share. We assume this family owns "
                               f"{s.family['share_pct']}% of the pooled portfolio."},
            "value": round(eq * share, 2), "invested": round(base * share, 2), "gain": round(gain, 2),
            "gain_pct": round((eq / base - 1) * 100, 3),
            "equity_curve": [{"t": p["t"], "equity": round(p["equity"] * share, 2)} for p in dash["equity_curve"]],
            "contributions": contrib, "week_summary": summary,
            "cash_share": round(dash["account"]["cash"] * share, 2)}


def build_summary(dash: dict) -> dict:
    closed = [t for t in dash["trades"] if t["status"] == "closed" and t["return_pct"] is not None]
    best = max(closed, key=lambda t: t["return_pct"], default=None)
    worst = min(closed, key=lambda t: t["return_pct"], default=None)
    levels = [g["level"] for g in dash["guardrails"]["gauges"]]
    if not dash["guardrails"]["trading_enabled"] or "breach" in levels:
        risk = {"level": "breach", "label": "Attention", "detail": dash["guardrails"]["kill_reason"] or "A limit is breached"}
    elif "warn" in levels:
        risk = {"level": "warn", "label": "Watch", "detail": "A limit is close to its threshold"}
    else:
        risk = {"level": "ok", "label": "Within limits", "detail": "All risk limits are comfortably met"}
    h = dash["hero"]
    facts = (f"Portfolio ${h['equity']:,.0f} vs $100,000 start ({h['pnl_total_pct']:+.2f}%). Completed trades {h['completed_trades']} "
             f"of 20. Win rate {h['win_rate_pct']}. Best {best['ticker'] if best else 'n/a'} {best['return_pct'] if best else ''}%. "
             f"Worst {worst['ticker'] if worst else 'n/a'} {worst['return_pct'] if worst else ''}%. Risk: {risk['label']}.")
    narrative = kv_get("narrative_cache", {}).get(facts) if isinstance(kv_get("narrative_cache"), dict) else None
    if narrative is None:
        from ..analysis.llm import write_narrative
        narrative = write_narrative(facts) if closed else ""
        from ..db import kv_set
        if narrative:
            kv_set("narrative_cache", {facts: narrative})
    if not narrative:
        narrative = (f"The portfolio stands at ${h['equity']:,.0f}, {h['pnl_total_pct']:+.2f}% since the start. "
                     f"{h['completed_trades']} trades have completed against a target of 20. Risk status: {risk['label'].lower()}.")
    tj = lambda t: {"ticker": t["ticker"], "return_pct": t["return_pct"], "trade_id": t["id"]} if t else None  # noqa: E731
    return {"meta": dash["meta"], "value": h["equity"], "return_pct": h["pnl_total_pct"], "pnl": h["pnl_total"],
            "completed_trades": h["completed_trades"], "target_trades": h["target_trades"], "best_trade": tj(best),
            "worst_trade": tj(worst), "risk": risk, "narrative": narrative, "equity_curve": dash["equity_curve"]}


def _dash() -> dict:
    return cached("dash", 20, build_dashboard)


@router.get("/api/dashboard")
def dashboard():
    return _dash()


@router.get("/api/family/{family_id}")
def family(family_id: str):
    if family_id != settings().family["id"]:
        raise HTTPException(404, "Unknown family")
    return build_family(_dash())


@router.get("/api/summary")
def summary():
    d = _dash()
    return cached("summary", 60, lambda: build_summary(d))


@router.get("/api/explain/{day}")
def explain(day: str):
    try:
        date.fromisoformat(day)
    except ValueError:
        raise HTTPException(400, "date must be YYYY-MM-DD")
    items = S.recent_events(date_et=day)
    props = S.proposals_on(day)
    return {"date": day,
            "items": [{"id": e["id"], "at": S.iso(e["at"]), "level": e["level"], "kind": e["kind"], "message": e["message"]} for e in items],
            "proposals": [{"ticker": p["ticker"], "status": p["status"], "combined_confidence": p["combined"] or 0,
                           "reason": p["reason"] or "", "reject_reasons": p["reject_reasons"] or [], "news_url": p["news_url"]} for p in props]}


# ---------------- Settings (email) ----------------
# The dashboard has no login, so changes need the ADMIN_KEY (env only). Reads are public but masked.
from fastapi import Header  # noqa: E402
from pydantic import BaseModel  # noqa: E402

from ..mail import prefs as MP  # noqa: E402

_MAX_FAILS_PER_HOUR = 10


def _key_ok(key: str | None) -> bool:
    import hmac
    from ..db import kv_set, utcnow
    real = settings().admin_key
    if not real:
        raise HTTPException(503, "Settings are read-only: ADMIN_KEY is not configured on the server")
    hour = utcnow().strftime("%Y%m%d%H")
    fails = kv_get(f"admin_fails:{hour}") or 0
    if fails >= _MAX_FAILS_PER_HOUR:
        raise HTTPException(429, "Too many wrong keys. Try again in an hour.")
    if key and hmac.compare_digest(key, real):
        return True
    kv_set(f"admin_fails:{hour}", fails + 1)
    return False


def _settings_view(unlocked: bool) -> dict:
    from ..engine.trading import get_test_cap
    s, p = settings(), MP.get()
    show = (lambda a: a) if unlocked else MP.mask
    return {"mail": {"mailbox": MP.mask(s.mail_user), "mailbox_connected": bool(s.mail_user and s.mail_password),
                     "sending_enabled": p["sending_enabled"],
                     "recipients": [show(r) for r in p["recipients"]],
                     "paused": [show(r) for r in p["paused"]],
                     "recipients_masked": not unlocked, "assessor": s.assessor_email,
                     "instruction_senders": [show(r) for r in p["instruction_senders"]]},
            "trading": {"order_cap": get_test_cap(), "today_et": today_et().isoformat()},
            "unlocked": unlocked, "updated_at": p["updated_at"]}


@router.get("/api/settings")
def get_settings(x_admin_key: str | None = Header(None)):
    unlocked = bool(x_admin_key) and settings().admin_key is not None and _key_ok(x_admin_key)
    return _settings_view(unlocked)


class UnlockBody(BaseModel):
    key: str


@router.post("/api/settings/unlock")
def unlock(body: UnlockBody):
    if not _key_ok(body.key):
        raise HTTPException(401, "That key is not correct")
    return {"ok": True}


class MailBody(BaseModel):
    sending_enabled: bool | None = None
    recipients: list[str] | None = None
    paused: list[str] | None = None
    instruction_senders: list[str] | None = None


@router.put("/api/settings/mail")
def put_mail(body: MailBody, x_admin_key: str | None = Header(None)):
    if not _key_ok(x_admin_key):
        raise HTTPException(401, "That key is not correct")
    try:
        MP.update(sending_enabled=body.sending_enabled, recipients=body.recipients, paused=body.paused,
                  instruction_senders=body.instruction_senders)
    except ValueError as e:
        raise HTTPException(400, str(e))
    _cache.clear()
    return _settings_view(True)


class TradingBody(BaseModel):
    order_cap_usd: float | None = None      # None or 0 removes the cap
    scope: str = "today"                    # "today" = this US trading day only, "always" = until removed


@router.put("/api/settings/trading")
def put_trading(body: TradingBody, x_admin_key: str | None = Header(None)):
    from ..engine.trading import set_test_cap
    if not _key_ok(x_admin_key):
        raise HTTPException(401, "That key is not correct")
    usd = body.order_cap_usd or 0
    if usd and not (10 <= usd <= 100_000):
        raise HTTPException(400, "The budget must be between $10 and $100,000")
    if body.scope not in ("today", "always"):
        raise HTTPException(400, "scope must be 'today' or 'always'")
    set_test_cap(usd or None, today_et().isoformat() if body.scope == "today" else None)
    _cache.clear()
    return _settings_view(True)
