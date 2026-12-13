"""News and filings sources. Each returns normalised items:
{id, source_key, url, published_at (aware UTC), title, text, tickers}
Every source fails safe (G19): errors are logged and the source is skipped."""
from __future__ import annotations

import hashlib
import re
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

import feedparser
import httpx
from bs4 import BeautifulSoup

from ..config import settings
from ..db import kv_get, kv_set, log_event

BROWSER_UA = "Mozilla/5.0 (compatible; AnchorlinePilot/1.0; research bot)"

# GlobeNewswire answers 403 to automated readers, so it is not used (we respect site blocks).
WIRE_FEEDS = {
    "prnewswire": "https://www.prnewswire.com/rss/news-releases-list.rss",
    "prnewswire ": "https://www.prnewswire.com/rss/financial-services-latest-news/earnings-list.rss",
    "businesswire": "https://feed.businesswire.com/rss/home/?rss=G1QFDERJXkJeGVtRWA==",
}
GENERAL_FEEDS = [
    "https://www.cnbc.com/id/100003114/device/rss/rss.html",
    "https://feeds.content.dowjones.io/public/rss/mw_topstories",
]
MACRO_FEEDS = [
    "https://www.federalreserve.gov/feeds/press_all.xml",
    "https://www.bls.gov/feed/bls_latest.rss",
    "https://apps.bea.gov/rss/rss.xml",
]
EDGAR_8K = "https://www.sec.gov/cgi-bin/browse-edgar?action=getcurrent&type=8-K&company=&dateb=&owner=include&start=0&count=100&output=atom"

EXCH_TICKER = re.compile(r"\((?:NYSE|NASDAQ|Nasdaq|NasdaqGS|NasdaqGM|NasdaqCM|NYSE American|NYSE MKT|NYSE Arca|Cboe BZX)\s*:\s*([A-Z]{1,5}(?:\.[A-Z])?)\)")


def item_id(url: str) -> str:
    return hashlib.sha256(url.encode()).hexdigest()[:40]


def html_text(html: str, limit: int | None = None) -> str:
    """Visible text only: drops scripts, styles and hidden elements (G22/G23)."""
    soup = BeautifulSoup(html or "", "html.parser")
    for tag in soup(["script", "style", "noscript", "template", "head"]):
        tag.decompose()
    for tag in soup.select('[hidden], [style*="display:none"], [style*="display: none"], [style*="visibility:hidden"], '
                           '[style*="visibility: hidden"], [style*="font-size:0"], [style*="font-size: 0"], [aria-hidden="true"]'):
        tag.decompose()
    text = re.sub(r"\s+", " ", soup.get_text(" ")).strip()
    return text[:limit] if limit else text


def _dt(entry) -> datetime | None:
    for k in ("published", "updated"):
        v = entry.get(k)
        if v:
            try:
                d = parsedate_to_datetime(v)
            except (TypeError, ValueError):
                try:
                    d = datetime.fromisoformat(v.replace("Z", "+00:00"))
                except ValueError:
                    continue
            return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    return None


def _get(url: str, ua: str = BROWSER_UA, timeout: float = 15) -> httpx.Response:
    return httpx.get(url, headers={"User-Agent": ua, "Accept": "*/*"}, timeout=timeout, follow_redirects=True)


def _rss(source_key: str, url: str, since: datetime, ua: str = BROWSER_UA) -> list[dict]:
    r = _get(url, ua)
    r.raise_for_status()
    feed = feedparser.parse(r.content)
    out = []
    for e in feed.entries:
        pub = _dt(e)
        link = e.get("link")
        if not link or not pub or pub < since:
            continue
        summary = html_text(e.get("summary", "") or "")
        title = e.get("title", "")
        tickers = sorted(set(EXCH_TICKER.findall(f"{title} {summary}")))
        # GlobeNewswire / others sometimes tag tickers in categories, e.g. "NASDAQ:ABCD"
        for t in e.get("tags", []) or []:
            m = re.match(r"(?:NYSE|NASDAQ|Nasdaq)[: ]+([A-Z]{1,5})$", (t.get("term") or "").strip())
            if m:
                tickers.append(m.group(1))
        out.append({"id": item_id(link), "source_key": source_key, "url": link, "published_at": pub,
                    "title": title, "text": summary, "tickers": sorted(set(tickers))})
    return out


def fetch_wires(since: datetime) -> list[dict]:
    out = []
    for key, url in WIRE_FEEDS.items():
        try:
            out += _rss(key.strip(), url, since)
        except Exception as e:
            log_event("error", f"Source {key} failed: {type(e).__name__}", level="warn")
    return out


def fetch_general(since: datetime) -> list[dict]:
    out = []
    for url in GENERAL_FEEDS:
        try:
            out += _rss("general_rss", url, since)
        except Exception as e:
            log_event("error", f"General feed failed ({url.split('/')[2]}): {type(e).__name__}", level="warn")
    return out


def fetch_macro(since: datetime) -> list[dict]:
    out = []
    for url in MACRO_FEEDS:
        try:
            out += _rss("macro", url, since, ua=settings().sec_user_agent)
        except Exception as e:
            log_event("error", f"Macro feed failed ({url.split('/')[2]}): {type(e).__name__}", level="warn")
    return out


def sec_ticker_map() -> dict[str, str]:
    """CIK (int as str) -> ticker. Cached for a day."""
    cached = kv_get("sec_tickers")
    if cached and cached.get("at", "") >= (datetime.now(timezone.utc) - timedelta(days=1)).isoformat():
        return cached["map"]
    r = _get("https://www.sec.gov/files/company_tickers.json", settings().sec_user_agent)
    r.raise_for_status()
    m: dict[str, str] = {}
    for v in r.json().values():  # file is ordered by size; first ticker per CIK is the primary listing
        m.setdefault(str(v["cik_str"]), v["ticker"].replace("-", "."))
    kv_set("sec_tickers", {"at": datetime.now(timezone.utc).isoformat(), "map": m})
    return m


def fetch_edgar(since: datetime) -> list[dict]:
    try:
        r = _get(EDGAR_8K, settings().sec_user_agent)
        r.raise_for_status()
        cikmap = sec_ticker_map()
    except Exception as e:
        log_event("error", f"Source sec_edgar failed: {type(e).__name__}", level="warn")
        return []
    feed = feedparser.parse(r.content)
    out = []
    for e in feed.entries:
        pub = _dt(e)
        link = e.get("link")
        if not link or not pub or pub < since:
            continue
        m = re.search(r"\((\d{6,10})\)", e.get("title", ""))
        cik = str(int(m.group(1))) if m else None
        ticker = cikmap.get(cik) if cik else None
        if not ticker:
            continue
        summary = html_text(e.get("summary", ""))
        out.append({"id": item_id(link), "source_key": "sec_edgar", "url": link, "published_at": pub,
                    "title": e.get("title", ""), "text": summary, "tickers": [ticker]})
    return out


def fetch_alpaca(broker, since: datetime) -> list[dict]:
    out, token = [], None
    try:
        for _ in range(5):
            r = broker.news(since, limit=50, page_token=token)
            for n in r.get("news", []):
                url = n.get("url")
                if not url:
                    continue
                pub = datetime.fromisoformat(n["created_at"].replace("Z", "+00:00"))
                text = html_text(n.get("content") or "") or n.get("summary") or ""
                out.append({"id": item_id(url), "source_key": "alpaca_news", "url": url, "published_at": pub,
                            "title": n.get("headline", ""), "text": f"{n.get('summary') or ''} {text}".strip(),
                            "tickers": [s for s in n.get("symbols", []) if re.fullmatch(r"[A-Z]{1,5}(\.[A-Z])?", s)]})
            token = r.get("next_page_token")
            if not token:
                break
    except Exception as e:
        log_event("error", f"Source alpaca_news failed: {type(e).__name__}", level="warn")
    return out


def fetch_article(url: str, source_key: str) -> tuple[int | None, str]:
    """For grounding (G9): returns (HTTP status, visible text). SEC index pages are followed to the main document."""
    ua = settings().sec_user_agent if "sec.gov" in url else BROWSER_UA
    try:
        r = _get(url, ua)
    except Exception:
        return None, ""
    if r.status_code != 200:
        return r.status_code, ""
    text = html_text(r.text)
    if source_key == "sec_edgar":
        soup = BeautifulSoup(r.text, "html.parser")
        for a in soup.select("table.tableFile a[href]"):
            href = a["href"]
            if href.lower().endswith((".htm", ".html")) and "/Archives/" in href:
                href = href.replace("/ix?doc=", "")
                try:
                    d = _get("https://www.sec.gov" + href, ua)
                    if d.status_code == 200:
                        text = text[:1500] + " " + html_text(d.text)
                except Exception:
                    pass
                break
    return 200, text
