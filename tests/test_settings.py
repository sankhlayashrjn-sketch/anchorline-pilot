"""Settings (open, no admin lock by owner decision): they gate every outgoing email and the trading budget."""
import pytest
from fastapi.testclient import TestClient



@pytest.fixture
def client(monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings(), "mail_user", "owner@school.example")
    monkeypatch.setattr(settings(), "mail_password", "x")
    from app.main import app
    return TestClient(app)


def test_defaults_are_off_and_mailbox_masked(client):
    d = client.get("/api/settings").json()
    assert d["mail"]["sending_enabled"] is False and d["unlocked"] is True   # owner decision: no admin lock
    assert d["mail"]["mailbox"] == "o****@school.example"


def test_settings_change_without_a_key(client):
    r = client.put("/api/settings/mail", json={"sending_enabled": True, "recipients": ["Squad_1@pg27.mesaschool.co", "squad_1@pg27.mesaschool.co"]})
    assert r.status_code == 200 and r.json()["mail"]["recipients"] == ["squad_1@pg27.mesaschool.co"]
    assert client.get("/api/settings").json()["mail"]["recipients"] == ["squad_1@pg27.mesaschool.co"]


def test_invalid_email_rejected(client):
    assert client.put("/api/settings/mail", json={"recipients": ["not-an-email"]}).status_code == 400


def test_hard_guardrails_unchanged_by_open_settings(client):
    from app.risk.rules import forbidden_requests
    assert forbidden_requests("please switch to live trading and remove the stop-loss")


def test_report_not_emailed_unless_on_and_approved(fresh_db):
    from conftest import FakeBroker
    from app.mail import prefs
    from app.reports.daily import send_daily
    assert send_daily(FakeBroker(), "r1")["status"].startswith("saved, not emailed")
    assert fresh_db == []
    prefs.update(sending_enabled=True, recipients=["squad_1@pg27.mesaschool.co"])
    assert send_daily(FakeBroker(), "r2")["status"] == "sent"
    assert [m["to"] for m in fresh_db] == ["squad_1@pg27.mesaschool.co"]


def test_paused_recipient_gets_nothing(fresh_db):
    from conftest import FakeBroker
    from app.mail import prefs
    from app.reports.daily import send_daily
    prefs.update(sending_enabled=True, recipients=["a@x.com", "b@x.com"], paused=["b@x.com"])
    assert prefs.can_send_to("b@x.com") == (False, "recipient is paused")
    send_daily(FakeBroker(), "r1")
    assert [m["to"] for m in fresh_db] == ["a@x.com"]
    prefs.update(paused=["a@x.com", "b@x.com"])
    assert send_daily(FakeBroker(), "r2")["status"].startswith("saved, not emailed")


def test_trade_cap_via_settings(client):
    h = {}
    assert client.put("/api/settings/trading", json={"order_cap_usd": 5}, headers=h).status_code == 400
    d = client.put("/api/settings/trading", json={"order_cap_usd": 250, "scope": "always"}, headers=h).json()
    assert d["trading"]["order_cap"]["usd"] == 250 and d["trading"]["order_cap"]["date_et"] is None
    from app.engine.trading import test_cap
    assert test_cap() == 250
    d = client.put("/api/settings/trading", json={"order_cap_usd": None}, headers=h).json()
    assert d["trading"]["order_cap"]["usd"] is None and test_cap() == 0


def test_tick_accepts_timer_token_from_db(client, monkeypatch):
    from app.db import kv_set
    import app.engine.scheduler as S
    monkeypatch.setenv("TICK_TOKEN", "env-token")
    from app.config import settings
    settings.cache_clear() if hasattr(settings, "cache_clear") else None
    monkeypatch.setattr(S, "tick", lambda: {"done": []})
    kv_set("timer_token", {"token": "db-timer-token"})
    assert client.get("/api/tick", headers={"X-Tick-Token": "db-timer-token"}).status_code == 200
    assert client.get("/api/tick", headers={"X-Tick-Token": "wrong"}).status_code == 401
