"""G1: paper only, enforced in code."""
import re
from pathlib import Path

import httpx
import pytest

from app.broker.alpaca import AlpacaPaper, NotPaperError, assert_paper_url

ROOT = Path(__file__).resolve().parent.parent
LIVE_HOST = "api" + ".alpaca.markets"  # built so this file itself does not contain the live URL


def test_live_url_rejected():
    with pytest.raises(NotPaperError):
        assert_paper_url("https://" + LIVE_HOST)
    with pytest.raises(NotPaperError):
        AlpacaPaper(key="k", secret="s", base_url="https://" + LIVE_HOST)


def test_paper_url_accepted():
    assert_paper_url("https://paper-api.alpaca.markets")
    assert_paper_url("https://paper-api.alpaca.markets/")


def test_non_paper_account_refused():
    def handler(req):
        return httpx.Response(200, json={"account_number": "123456789", "equity": "100000"})
    b = AlpacaPaper(key="k", secret="s", transport=httpx.MockTransport(handler))
    with pytest.raises(NotPaperError):
        b.verify_paper_account()


def test_paper_account_accepted():
    b = AlpacaPaper(key="k", secret="s", transport=httpx.MockTransport(
        lambda r: httpx.Response(200, json={"account_number": "PA3XYZ", "equity": "100000"})))
    assert b.verify_paper_account()["account_number"].startswith("PA")


def test_no_live_url_anywhere_in_code():
    pat = re.compile(r"https?://" + re.escape(LIVE_HOST))
    hits = []
    for p in list(ROOT.joinpath("app").rglob("*.py")) + [ROOT / "config.yaml"]:
        if pat.search(p.read_text(encoding="utf-8")):
            hits.append(str(p))
    assert not hits, f"live Alpaca URL found in {hits}"


def test_env_example_has_no_secrets():
    text = (ROOT / ".env.example").read_text(encoding="utf-8")
    for line in text.splitlines():
        if "=" in line and not line.startswith("#"):
            k, v = line.split("=", 1)
            if any(w in k for w in ("KEY", "SECRET", "PASSWORD", "TOKEN")):
                assert v.strip() in ("", "changeme"), f"{k} has a value in .env.example"
