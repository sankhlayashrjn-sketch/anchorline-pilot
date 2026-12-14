"""Client families managed in Settings, and the per-family view."""
import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client(fresh_db):
    from app.main import app
    return TestClient(app)


def test_demo_link_needs_a_family_first(client):
    assert client.get("/api/family/demo").status_code == 404
    assert client.get("/api/families").json() == {"families": []}


def test_add_families_and_view_each(client, monkeypatch):
    import app.web.api as A
    monkeypatch.setattr(A, "_dash", lambda: {"meta": {}, "account": {"equity": 101000.0, "baseline": 100000.0, "cash": 80000.0},
                                             "trades": [{"ticker": "ACME", "pnl": 500.0, "status": "closed"}], "equity_curve": []})
    r = client.put("/api/settings/families", json={"families": [
        {"name": "Mehta family", "members": "Ravi, Asha", "invested": 20000},
        {"name": "Kapoor family", "invested": 5000}]})
    assert r.status_code == 200
    fams = r.json()["families"]
    assert [f["id"] for f in fams] == ["mehta-family", "kapoor-family"] and fams[0]["share_pct"] == 20
    d = client.get("/api/family/kapoor-family").json()
    assert d["family"]["name"] == "Kapoor family" and d["value"] == 5050.0 and d["gain"] == 50.0
    assert d["contributions"] == [{"ticker": "ACME", "amount": 25.0, "status": "closed"}]
    assert client.get("/api/family/demo").json()["family"]["id"] == "mehta-family"   # brief's link -> first family
    assert client.get("/api/family/nobody").status_code == 404


@pytest.mark.parametrize("bad", [
    [{"name": "", "invested": 100}],
    [{"name": "A", "invested": -5}],
    [{"name": "A", "invested": "lots"}],
    [{"name": "A", "invested": 60000}, {"name": "B", "invested": 50000}],   # more than the pool
])
def test_invalid_families_rejected(client, bad):
    assert client.put("/api/settings/families", json={"families": bad}).status_code == 400
