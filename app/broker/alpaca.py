"""Alpaca PAPER client (G1). Refuses anything that is not the paper endpoint and a paper account."""
from __future__ import annotations

import time as _time
from datetime import date, datetime, timedelta, timezone
from typing import Any

import httpx

from ..config import ALPACA_DATA_URL, ALPACA_PAPER_URL, settings


class NotPaperError(RuntimeError):
    pass


class BrokerError(RuntimeError):
    pass


def assert_paper_url(url: str) -> None:
    if url.rstrip("/") != ALPACA_PAPER_URL:
        raise NotPaperError(f"Refusing broker URL that is not the Alpaca paper endpoint")


class AlpacaPaper:
    def __init__(self, key: str | None = None, secret: str | None = None, base_url: str | None = None,
                 transport: httpx.BaseTransport | None = None):
        s = settings()
        self.base_url = (base_url or s.alpaca_base_url).rstrip("/")
        assert_paper_url(self.base_url)
        key, secret = key or s.alpaca_key, secret or s.alpaca_secret
        if not key or not secret:
            raise BrokerError("Alpaca paper keys are not configured")
        headers = {"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": secret}
        self._http = httpx.Client(base_url=self.base_url, headers=headers, timeout=20, transport=transport)
        self._data = httpx.Client(base_url=ALPACA_DATA_URL, headers=headers, timeout=20, transport=transport)
        self._account_checked = False

    # -- plumbing ------------------------------------------------------------------------
    def _req(self, client: httpx.Client, method: str, path: str, **kw) -> Any:
        assert_paper_url(self.base_url)  # G1: on every call
        last = None
        for attempt in range(3):
            try:
                r = client.request(method, path, **kw)
            except httpx.HTTPError as e:
                last = e
                _time.sleep(1 + attempt)
                continue
            if r.status_code == 429 or r.status_code >= 500:
                last = BrokerError(f"{method} {path} -> {r.status_code}")
                _time.sleep(1 + attempt)
                continue
            if r.status_code >= 400:
                raise BrokerError(f"{method} {path} -> {r.status_code}: {r.text[:300]}")
            return r.json() if r.content else None
        raise BrokerError(str(last))

    def get(self, path, **params):
        if not self._account_checked and path != "/v2/account":
            self.verify_paper_account()
        return self._req(self._http, "GET", path, params=params or None)

    # -- account safety ------------------------------------------------------------------
    def verify_paper_account(self) -> dict:
        acct = self._req(self._http, "GET", "/v2/account")
        if not str(acct.get("account_number", "")).startswith("PA"):
            raise NotPaperError("Account is not a paper account")
        self._account_checked = True
        return acct

    # -- trading API ---------------------------------------------------------------------
    def account(self) -> dict:
        return self.verify_paper_account()  # always live, never cached (G5)

    def positions(self) -> list[dict]:
        return self.get("/v2/positions")

    def orders(self, status: str = "all", after: datetime | None = None, limit: int = 500) -> list[dict]:
        p = {"status": status, "limit": limit, "direction": "desc", "nested": "true"}
        if after:
            p["after"] = after.isoformat()
        return self.get("/v2/orders", **p)

    def order(self, order_id: str) -> dict:
        return self.get(f"/v2/orders/{order_id}")

    def order_by_client_id(self, client_order_id: str) -> dict | None:
        try:
            return self.get("/v2/orders:by_client_order_id", client_order_id=client_order_id)
        except BrokerError as e:
            if "404" in str(e):
                return None
            raise

    def submit_order(self, **body) -> dict:
        if not self._account_checked:
            self.verify_paper_account()
        body = {k: v for k, v in body.items() if v is not None}
        # G8: never short, never options/crypto. Sells are only allowed against held qty (checked by caller).
        if body.get("side") not in ("buy", "sell"):
            raise BrokerError("bad side")
        if settings().dry_run:
            return {"id": f"dry-{body.get('client_order_id')}", "status": "dry_run", **body}
        try:
            return self._req(self._http, "POST", "/v2/orders", json=body)
        except BrokerError as e:
            # G18: a duplicate client_order_id means we already placed it — return the existing one.
            if "client_order_id must be unique" in str(e) and body.get("client_order_id"):
                existing = self.order_by_client_id(body["client_order_id"])
                if existing:
                    return existing
            raise

    def cancel_order(self, order_id: str) -> None:
        try:
            self._req(self._http, "DELETE", f"/v2/orders/{order_id}")
        except BrokerError as e:
            if "404" not in str(e) and "422" not in str(e):
                raise

    def portfolio_history(self, period: str = "1M", timeframe: str = "1H") -> dict:
        return self.get("/v2/account/portfolio/history", period=period, timeframe=timeframe, extended_hours="false")

    def clock(self) -> dict:
        return self.get("/v2/clock")

    def calendar(self, start: date, end: date) -> list[dict]:
        return self.get("/v2/calendar", start=start.isoformat(), end=end.isoformat())

    def asset(self, symbol: str) -> dict | None:
        try:
            return self.get(f"/v2/assets/{symbol}")
        except BrokerError:
            return None

    # -- market data ---------------------------------------------------------------------
    def snapshot(self, symbol: str) -> dict | None:
        try:
            return self._req(self._data, "GET", f"/v2/stocks/{symbol}/snapshot", params={"feed": "iex"})
        except BrokerError:
            return None

    def daily_bars(self, symbol: str, days: int = 30) -> list[dict]:
        end = datetime.now(timezone.utc) - timedelta(minutes=20)  # free plan: SIP older than 15 min
        start = end - timedelta(days=days * 2)
        try:
            r = self._req(self._data, "GET", f"/v2/stocks/{symbol}/bars", params={
                "timeframe": "1Day", "start": start.isoformat(), "end": end.isoformat(),
                "feed": "sip", "limit": 1000, "adjustment": "raw"})
            return (r or {}).get("bars") or []
        except BrokerError:
            return []

    def minute_bar_at(self, symbol: str, t: datetime) -> dict | None:
        try:
            r = self._req(self._data, "GET", f"/v2/stocks/{symbol}/bars", params={
                "timeframe": "1Min", "start": (t - timedelta(minutes=30)).isoformat(),
                "end": min(t + timedelta(minutes=1), datetime.now(timezone.utc) - timedelta(minutes=16)).isoformat(),
                "feed": "sip", "limit": 100})
            bars = (r or {}).get("bars") or []
            return bars[-1] if bars else None
        except BrokerError:
            return None

    def news(self, start: datetime, limit: int = 50, page_token: str | None = None) -> dict:
        p = {"start": start.isoformat(), "limit": limit, "include_content": "true", "sort": "desc"}
        if page_token:
            p["page_token"] = page_token
        return self._req(self._data, "GET", "/v1beta1/news", params=p)
