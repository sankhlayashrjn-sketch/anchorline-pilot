"""Order placement, stops, exits and reconciliation (G4-G8, G13-G20)."""
from __future__ import annotations

import time as _time
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import func, insert, select, update

from ..broker.alpaca import BrokerError
from ..broker.calendar import exit_deadline, trading_days, trading_days_held
from ..clock import now_et, now_utc, today_et
from ..config import settings
from ..db import engine, kv_get, kv_set, log_event, proposals, trades, utcnow
from ..risk import guards as G
from ..risk import rules as R
from ..trust import scores as T


# --- state helpers -----------------------------------------------------------------------


def test_cap() -> float:
    """Owner's trading budget: max total $ invested (positions + open buys). date_et = that US day only; None = until removed."""
    c = kv_get("test_cap") or {}
    if not c.get("usd"):
        return 0.0
    return float(c["usd"]) if c.get("date_et") in (None, today_et().isoformat()) else 0.0


def get_test_cap() -> dict:
    c = kv_get("test_cap") or {}
    return {"usd": c.get("usd") or None, "date_et": c.get("date_et"), "active_today": test_cap() > 0,
            "set_at": c.get("set_at")}


def set_test_cap(usd: float | None, date_et: str | None) -> None:
    if not usd:
        kv_set("test_cap", {"usd": None, "date_et": None, "set_at": utcnow().isoformat()})
        log_event("rule_change", "Trading budget removed: orders are sized by the normal rules again")
        return
    kv_set("test_cap", {"usd": float(usd), "date_et": date_et, "set_at": utcnow().isoformat()})
    when = f"on {date_et} (US date) only; it switches off automatically after that day" if date_et else \
        "every day until it is removed"
    log_event("rule_change", f"Trading budget: at most ${usd:,.0f} of the portfolio may be invested in total, {when}")

def book(b) -> G.Book:
    acct = b.account()
    pos = {p["symbol"]: float(p["market_value"]) for p in b.positions()}
    pend: dict[str, float] = {}
    for o in b.orders(status="open"):
        if o["side"] == "buy":
            q = float(o.get("qty") or 0) - float(o.get("filled_qty") or 0)
            px = float(o.get("limit_price") or 0) or float(o.get("stop_price") or 0)
            pend[o["symbol"]] = pend.get(o["symbol"], 0) + q * px
    return G.Book(equity=float(acct["equity"]), cash=float(acct["cash"]), last_equity=float(acct["last_equity"]),
                  positions=pos, pending_buys=pend)


def kill_switch() -> dict:
    return kv_get("kill_switch", {"tripped": False, "reason": None})


def trip_kill_switch(reason: str) -> None:
    kv_set("kill_switch", {"tripped": True, "reason": reason, "at": utcnow().isoformat()})
    log_event("error", f"KILL SWITCH TRIPPED: {reason}. New entries stopped; exits continue.", level="error")
    from .alerts import alert
    alert("Kill switch tripped", reason)


def trading_allowed() -> tuple[bool, str]:
    s = settings()
    if not s.trading_enabled_env:
        return False, "TRADING_ENABLED is off"
    ks = kill_switch()
    if ks.get("tripped"):
        return False, f"kill switch: {ks.get('reason')}"
    if not R.params().get("trading_enabled", True):
        return False, "trading paused by active rules"
    return True, "ok"


def _cal_days(b) -> list[date]:
    from ..broker.calendar import load_calendar
    s = settings()
    start = date.fromisoformat(s.pilot["start"]) - timedelta(days=14)
    end = date.fromisoformat(s.pilot["end"]) + timedelta(days=14)
    return trading_days(load_calendar(b, start, end))


def deadline_for(cal: list[date], entry: date) -> date:
    p = R.params()
    pilot_end = date.fromisoformat(settings().pilot["end"])
    hold = min(p["planned_hold_days"], p["max_hold_days"])
    return exit_deadline(cal, entry, hold, pilot_end)


def stopped_out_recent() -> dict[str, date]:
    with engine().begin() as c:
        rows = c.execute(select(trades.c.ticker, trades.c.exit_at).where(trades.c.exit_reason == "stop_loss")).all()
    out = {}
    for t, at in rows:
        if at:
            d = at.astimezone(timezone.utc).date()
            out[t] = max(out.get(t, d), d)
    return out


def market_view(b, ticker: str, published_at: datetime) -> tuple[G.Market, dict]:
    asset = b.asset(ticker) or {}
    snap = b.snapshot(ticker) or {}
    lt = (snap.get("latestTrade") or {}).get("p")
    q = snap.get("latestQuote") or {}
    ask, bid = q.get("ap") or None, q.get("bp") or None
    prev_close = (snap.get("prevDailyBar") or {}).get("c")
    bars = b.daily_bars(ticker, 30)
    adv = sum(x["c"] * x["v"] for x in bars[-20:]) / len(bars[-20:]) if bars else None
    # Reference price at news time: the minute bar at publication if during the session, else prior close.
    ref = None
    if published_at.tzinfo is None:
        published_at = published_at.replace(tzinfo=timezone.utc)
    if now_utc() - published_at > timedelta(minutes=16):
        mb = b.minute_bar_at(ticker, published_at)
        if mb and abs(datetime.fromisoformat(mb["t"].replace("Z", "+00:00")) - published_at) < timedelta(hours=2):
            ref = mb["c"]
    if ref is None:
        ref = prev_close
    price = lt or ask
    if ask and lt and abs(ask / lt - 1) > 0.05:
        ask = None  # stale / wide IEX quote; fall back to last trade
    m = G.Market(price=price, ref_price=ref, avg_dollar_volume=adv, tradable=bool(asset.get("tradable")),
                 status=asset.get("status", "inactive"), asset_class=asset.get("class", ""),
                 exchange=asset.get("exchange", ""), halted=not asset.get("tradable", False))
    return m, {"ask": ask, "bid": bid, "last": lt, "prev_close": prev_close}


# --- entries -----------------------------------------------------------------------------

def entries_today() -> int:
    with engine().begin() as c:
        return c.execute(select(func.count()).select_from(trades).where(
            trades.c.entry_date == today_et().isoformat(), trades.c.status != "cancelled")).scalar() or 0


def execute_approved(b) -> dict:
    ok, why = trading_allowed()
    if not ok:
        return {"skipped": why}
    p = R.params()
    s = settings()
    today = today_et()
    hhmm = now_et().strftime("%H:%M")
    cal = _cal_days(b)
    if today not in cal:
        return {"skipped": "not a trading day"}
    with engine().begin() as c:
        props = [dict(r) for r in c.execute(select(proposals).where(proposals.c.status == "approved")
                                             .order_by(proposals.c.combined.desc())).mappings()]
    placed = []
    for pr in props:
        bk = book(b)
        dd = G.check_drawdown(bk, p["daily_drawdown_halt_pct"])
        if not dd.passed:
            kv_set("entries_halted", today.isoformat())
            log_event("skipped", f"Daily drawdown halt: {dd.detail}", level="warn")
            break
        if entries_today() >= p["max_new_trades_per_day"]:
            log_event("skipped", f"Max {p['max_new_trades_per_day']} new trades today reached")
            break
        with engine().begin() as c:
            open_n = c.execute(select(func.count()).select_from(trades).where(
                trades.c.status.in_(["pending", "open", "closing"]))).scalar() or 0
            open_tickers = {r[0] for r in c.execute(select(trades.c.ticker).where(
                trades.c.status.in_(["pending", "open", "closing"])))}
        if open_n >= p["max_open_positions"]:
            log_event("skipped", f"Max open positions ({p['max_open_positions']}) reached")
            break
        pub = pr["published_at"] if pr["published_at"].tzinfo else pr["published_at"].replace(tzinfo=timezone.utc)
        deadline = deadline_for(cal, today)
        m, q = market_view(b, pr["ticker"], pub)
        limit = G.marketable_limit(q["ask"], q["last"], "buy")
        checks = [ch for ch in [G.Check(**x) for x in (pr["checks"] or [])]]
        live = [
            G.check_fresh(pub, now_utc(), p["news_max_age_hours"]),
            G.check_window(today, deadline, date.fromisoformat(s.pilot["end"]), hhmm, p),
            G.check_ticker_free(pr["ticker"], open_tickers | set(bk.positions), stopped_out_recent(), today,
                                p["stop_cooldown_days"], p.get("excluded_tickers", [])),
            G.check_sector(pr["sector"], p),
            G.check_confidence(pr["combined"], p["min_combined_confidence"]),
            G.check_quality(m, p),
            G.check_not_chasing(m.ref_price, m.price, p["anti_chase_pct"]),
            dd,
        ]
        if pr["source_key"] in p.get("disabled_sources", []):
            live.append(G.Check("source_enabled", False, "source disabled by active rules"))
        tc = test_cap()
        if tc:
            p = {**p, "max_invested_usd": tc}
        qty, size_checks = (G.size_order(bk, pr["ticker"], pr["combined"], limit, p) if limit else (0, [G.Check("price", False, "no live price")]))
        live += size_checks
        if qty:
            live.append(G.post_trade_ok(bk, pr["ticker"], qty, limit, p))
        all_checks = checks + live
        if not all(ch.passed for ch in live):
            # Window/limit failures may clear later today; quality/chase/freshness failures are final.
            final = {"fresh", "anti_chase", "liquidity_quality", "ticker_allowed", "sector_allowed", "confidence", "source_enabled"}
            failed = [ch for ch in live if not ch.passed]
            status = "rejected" if any(ch.name in final for ch in failed) or hhmm > p["no_entries_after_et"] else "approved"
            with engine().begin() as c:
                c.execute(update(proposals).where(proposals.c.id == pr["id"]).values(
                    status=status, checks=[ch.as_dict() for ch in all_checks],
                    reject_reasons=[ch.detail for ch in failed]))
            if status == "rejected":
                log_event("skipped", f"{pr['ticker']} not bought: " + "; ".join(ch.detail for ch in failed)[:300])
            continue
        cid = f"al-p{pr['id']}-entry"
        with engine().begin() as c:
            if c.execute(select(trades.c.id).where(trades.c.entry_client_order_id == cid)).first():
                continue  # G18: already placed
            tid = c.execute(insert(trades).values(
                proposal_id=pr["id"], ticker=pr["ticker"], source_key=pr["source_key"], news_url=pr["news_url"],
                news_title=pr["news_title"], published_at=pub, event_type=pr["event_type"], reason=pr["reason"],
                llm_confidence=pr["llm_confidence"], trust_at_entry=pr["trust"], combined=pr["combined"],
                position_pct=round(qty * limit / bk.equity * 100, 2), qty=qty, limit_price=limit,
                entry_client_order_id=cid, entry_date=today.isoformat(), status="pending",
                deadline=deadline.isoformat(), checks=[ch.as_dict() for ch in all_checks], learned=False,
                exit_attempts=0)).inserted_primary_key[0]
            c.execute(update(proposals).where(proposals.c.id == pr["id"]).values(status="executed",
                                                                                 checks=[ch.as_dict() for ch in all_checks]))
        try:
            o = b.submit_order(symbol=pr["ticker"], qty=str(qty), side="buy", type="limit", time_in_force="day",
                               limit_price=f"{limit:.2f}", client_order_id=cid)
            with engine().begin() as c:
                c.execute(update(trades).where(trades.c.id == tid).values(entry_order_id=o.get("id")))
            log_event("order", f"BUY {qty} {pr['ticker']} limit ${limit:.2f} (~{qty * limit / bk.equity * 100:.1f}% of equity). "
                               f"Reason: {pr['reason'][:200]} News: {pr['news_url']}", data={"trade_id": tid})
            placed.append(pr["ticker"])
        except BrokerError as e:
            with engine().begin() as c:
                c.execute(update(trades).where(trades.c.id == tid).values(status="cancelled", exit_reason="order_rejected"))
            log_event("error", f"Entry order for {pr['ticker']} rejected: {str(e)[:200]}", level="warn")
    return {"placed": placed}


# --- stops and exits ---------------------------------------------------------------------

def place_stop(b, t: dict, qty: int) -> None:
    p = R.params()
    sp = G.stop_price(t["entry_price"], p["stop_loss_pct"])
    n = (kv_get(f"stop_seq_{t['id']}", 0) or 0) + 1
    kv_set(f"stop_seq_{t['id']}", n)
    o = b.submit_order(symbol=t["ticker"], qty=str(qty), side="sell", type="stop", time_in_force="gtc",
                       stop_price=f"{sp:.2f}", client_order_id=f"al-t{t['id']}-stop-{n}")
    with engine().begin() as c:
        c.execute(update(trades).where(trades.c.id == t["id"]).values(stop_order_id=o.get("id"), stop_price=sp))
    log_event("order", f"Protective stop for {t['ticker']} at ${sp:.2f} ({p['stop_loss_pct']}% below entry)",
              data={"trade_id": t["id"]})


def _cancel_and_wait(b, order_id: str | None) -> None:
    if not order_id:
        return
    b.cancel_order(order_id)
    for _ in range(10):
        try:
            if b.order(order_id)["status"] in ("canceled", "filled", "expired", "rejected"):
                return
        except BrokerError:
            return
        _time.sleep(0.5)


def start_exit(b, t: dict, reason: str, held_qty: int, quote: dict | None = None) -> None:
    if held_qty <= 0:
        return
    _cancel_and_wait(b, t.get("stop_order_id"))
    # If the stop filled while cancelling, the position is gone; reconcile will close the trade.
    if t.get("stop_order_id"):
        try:
            if b.order(t["stop_order_id"])["status"] == "filled":
                return
        except BrokerError:
            pass
    attempt = (t.get("exit_attempts") or 0) + 1
    q = quote or {}
    if attempt >= 4:
        body = dict(type="market", time_in_force="day")  # liquid names only (G8); last resort after 3 limit tries
    else:
        lim = G.marketable_limit(None, q.get("bid") or q.get("last"), "sell", slippage_pct=0.3 * attempt)
        body = dict(type="limit", time_in_force="day", limit_price=f"{lim:.2f}") if lim else dict(type="market", time_in_force="day")
    cid = f"al-t{t['id']}-exit-{attempt}"
    o = b.submit_order(symbol=t["ticker"], qty=str(held_qty), side="sell", client_order_id=cid, **body)
    with engine().begin() as c:
        c.execute(update(trades).where(trades.c.id == t["id"]).values(
            status="closing", exit_reason=reason, exit_order_id=o.get("id"), exit_client_order_id=cid,
            exit_attempts=attempt))
    log_event("exit", f"SELL {held_qty} {t['ticker']} ({reason}), attempt {attempt}", data={"trade_id": t["id"]})
    if attempt >= 4:
        from .alerts import alert
        alert(f"Exit for {t['ticker']} needed {attempt} attempts", f"Trade {t['id']} ({reason}) is being sold at market.")


def close_trade(t: dict, price: float, at: datetime, reason: str, qty: int) -> None:
    p = R.params()
    pnl = round((price - t["entry_price"]) * qty, 2)
    ret = round((price / t["entry_price"] - 1) * 100, 3)
    with engine().begin() as c:
        c.execute(update(trades).where(trades.c.id == t["id"]).values(
            status="closed", exit_price=price, exit_at=at, exit_reason=reason, pnl=pnl, return_pct=ret, learned=True))
    log_event("exit", f"Closed {t['ticker']}: {ret:+.2f}% (${pnl:+,.2f}), {reason}", data={"trade_id": t["id"]})
    T.update_after_trade(t["source_key"], t["id"], ret, p["stop_loss_pct"], t["ticker"])  # G27


def _ts(x: str | None) -> datetime:
    return datetime.fromisoformat(x.replace("Z", "+00:00")) if x else utcnow()


def monitor(b, market_open: bool) -> dict:
    """Reconcile every trade with Alpaca (source of truth), keep stops attached, run exits."""
    s = settings()
    p = R.params()
    today = today_et()
    hhmm = now_et().strftime("%H:%M")
    cal = _cal_days(b)
    positions = {x["symbol"]: x for x in b.positions()}
    with engine().begin() as c:
        live = [dict(r) for r in c.execute(select(trades).where(
            trades.c.status.in_(["pending", "open", "closing"]))).mappings()]
    close_all = kv_get("close_all_requested")
    close_some = set((kv_get("close_tickers_requested") or {}).get("tickers") or [])
    out = {"filled": 0, "closed": 0, "exits": 0, "stops": 0}
    ledger_tickers = set()
    for t in live:
        ledger_tickers.add(t["ticker"])
        try:
            if t["status"] == "pending":
                o = b.order_by_client_id(t["entry_client_order_id"]) if not t.get("entry_order_id") else b.order(t["entry_order_id"])
                if not o:
                    continue
                filled = int(float(o.get("filled_qty") or 0))
                if o["status"] == "filled" or (o["status"] in ("canceled", "expired") and filled > 0):
                    entry_px = float(o["filled_avg_price"])
                    with engine().begin() as c:
                        c.execute(update(trades).where(trades.c.id == t["id"]).values(
                            status="open", entry_price=entry_px, entry_at=_ts(o.get("filled_at")), qty=filled,
                            entry_order_id=o["id"]))
                    t.update(entry_price=entry_px, qty=filled, status="open")
                    log_event("fill", f"Bought {filled} {t['ticker']} at ${entry_px:.2f}", data={"trade_id": t["id"]})
                    place_stop(b, t, filled)  # G7
                    out["filled"] += 1; out["stops"] += 1
                elif o["status"] in ("canceled", "expired", "rejected"):
                    with engine().begin() as c:
                        c.execute(update(trades).where(trades.c.id == t["id"]).values(status="cancelled", exit_reason=f"entry_{o['status']}"))
                    log_event("order", f"Entry for {t['ticker']} {o['status']} without fill")
                elif market_open:
                    sub = _ts(o.get("submitted_at") or o.get("created_at"))
                    if utcnow() - sub > timedelta(minutes=s.schedule["entry_expiry_minutes"]):
                        b.cancel_order(o["id"])
                        log_event("order", f"Cancelled unfilled entry for {t['ticker']} after {s.schedule['entry_expiry_minutes']} min")
                continue

            pos = positions.get(t["ticker"])
            held = int(float(pos["qty"])) if pos else 0

            if t["status"] == "closing":
                o = b.order(t["exit_order_id"]) if t.get("exit_order_id") else None
                if o and o["status"] == "filled":
                    close_trade(t, float(o["filled_avg_price"]), _ts(o.get("filled_at")), t["exit_reason"], int(float(o["filled_qty"])))
                    out["closed"] += 1
                    continue
                if held == 0:  # sold by stop or elsewhere
                    _close_from_history(b, t)
                    out["closed"] += 1
                    continue
                if o and market_open and o["status"] in ("new", "accepted", "partially_filled") and \
                        utcnow() - _ts(o.get("submitted_at")) > timedelta(minutes=2):
                    b.cancel_order(o["id"])
                    _cancel_and_wait(b, o["id"])
                    _, q = market_view(b, t["ticker"], utcnow())
                    start_exit(b, {**t, "stop_order_id": None}, t["exit_reason"], held, q)
                elif o and market_open and o["status"] in ("canceled", "expired", "rejected"):
                    _, q = market_view(b, t["ticker"], utcnow())
                    start_exit(b, {**t, "stop_order_id": None}, t["exit_reason"], held, q)
                continue

            # status open
            if held == 0:
                _close_from_history(b, t)
                out["closed"] += 1
                continue
            stop_ok = False
            if t.get("stop_order_id"):
                so = b.order(t["stop_order_id"])
                if so["status"] == "filled":
                    close_trade(t, float(so["filled_avg_price"]), _ts(so.get("filled_at")), "stop_loss", int(float(so["filled_qty"])))
                    out["closed"] += 1
                    continue
                stop_ok = so["status"] in ("new", "accepted", "held", "pending_new", "partially_filled")
            if not stop_ok:
                place_stop(b, t, held)
                out["stops"] += 1
                log_event("error", f"Stop for {t['ticker']} was missing and has been re-placed", level="warn")
            if not market_open:
                continue
            entry_d = date.fromisoformat(t["entry_date"])
            deadline = deadline_for(cal, entry_d)
            price = float(pos["current_price"])
            weight = float(pos["market_value"]) / float(b.account()["equity"]) * 100
            reason = None
            if close_all:
                reason = "rule_change_close_all"
            elif t["ticker"] in close_some:
                reason = "rule_change_close"
            elif G.must_exit(today, deadline, hhmm, _time_exit_hhmm(b, today)):
                reason = "pilot_end" if today.isoformat() == s.pilot["end"] else "time_exit"
            elif price >= t["entry_price"] * (1 + p["take_profit_pct"] / 100):
                reason = "take_profit"
            elif weight > p["max_position_pct"]:
                reason = "trim_over_cap"  # G4: close fully (safest trim)
            elif price <= t["entry_price"] * (1 - p["stop_loss_pct"] / 100):
                reason = "stop_loss"  # stop rule tightened by email, or stop not yet triggered
            if reason:
                _, q = market_view(b, t["ticker"], utcnow())
                start_exit(b, t, reason, held, q)
                out["exits"] += 1
        except BrokerError as e:
            log_event("error", f"Broker error while monitoring {t['ticker']}: {str(e)[:200]}", level="warn")
    if close_all and market_open:
        kv_set("close_all_requested", None)
    if close_some and market_open:
        kv_set("close_tickers_requested", None)
    # G19/G20: positions Alpaca holds that the ledger does not know about.
    orphans = set(positions) - ledger_tickers
    if orphans:
        log_event("error", f"Reconciliation: Alpaca holds {sorted(orphans)} with no open trade in the ledger", level="error")
        known = kv_get("orphans_alerted", [])
        if sorted(orphans) != known:
            kv_set("orphans_alerted", sorted(orphans))
            from .alerts import alert
            alert("Reconciliation mismatch", f"Alpaca holds {sorted(orphans)} that the ledger does not track. "
                  "They will be sold at the next time-exit window because they have no news reason.")
        if market_open and hhmm >= _time_exit_hhmm(b, today):
            for sym in orphans:
                pos = positions[sym]
                if float(pos["qty"]) > 0:
                    b.submit_order(symbol=sym, qty=str(int(float(pos["qty"]))), side="sell", type="market",
                                   time_in_force="day", client_order_id=f"al-orphan-{sym}-{today.isoformat()}")
    acct = b.account()
    if float(acct["cash"]) < 0:
        trip_kill_switch(f"cash is negative (${float(acct['cash']):,.2f})")
    return out


def _time_exit_hhmm(b, d: date) -> str:
    from ..broker.calendar import load_calendar, session
    s = settings()
    sess = session(kv_get("calendar", []) or [], d)
    if sess and sess["close"] < "16:00":  # early close: exit 15 min before
        h, m = map(int, sess["close"].split(":"))
        mins = h * 60 + m - 15
        return f"{mins // 60:02d}:{mins % 60:02d}"
    return s.schedule["time_exit_et"]


def _close_from_history(b, t: dict) -> None:
    """Position disappeared: find the sell fill in Alpaca's order history."""
    after = (t.get("entry_at") or utcnow() - timedelta(days=7)) - timedelta(minutes=1)
    sells = [o for o in b.orders(status="closed", after=after) if o["symbol"] == t["ticker"] and o["side"] == "sell"
             and o["status"] == "filled"]
    if not sells:
        log_event("error", f"{t['ticker']} position gone but no sell fill found; will retry", level="warn")
        return
    o = sells[0]
    reason = "stop_loss" if o.get("type") == "stop" else (t.get("exit_reason") or "external_sell")
    close_trade(t, float(o["filled_avg_price"]), _ts(o.get("filled_at")), reason, int(float(o["filled_qty"])))
