"""Entries, stops, exits, idempotency, learning, reporting with a fake paper broker."""
from datetime import datetime, timedelta, timezone

from sqlalchemy import insert, select

from app import clock
from app.db import claim_run, engine, proposals, trades, trust
from app.engine import trading
from app.trust import scores as T

ET_10AM_MON = datetime(2026, 12, 14, 15, 0, tzinfo=timezone.utc)  # 10:00 ET


def add_proposal(ticker="NVDA", combined=0.7, source="sec_edgar"):
    now = clock.now_utc()
    with engine().begin() as c:
        return c.execute(insert(proposals).values(
            run_key="r", news_id="n", ticker=ticker, event_type="contract", direction="long", sector="technology",
            llm_confidence=0.8, trust=0.9, combined=combined, reason="NVIDIA disclosed a large multi-year supply contract.",
            source_key=source, news_url="https://www.sec.gov/x", news_title="8-K", published_at=now - timedelta(hours=1),
            event_key=f"{ticker}:contract", status="approved", reject_reasons=[], checks=[], created_at=now)).inserted_primary_key[0]


def all_trades():
    with engine().begin() as c:
        return [dict(r) for r in c.execute(select(trades)).mappings()]


def test_entry_is_idempotent(fake_broker):
    clock.set_now(ET_10AM_MON)
    add_proposal()
    trading.execute_approved(fake_broker)
    trading.execute_approved(fake_broker)  # duplicate scheduler fire
    buys = [o for o in fake_broker.submitted if o["side"] == "buy"]
    assert len(buys) == 1
    assert buys[0]["type"] == "limit" and buys[0]["client_order_id"].startswith("al-p")
    t = all_trades()[0]
    assert t["news_url"] and t["reason"] and t["status"] == "pending"
    assert float(buys[0]["qty"]) * float(buys[0]["limit_price"]) <= 8000.01


def test_run_claim_idempotent():
    assert claim_run("pre_open:2026-12-14", "analysis")
    assert not claim_run("pre_open:2026-12-14", "analysis")


def test_fill_attaches_stop_and_time_exit_on_deadline(fake_broker):
    clock.set_now(ET_10AM_MON)
    add_proposal()
    trading.execute_approved(fake_broker)
    buy = fake_broker.submitted[0]
    fake_broker.fill(buy["id"], 100.0)
    trading.monitor(fake_broker, market_open=True)
    stops = [o for o in fake_broker.submitted if o["type"] == "stop"]
    assert len(stops) == 1 and float(stops[0]["stop_price"]) == 95.0 and stops[0]["time_in_force"] == "gtc"
    t = all_trades()[0]
    assert t["status"] == "open" and t["deadline"] == "2026-12-15"  # planned hold 2 days
    # Day 2, 15:46 ET -> forced exit
    clock.set_now(datetime(2026, 12, 15, 20, 46, tzinfo=timezone.utc))
    trading.monitor(fake_broker, market_open=True)
    sells = [o for o in fake_broker.submitted if o["side"] == "sell" and o["type"] != "stop"]
    assert len(sells) == 1 and fake_broker.orders_[stops[0]["id"]]["status"] == "canceled"
    fake_broker.prices["NVDA"] = 102.0
    fake_broker.fill(sells[0]["id"], 102.0)
    trading.monitor(fake_broker, market_open=True)
    t = all_trades()[0]
    assert t["status"] == "closed" and t["exit_reason"] == "time_exit" and round(t["return_pct"], 2) == 2.0


def test_stop_fill_closes_trade_and_lowers_trust(fake_broker):
    clock.set_now(ET_10AM_MON)
    T.ensure_sources()
    before = T.score("alpaca_news")
    add_proposal(source="alpaca_news", combined=0.6)
    trading.execute_approved(fake_broker)
    fake_broker.fill(fake_broker.submitted[0]["id"], 100.0)
    trading.monitor(fake_broker, market_open=True)
    stop = [o for o in fake_broker.submitted if o["type"] == "stop"][0]
    fake_broker.fill(stop["id"], 95.0)
    trading.monitor(fake_broker, market_open=True)
    t = all_trades()[0]
    assert t["status"] == "closed" and t["exit_reason"] == "stop_loss"
    after = T.score("alpaca_news")
    assert after < before and before - after < 0.1  # smoothed: one trade cannot swing it


def test_trust_bounds():
    assert T.new_score(0.4, 0.0, 100) == T.LO
    assert 0.99 < T.new_score(0.9, 100.0, 100) <= T.HI and T.new_score(1.0, 1e6, 1) == T.HI
    assert T.reward(-5, 5) == 0 and T.reward(0, 5) == 0.5 and T.reward(10, 5) == 1


def test_no_entries_when_kill_switch_tripped(fake_broker, monkeypatch):
    clock.set_now(ET_10AM_MON)
    monkeypatch.setattr("app.engine.alerts.alert", lambda *a: None)
    trading.trip_kill_switch("test")
    add_proposal()
    assert "kill switch" in trading.execute_approved(fake_broker)["skipped"]
    assert not fake_broker.submitted


def test_drawdown_halts_entries(fake_broker):
    clock.set_now(ET_10AM_MON)
    fake_broker.last_equity = 104000  # equity 100k => -3.8%
    add_proposal()
    trading.execute_approved(fake_broker)
    assert not fake_broker.submitted


def test_anti_chase_rejects(fake_broker, monkeypatch):
    clock.set_now(ET_10AM_MON)
    fake_broker.prices["NVDA"] = 120.0
    monkeypatch.setattr(fake_broker, "snapshot", lambda s: {"latestTrade": {"p": 120.0}, "latestQuote": {"ap": 120.05, "bp": 119.9},
                                                           "prevDailyBar": {"c": 100.0}})
    pid = add_proposal()
    trading.execute_approved(fake_broker)
    assert not fake_broker.submitted
    with engine().begin() as c:
        assert c.execute(select(proposals.c.status).where(proposals.c.id == pid)).scalar() == "rejected"


def test_report_quiet_day(fake_broker):
    from app.reports.daily import build
    clock.set_now(datetime(2026, 12, 14, 13, 45, tzinfo=timezone.utc))
    r = build(fake_broker)
    assert "Quiet day" in r["subject"] and "Mon 14 Dec" in r["subject"] and r["subject"].startswith("Anchorline Pilot | ")
    assert "No trades since the last report" in r["text"] and "Active rules" in r["text"]
    for h in ("At a glance", "1. Trades", "2. Open positions", "3. Today's plan", "4. Instructions", "5. Learning",
              "6. Cost and exceptions", "Next exits due", "no real money"):
        assert h in r["text"], h
    assert "<html" not in r["text"] and "<h2" in r["html"]


def test_report_with_trade(fake_broker):
    from app.reports.daily import build
    clock.set_now(ET_10AM_MON)
    add_proposal()
    trading.execute_approved(fake_broker)
    fake_broker.fill(fake_broker.submitted[0]["id"], 100.0)
    trading.monitor(fake_broker, market_open=True)
    r = build(fake_broker)
    assert "BOUGHT" in r["text"] and "https://www.sec.gov/x" in r["text"]


def test_secrets_scrubbed_from_outgoing(monkeypatch):
    from app.config import settings
    from app.mail.client import scrub
    s = settings()
    monkeypatch.setattr(s, "alpaca_secret", "SUPERSECRET123")
    assert "SUPERSECRET123" not in scrub("key is SUPERSECRET123")


def test_closing_summary_is_plain_and_respects_send_gates(fresh_db, monkeypatch):
    """After-close email: quiet day wording, human text, sent only to active recipients when sending is on."""
    from datetime import date
    from app.mail import prefs
    from app.reports import closing

    class B:
        def account(self): return {"equity": "100000", "last_equity": "100000", "cash": "100000"}
        def positions(self): return []

    r = closing.build(B(), date(2026, 12, 16))
    assert r["subject"].startswith("Anchorline Pilot | Close, Wed 16 Dec | $100,000") and "quiet day" in r["subject"]
    assert "What I bought" in r["text"] and "Nothing today" in r["text"] and "all cash" in r["text"]
    assert "max_position_pct" not in r["text"] and "paper" in r["text"].lower()
    # sending off -> saved, nothing emailed
    prefs.update(sending_enabled=False)
    assert closing.send_closing(B(), date(2026, 12, 16))["status"].startswith("saved, not emailed")
    assert fresh_db == []
    # on, one active + one paused recipient -> exactly one email
    prefs.update(sending_enabled=True, recipients=["a@example.com", "b@example.com"], paused=["b@example.com"])
    monkeypatch.setattr(closing, "S", closing.S)
    closing.send_closing(B(), date(2026, 12, 17))
    assert [m["to"] for m in fresh_db] == ["a@example.com"]
