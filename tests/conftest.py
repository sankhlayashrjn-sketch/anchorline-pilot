import os
from datetime import datetime, timezone

os.environ["GEMINI_API_KEY"] = ""      # tests never call the real LLM
os.environ["MAIL_ADDRESS"] = ""
os.environ["MAIL_APP_PASSWORD"] = ""
os.environ["MAIL_SEND_ENABLED"] = "false"

import pytest
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool

from app import clock, db
from app.config import settings


@pytest.fixture(autouse=True)
def fresh_db(monkeypatch):
    settings.cache_clear()
    e = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    db.set_engine(e)
    # Outgoing mail is captured, never sent.
    sent = []
    monkeypatch.setattr("app.mail.client.send", lambda to, subject, text, html=None, in_reply_to=None: sent.append(
        {"to": to, "subject": subject, "text": text}) or "<id>")
    yield sent
    clock.set_now(None)


class FakeBroker:
    """In-memory stand-in for AlpacaPaper with realistic order behaviour."""

    def __init__(self, equity=100000.0, cash=100000.0, last_equity=100000.0):
        self.equity, self.cash, self.last_equity = equity, cash, last_equity
        self.pos = {}           # sym -> dict(qty, price)
        self.orders_ = {}       # id -> order
        self.by_cid = {}
        self.submitted = []
        self.prices = {}
        self.cal = [{"date": d, "open": "09:30", "close": "16:00"} for d in
                    ["2026-12-10", "2026-12-11", "2026-12-14", "2026-12-15", "2026-12-16", "2026-12-17", "2026-12-18",
                     "2026-12-21", "2026-12-22", "2026-12-23"]]

    def account(self):
        lv = sum(p["qty"] * p["price"] for p in self.pos.values())
        return {"account_number": "PA123", "equity": str(self.cash + lv), "cash": str(self.cash),
                "last_equity": str(self.last_equity), "long_market_value": str(lv)}

    def verify_paper_account(self):
        return self.account()

    def positions(self):
        return [{"symbol": s, "qty": str(p["qty"]), "market_value": str(p["qty"] * p["price"]), "current_price": str(p["price"]),
                 "unrealized_pl": "0", "unrealized_plpc": "0"} for s, p in self.pos.items()]

    def orders(self, status="all", after=None, limit=500):
        if status == "open":
            return [o for o in self.orders_.values() if o["status"] in ("new", "accepted")]
        return list(self.orders_.values())

    def order(self, oid):
        return self.orders_[oid]

    def order_by_client_id(self, cid):
        return self.by_cid.get(cid)

    def submit_order(self, **b):
        if b.get("client_order_id") in self.by_cid:
            return self.by_cid[b["client_order_id"]]
        oid = f"o{len(self.orders_) + 1}"
        o = {"id": oid, "status": "new", "filled_qty": "0", "filled_avg_price": None, "submitted_at": datetime.now(timezone.utc).isoformat(), **b}
        self.orders_[oid] = o
        self.by_cid[b.get("client_order_id")] = o
        self.submitted.append(o)
        return o

    def fill(self, oid, price):
        o = self.orders_[oid]
        q = int(float(o["qty"]))
        o.update(status="filled", filled_qty=str(q), filled_avg_price=str(price), filled_at=datetime.now(timezone.utc).isoformat())
        if o["side"] == "buy":
            self.cash -= q * price
            self.pos[o["symbol"]] = {"qty": q, "price": price}
        else:
            self.cash += q * price
            self.pos.pop(o["symbol"], None)

    def cancel_order(self, oid):
        if self.orders_[oid]["status"] in ("new", "accepted"):
            self.orders_[oid]["status"] = "canceled"

    def clock(self):
        return {"is_open": True}

    def calendar(self, start, end):
        return self.cal

    def asset(self, s):
        return {"tradable": True, "status": "active", "class": "us_equity", "exchange": "NASDAQ"}

    def snapshot(self, s):
        p = self.prices.get(s, 100.0)
        return {"latestTrade": {"p": p}, "latestQuote": {"ap": p * 1.0005, "bp": p * 0.9995}, "prevDailyBar": {"c": p * 0.99}}

    def daily_bars(self, s, days=30):
        return [{"c": self.prices.get(s, 100.0), "v": 2_000_000}] * 20

    def minute_bar_at(self, s, t):
        return None

    def portfolio_history(self, *a, **k):
        return {}

    def news(self, *a, **k):
        return {"news": []}


@pytest.fixture
def fake_broker():
    return FakeBroker()
