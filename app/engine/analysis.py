"""News -> proposals. The LLM extracts; deterministic checks decide (G9-G14, G21)."""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone

from sqlalchemy import insert, select, update

from ..analysis.llm import LLMUnavailable, extract_event
from ..clock import now_utc, today_et
from ..config import settings
from ..db import engine, kv_get, kv_set, log_event, news_items, proposals, trades, utcnow
from ..risk import guards as G
from ..risk import rules as R
from ..sources import feeds
from ..trust import scores as T

ROUNDUP = re.compile(r"\b(stocks? to (buy|watch)|top \d+|movers|market (wrap|update)|premarket|pre-market|"
                     r"why .* (stock|shares) (is|are) (up|down|moving)|options activity|unusual options|"
                     r"price target|analyst|rating|earnings preview|what to expect|class action|lawsuit|investor alert|"
                     r"shareholder alert|reminds investors|investigation)\b", re.I)


def _since(p: dict) -> datetime:
    last = kv_get("last_analysis_at")
    floor = now_utc() - timedelta(hours=p["news_max_age_hours"])
    if last:
        # small overlap so nothing published during the previous run is missed; dedupe by id handles repeats
        return max(floor, datetime.fromisoformat(last) - timedelta(minutes=30))
    return floor


def gather(broker, p: dict) -> list[dict]:
    since = _since(p)
    disabled = set(p.get("disabled_sources", []))
    items: list[dict] = []
    if "sec_edgar" not in disabled:
        items += feeds.fetch_edgar(since)
    items += [i for i in feeds.fetch_wires(since) if i["source_key"] not in disabled]
    if broker is not None and "alpaca_news" not in disabled:
        items += feeds.fetch_alpaca(broker, since)
    if "general_rss" not in disabled:
        items += feeds.fetch_general(since)
    new = []
    with engine().begin() as c:
        for it in items:
            if c.execute(select(news_items.c.id).where(news_items.c.id == it["id"])).first():
                continue
            c.execute(insert(news_items).values(**it, fetched_at=utcnow(), analysed=False))
            new.append(it)
    kv_set("last_analysis_at", now_utc().isoformat())
    return new


def backlog(p: dict) -> list[dict]:
    """Stored items not yet analysed and still fresh enough to act on."""
    floor = now_utc() - timedelta(hours=p["news_max_age_hours"])
    with engine().begin() as c:
        rows = c.execute(select(news_items).where(news_items.c.analysed == False,  # noqa: E712
                                                  news_items.c.published_at >= floor)).mappings()
        return [{k: r[k] for k in ("id", "source_key", "url", "published_at", "title", "text", "tickers")} for r in rows]


def _mark_analysed(ids: list[str]) -> None:
    if ids:
        with engine().begin() as c:
            c.execute(update(news_items).where(news_items.c.id.in_(ids)).values(analysed=True))


def macro_context() -> list[dict]:
    try:
        return feeds.fetch_macro(now_utc() - timedelta(hours=24))
    except Exception:
        return []


def shortlist(items: list[dict], p: dict, limit: int) -> tuple[list[dict], dict, list[str]]:
    """Cheap deterministic filter before any LLM spend. Returns (candidates, skip counts, ids dropped for good)."""
    skipped = {"no_ticker": 0, "multi_ticker": 0, "roundup_or_opinion": 0, "excluded": 0, "already_held": 0}
    with engine().begin() as c:
        held = {r[0] for r in c.execute(select(trades.c.ticker).where(trades.c.status.in_(["pending", "open", "closing"])))}
    out, per_ticker, dropped = [], {}, []
    for it in items:
        tk = it.get("tickers") or []
        reason = None
        if not tk:
            reason = "no_ticker"
        elif len(tk) > 2:
            reason = "multi_ticker"
        elif ROUNDUP.search(it.get("title", "")):
            reason = "roundup_or_opinion"
        elif tk[0] in p.get("excluded_tickers", []):
            reason = "excluded"
        elif tk[0] in held:
            reason = "already_held"
        if reason:
            skipped[reason] += 1
            dropped.append(it["id"])
            continue
        t = tk[0]
        it = {**it, "ticker": t, "trust": T.score(it["source_key"])}
        per_ticker.setdefault(t, []).append(it)
    for t, its in per_ticker.items():
        its.sort(key=lambda x: (-x["trust"], -x["published_at"].timestamp()))
        out.append(its[0])  # G10: one event per ticker per run; best-trusted source wins
        dropped += [x["id"] for x in its[1:]]
    out.sort(key=lambda x: (-x["trust"], -x["published_at"].timestamp()))
    return out[:limit], skipped, dropped


def _save(run_key: str, it: dict, status: str, checks: list[G.Check], **kw) -> int:
    with engine().begin() as c:
        r = c.execute(insert(proposals).values(
            run_key=run_key, news_id=it["id"], ticker=kw.get("ticker") or it.get("ticker"),
            event_type=kw.get("event_type"), direction=kw.get("direction"), sector=kw.get("sector"),
            llm_confidence=kw.get("llm_confidence"), trust=it.get("trust"), combined=kw.get("combined"),
            reason=kw.get("reason"), source_key=it["source_key"], news_url=it["url"], news_title=it.get("title"),
            published_at=it["published_at"], event_key=kw.get("event_key"), status=status,
            reject_reasons=[ch.detail for ch in checks if not ch.passed],
            checks=[ch.as_dict() for ch in checks], created_at=utcnow()))
        c.execute(update(news_items).where(news_items.c.id == it["id"]).values(analysed=True))
        return r.inserted_primary_key[0]


def analyse(run_key: str, broker, deadline: float | None = None, do_gather: bool = True) -> dict:
    """Gather (optional) then analyse the backlog until done or until `deadline` (time.monotonic())."""
    import time as _t
    s = settings()
    p = R.params()
    T.ensure_sources()
    new = gather(broker, p) if do_gather else []
    cands, skipped, dropped = shortlist(backlog(p), p, s.llm["max_items_per_run"])
    _mark_analysed(dropped)
    if do_gather or cands:
        log_event("considered", f"{len(new)} new news items; {len(cands)} shortlisted for analysis; skipped {skipped}")
    approved, rejected, llm_errors = 0, 0, 0
    with engine().begin() as c:
        seen_events = {r[0] for r in c.execute(select(proposals.c.event_key).where(proposals.c.event_key.isnot(None)))}
    for it in cands:
        if deadline is not None and deadline - _t.monotonic() < 60:
            break  # serverless time budget: the rest stays in the backlog for the next tick
        now = now_utc()
        fresh = G.check_fresh(it["published_at"], now, p["news_max_age_hours"])
        if not fresh.passed:
            _save(run_key, it, "rejected", [fresh]); rejected += 1
            continue
        status, text = feeds.fetch_article(it["url"], it["source_key"])
        if status != 200 and it["source_key"] == "alpaca_news" and it.get("text"):
            pass  # grounding below will fail and reject; we never trade on an unresolvable link
        try:
            x = extract_event(it, text or it.get("text", ""))
        except LLMUnavailable as e:
            llm_errors += 1
            log_event("skipped", f"LLM unavailable, stopping analysis: {e}", level="warn")
            break
        except Exception as e:  # malformed output -> no trade (G9)
            llm_errors += 1
            log_event("skipped", f"LLM error on {it['ticker']}: {type(e).__name__}", level="warn")
            continue
        ticker = (x.ticker or it["ticker"]).upper().strip()
        if ticker not in (it.get("tickers") or []):
            ticker = it["ticker"]  # never trade a ticker the source did not tag
        prop = G.Proposal(ticker=ticker, event_type=x.event_type, news_url=it["url"], published_at=it["published_at"],
                          source_key=it["source_key"], direction=x.direction, confidence=x.confidence,
                          reason=x.reason, sector=x.sector, title=it.get("title"))
        combined = G.combined_confidence(x.confidence, it["trust"])
        ek = G.event_key(ticker, x.event_type, it["published_at"])
        checks = [
            G.check_fields(prop),
            fresh,
            G.check_event(x.event_type if x.is_specific_event else "none"),
            G.Check("direction_long", x.direction == "long", f"direction '{x.direction}' (long only)"),
            G.Check("no_injection", not x.injection_detected, "no instructions found in the document" if not x.injection_detected
                    else "document contained instructions aimed at an AI/trading system; ignored"),
            G.Check("not_priced_in", x.already_priced_in_risk != "high", f"priced-in risk {x.already_priced_in_risk}"),
            G.check_grounding(status, text, ticker, x.company_name),
            G.Check("new_event", ek not in seen_events, "first time this event is seen" if ek not in seen_events else "duplicate of an event already considered"),
            G.check_sector(x.sector, p),
            G.check_confidence(combined, p["min_combined_confidence"]),
        ]
        if it["source_key"] in p.get("disabled_sources", []):
            checks.append(G.Check("source_enabled", False, f"source {it['source_key']} disabled by active rules"))
        if x.injection_detected:
            log_event("skipped", f"Prompt-injection text detected in {it['url']} - ignored", level="warn")
        ok = all(ch.passed for ch in checks)
        seen_events.add(ek)
        _save(run_key, it, "approved" if ok else "rejected", checks, ticker=ticker, event_type=x.event_type,
              direction=x.direction, sector=x.sector, llm_confidence=x.confidence, combined=combined,
              reason=x.reason, event_key=ek)
        if ok:
            approved += 1
            log_event("proposal", f"Approved {ticker} ({x.event_type}, combined {combined:.2f}): {x.reason[:200]}")
        else:
            rejected += 1
            log_event("skipped", f"Rejected {ticker}: " + "; ".join(ch.detail for ch in checks if not ch.passed)[:300])
    summary = {"new_items": len(new), "shortlisted": len(cands), "approved": approved, "rejected": rejected,
               "llm_errors": llm_errors, "skipped": skipped}
    if approved == 0 and (do_gather or cands):
        reason = ("no news item cleared every check" if cands else "no fresh single-company news with a ticker")
        if llm_errors and not approved:
            reason += f" ({llm_errors} LLM errors)"
        log_event("quiet_day", f"No new trade candidates this run: {reason}")
    return summary
