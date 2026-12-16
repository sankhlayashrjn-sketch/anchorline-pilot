"""The heartbeat. `tick()` runs every minute (APScheduler) and can also be triggered by an external
pinger. It decides what is due from the clock and the Alpaca calendar; every job is keyed by date
so a restart or duplicate fire never repeats it (G18)."""
from __future__ import annotations

import threading
import traceback
from datetime import date, datetime, timedelta

from ..broker.alpaca import AlpacaPaper, BrokerError, NotPaperError
from ..clock import now_et, now_utc, today_et
from ..config import settings
from ..db import claim_run, finish_run, kv_get, kv_set, log_event, release_run, utcnow
from . import trading

_lock = threading.Lock()
_broker: AlpacaPaper | None = None


def broker() -> AlpacaPaper:
    global _broker
    if _broker is None:
        _broker = AlpacaPaper()
        _broker.verify_paper_account()  # G1 at startup
    return _broker


def run_once(run_key: str, job: str, fn, retry_on_error: bool = True):
    if not claim_run(run_key, job):
        return None
    try:
        log_event("run_start", f"Run {run_key} started")
        res = fn()
        finish_run(run_key, "ok", res if isinstance(res, dict) else {"result": str(res)})
        return res
    except Exception as e:
        log_event("error", f"Run {run_key} failed: {type(e).__name__}: {str(e)[:300]}", level="error",
                  data={"trace": traceback.format_exc()[-1500:]})
        if retry_on_error:
            release_run(run_key)  # retried on the next tick
        else:
            finish_run(run_key, "error", {"error": str(e)[:300]})
        return None


def _due(key: str, minutes: int) -> bool:
    last = kv_get(key)
    if last and datetime.fromisoformat(last) > utcnow() - timedelta(minutes=minutes):
        return False
    kv_set(key, utcnow().isoformat())
    return True


def tick() -> dict:
    """One tick at a time across all processes/instances: thread lock + Postgres advisory lock."""
    if not _lock.acquire(blocking=False):
        return {"skipped": "tick already running"}
    from sqlalchemy import text
    from ..db import engine
    conn = None
    try:
        if engine().dialect.name == "postgresql":
            conn = engine().connect()
            if not conn.execute(text("select pg_try_advisory_lock(770101)")).scalar():
                return {"skipped": "tick running elsewhere"}
        return _tick()
    finally:
        if conn is not None:
            try:
                conn.execute(text("select pg_advisory_unlock(770101)"))
                conn.close()
            except Exception:
                pass
        _lock.release()


def _tick() -> dict:
    s = settings()
    done = []
    kv_set("last_tick", utcnow().isoformat())
    # Inbox first, so a rule change is in force before any decision (G25).
    if _due("inbox_due", s.schedule["inbox_poll_minutes"]):
        from ..mail.handler import poll_inbox
        poll_inbox()
        done.append("inbox")
    try:
        b = broker()
    except NotPaperError as e:
        log_event("error", f"REFUSING TO RUN: {e}", level="error")
        return {"error": "not paper"}
    except (BrokerError, Exception) as e:
        if _due("broker_err_logged", 30):
            log_event("error", f"Broker unavailable: {type(e).__name__}: {str(e)[:120]}", level="warn")
        return {"error": "broker unavailable"}

    d = today_et()
    hhmm = now_et().strftime("%H:%M")
    start, end = date.fromisoformat(s.pilot["start"]), date.fromisoformat(s.pilot["end"])
    cal = trading._cal_days(b)
    is_day = d in cal
    in_window = start <= d <= end
    sch = s.schedule

    if is_day and in_window:
        import os
        import time as _t
        from .analysis import analyse
        from ..reports.daily import send_daily
        deadline = _t.monotonic() + float(os.environ.get("TICK_BUDGET_S", "240"))
        # 1) Positions first: fills, stops, exits are the time-critical part.
        try:
            clk = b.clock()
        except BrokerError:
            clk = {"is_open": False}
        if clk.get("is_open"):
            if _due("monitor_due", 2):
                trading.monitor(b, market_open=True)
                done.append("monitor")
            trading.execute_approved(b)
        # 2) Report before the open, every pilot day (quiet days too).
        if sch["report_et"] <= hhmm < "16:00":
            if run_once(f"report:{d}", "report", lambda: send_daily(b, f"report:{d}"), retry_on_error=False) is not None:
                done.append("report")
        if sch["eod_et"] <= hhmm < "20:00":
            if run_once(f"eod:{d}", "eod", lambda: eod(b)) is not None:
                done.append("eod")
            # After the close: a plain-language summary of the day (own run key, so it is sent once).
            from ..reports.closing import send_closing
            if run_once(f"closing:{d}", "report", lambda: send_closing(b, d), retry_on_error=False) is not None:
                done.append("closing")
        if d == end and "16:30" <= hhmm < "20:00":
            run_once("final_report", "report", lambda: send_daily(b, "final_report"), retry_on_error=False)
        # 3) News: gather at scheduled times, then work the backlog within the time budget.
        if sch["pre_open_analysis_et"] <= hhmm < "15:00":
            slots = [("pre_open", sch["pre_open_analysis_et"], "09:30")] + [
                (f"intraday:{t}", t, "15:00") for t in sch["intraday_analysis_et"]]
            gathered = False
            for name, lo, hi in slots:
                if lo <= hhmm < hi and not gathered:
                    k = f"{name}:{d}"
                    if run_once(k, "analysis", lambda k=k: analyse(k, b, deadline)) is not None:
                        done.append(k)
                        gathered = True
            if not gathered and deadline - _t.monotonic() > 90:
                res = analyse(f"backlog:{d}", b, deadline, do_gather=False)
                if res.get("shortlisted"):
                    done.append("backlog")
            if clk.get("is_open"):
                trading.execute_approved(b)  # act on anything just approved
    elif d > end:
        # After the pilot: keep reconciling in case anything is left (should be nothing).
        if _due("post_pilot_monitor", 60):
            try:
                trading.monitor(b, market_open=bool(b.clock().get("is_open")))
            except Exception:
                pass
    return {"done": done, "et": hhmm}


def eod(b) -> dict:
    from sqlalchemy import update
    from sqlalchemy import insert
    from ..db import engine, equity_snapshots, proposals
    res = trading.monitor(b, market_open=False)
    acct = b.account()
    with engine().begin() as c:
        c.execute(insert(equity_snapshots).values(at=utcnow(), equity=float(acct["equity"]), cash=float(acct["cash"]),
                                                  long_value=float(acct.get("long_market_value") or 0)))
        c.execute(update(proposals).where(proposals.c.status == "approved").values(status="expired"))
    # Auto-clear a tripped kill switch only if the condition behind it no longer holds (cash positive).
    ks = trading.kill_switch()
    if ks.get("tripped") and float(acct["cash"]) > 0 and "cash" in (ks.get("reason") or ""):
        kv_set("kill_switch", {"tripped": False, "reason": None})
        log_event("info", "Kill switch cleared at end of day: cash is positive again")
    log_event("run_start", f"End of day: equity ${float(acct['equity']):,.2f}, cash ${float(acct['cash']):,.2f}")
    return {"monitor": res, "equity": acct["equity"]}
