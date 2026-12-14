"""All trading guardrails as pure functions (G4-G17). The LLM proposes; this code disposes.
Every function returns plain data so it can be unit-tested without network or database."""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from urllib.parse import urlparse

SPECIFIC_EVENTS = {"earnings", "guidance", "filing_8k", "deal", "regulatory", "contract", "management",
                   "product", "buyback", "dividend", "insider_buy"}
VALID_DIRECTIONS = {"long"}  # G8: no shorting


@dataclass
class Check:
    name: str
    passed: bool
    detail: str

    def as_dict(self) -> dict:
        return {"name": self.name, "passed": self.passed, "detail": self.detail}


@dataclass
class Proposal:
    ticker: str | None
    event_type: str | None
    news_url: str | None
    published_at: datetime | None
    source_key: str | None
    direction: str | None
    confidence: float | None
    reason: str | None
    sector: str | None = None
    title: str | None = None


@dataclass
class Book:
    """Live account state from Alpaca (never cached between orders, G5)."""
    equity: float
    cash: float
    last_equity: float
    positions: dict[str, float] = field(default_factory=dict)      # ticker -> market value
    pending_buys: dict[str, float] = field(default_factory=dict)   # ticker -> notional of open buy orders

    @property
    def long_value(self) -> float:
        return sum(max(v, 0) for v in self.positions.values())

    @property
    def pending_total(self) -> float:
        return sum(self.pending_buys.values())


@dataclass
class Market:
    price: float | None            # latest trade / ask
    ref_price: float | None        # price at (or just before) the news time
    avg_dollar_volume: float | None
    tradable: bool
    status: str = "active"         # Alpaca asset status
    asset_class: str = "us_equity"
    exchange: str = ""
    halted: bool = False


# --- G9: proposal must carry a full, checkable reason --------------------------------------

def check_fields(p: Proposal) -> Check:
    missing = [n for n in ("ticker", "event_type", "news_url", "published_at", "source_key", "direction",
                           "confidence", "reason") if getattr(p, n) in (None, "")]
    if p.reason is not None and len(p.reason.strip()) < 20:
        missing.append("reason(too short)")
    if p.news_url:
        u = urlparse(p.news_url)
        if u.scheme not in ("http", "https") or not u.netloc:
            missing.append("news_url(invalid)")
    if p.ticker and not re.fullmatch(r"[A-Z]{1,5}(\.[A-Z])?", p.ticker):
        missing.append("ticker(invalid)")
    if p.confidence is not None and not (0.0 <= p.confidence <= 1.0):
        missing.append("confidence(out of range)")
    return Check("complete_reason", not missing, "all fields present" if not missing else f"missing/invalid: {', '.join(missing)}")


def check_grounding(url_status: int | None, text: str | None, ticker: str, company: str | None) -> Check:
    """G9: URL resolves (HTTP 200) and the ticker or company is mentioned in the fetched text."""
    if url_status != 200:
        return Check("news_url_resolves", False, f"news URL returned {url_status}")
    t = (text or "")
    hay = t.lower()
    names = [ticker.lower()]
    if company:
        core = re.sub(r"\b(inc|corp|corporation|co|ltd|plc|holdings|group|company|the)\b\.?", "", company.lower())
        core = re.sub(r"[^a-z0-9 &\-]", " ", core).strip()
        if len(core) >= 3:
            names.append(core.split()[0] if len(core.split()[0]) >= 4 else core)
    found = any(re.search(rf"(?<![a-z0-9]){re.escape(n)}(?![a-z0-9])", hay) for n in names if n)
    return Check("ticker_in_article", found, "ticker/company found in article" if found else "ticker/company not found in article text")


# --- G10: specific and fresh --------------------------------------------------------------

def check_event(event_type: str | None) -> Check:
    ok = event_type in SPECIFIC_EVENTS
    return Check("specific_event", ok, f"event type '{event_type}'" + ("" if ok else " is not a concrete event"))


def check_fresh(published_at: datetime | None, now: datetime, max_age_hours: float,
                last_run: datetime | None = None) -> Check:
    if published_at is None:
        return Check("fresh", False, "no publish time")
    if published_at.tzinfo is None:
        published_at = published_at.replace(tzinfo=timezone.utc)
    age_h = (now - published_at).total_seconds() / 3600
    if age_h < -0.1:
        return Check("fresh", False, "publish time is in the future")
    if age_h > max_age_hours:
        return Check("fresh", False, f"news is {age_h:.1f}h old (max {max_age_hours}h)")
    return Check("fresh", True, f"published {age_h:.1f}h ago")


def event_key(ticker: str, event_type: str, published_at: datetime) -> str:
    """Dedupe key: same ticker + event type within the same ET-ish day counts as one event."""
    return f"{ticker}:{event_type}:{published_at.astimezone(timezone.utc).date().isoformat()}"


# --- G11/G12: confidence and sizing --------------------------------------------------------

def combined_confidence(llm_conf: float, trust: float) -> float:
    return round(max(0.0, min(1.0, llm_conf)) * max(0.0, min(1.0, trust)), 4)


def check_confidence(combined: float, threshold: float) -> Check:
    ok = combined >= threshold
    return Check("confidence", ok, f"combined {combined:.2f} {'>=' if ok else '<'} threshold {threshold:.2f}")


def target_pct(combined: float, rules: dict) -> float:
    """Linear from min_entry_position_pct at threshold to entry_position_pct at combined>=0.85. Never above the cap."""
    thr = rules["min_combined_confidence"]
    lo, hi = rules["min_entry_position_pct"], min(rules["entry_position_pct"], rules["max_position_pct"])
    if combined < thr:
        return 0.0
    x = 1.0 if combined >= 0.85 else (combined - thr) / max(0.85 - thr, 1e-6)
    return round(lo + (hi - lo) * x, 3)


def headroom_notional(book: Book, ticker: str, rules: dict) -> tuple[float, list[Check]]:
    """Max new buy notional allowed by G4 (per stock), G5 (cash floor) and G6 (gross exposure)."""
    eq = book.equity
    existing = book.positions.get(ticker, 0.0) + book.pending_buys.get(ticker, 0.0)
    per_stock = min(rules["entry_position_pct"], rules["max_position_pct"]) / 100 * eq - existing
    cash_room = book.cash - book.pending_total - rules["cash_floor_pct"] / 100 * eq
    exposure_room = rules["max_gross_exposure_pct"] / 100 * eq - book.long_value - book.pending_total
    checks = [
        Check("per_stock_cap", per_stock > 0, f"{ticker} room ${per_stock:,.0f} under {rules['entry_position_pct']}% entry cap (hard cap {rules['max_position_pct']}%)"),
        Check("cash_floor", cash_room > 0, f"cash room ${cash_room:,.0f} above {rules['cash_floor_pct']}% floor"),
        Check("gross_exposure", exposure_room > 0, f"exposure room ${exposure_room:,.0f} under {rules['max_gross_exposure_pct']}% cap"),
    ]
    return max(0.0, min(per_stock, cash_room, exposure_room)), checks


def size_order(book: Book, ticker: str, combined: float, limit_price: float, rules: dict) -> tuple[int, list[Check]]:
    """Whole shares. Returns (qty, checks); qty 0 means no trade."""
    want = target_pct(combined, rules) / 100 * book.equity
    room, checks = headroom_notional(book, ticker, rules)
    notional = min(want, room)
    # Owner's trading budget (0 = none): total money in positions + open buy orders may never exceed it.
    cap = float(rules.get("max_invested_usd") or 0)
    budget_left = max(cap - book.long_value - book.pending_total, 0.0) if cap > 0 else None
    if cap > 0:
        notional = min(notional, budget_left)
    qty = int(math.floor(notional / limit_price)) if limit_price and limit_price > 0 else 0
    # The usual minimum size does not apply under a budget (a $100 test is deliberately tiny).
    min_notional = 0 if cap > 0 else rules["min_entry_position_pct"] / 100 * book.equity * 0.5
    ok = qty > 0 and qty * limit_price >= min_notional
    if cap > 0:
        checks.append(Check("trading_budget", qty > 0 and qty * limit_price <= budget_left,
                            f"budget ${cap:,.0f} total, ${budget_left:,.2f} left" +
                            (f"; this order ${qty * limit_price:,.2f}" if qty else f"; 1 share costs ${limit_price:,.2f}, more than is left")))
    checks.append(Check("position_size", ok, f"{qty} sh x ${limit_price:.2f} = ${qty * limit_price:,.0f} "
                                              f"({qty * limit_price / book.equity * 100:.2f}% of equity)"))
    return (qty if ok else 0), checks


def post_trade_ok(book: Book, ticker: str, qty: int, price: float, rules: dict) -> Check:
    """Re-verify the final order against every hard limit (belt and braces)."""
    n = qty * price
    eq = book.equity
    w = (book.positions.get(ticker, 0) + book.pending_buys.get(ticker, 0) + n) / eq * 100
    cash_after = book.cash - book.pending_total - n
    expo = (book.long_value + book.pending_total + n) / eq * 100
    cap = float(rules.get("max_invested_usd") or 0)
    invested_after = book.long_value + book.pending_total + n
    ok = w <= rules["max_position_pct"] and cash_after >= rules["cash_floor_pct"] / 100 * eq and cash_after > 0 \
        and expo <= rules["max_gross_exposure_pct"] and (cap <= 0 or invested_after <= cap + 1e-6)
    return Check("post_trade_limits", ok, f"weight {w:.2f}%, cash after ${cash_after:,.0f}, exposure {expo:.1f}%")


# --- G7: stops and drawdown ----------------------------------------------------------------

def stop_price(entry: float, stop_loss_pct: float) -> float:
    if stop_loss_pct <= 0:
        raise ValueError("stop-loss cannot be removed")
    return round(entry * (1 - stop_loss_pct / 100), 2)


def check_drawdown(book: Book, limit_pct: float) -> Check:
    if not book.last_equity:
        return Check("daily_drawdown", True, "no prior close")
    dd = (book.equity - book.last_equity) / book.last_equity * 100
    ok = dd > -limit_pct
    return Check("daily_drawdown", ok, f"day change {dd:+.2f}% (halt at -{limit_pct}%)")


# --- G8: liquidity and quality -------------------------------------------------------------

def check_quality(m: Market, rules: dict) -> Check:
    problems = []
    if not m.tradable or m.status != "active":
        problems.append("not tradable on Alpaca")
    if m.asset_class != "us_equity":
        problems.append("not a US equity")
    if m.exchange and m.exchange.upper() in ("OTC",):
        problems.append("OTC listing")
    if m.halted:
        problems.append("halted")
    if m.price is None or m.price < rules["min_price"]:
        problems.append(f"price {m.price} below ${rules['min_price']}")
    if m.avg_dollar_volume is None or m.avg_dollar_volume < rules["min_avg_dollar_volume"]:
        problems.append(f"avg $ volume {m.avg_dollar_volume or 0:,.0f} below {rules['min_avg_dollar_volume']:,.0f}")
    return Check("liquidity_quality", not problems, "liquid, tradable US equity" if not problems else "; ".join(problems))


# --- G13: anti-chasing ---------------------------------------------------------------------

def check_not_chasing(ref_price: float | None, price: float | None, max_move_pct: float) -> Check:
    if not ref_price or not price:
        return Check("anti_chase", False, "no reference price at news time")
    move = (price / ref_price - 1) * 100
    ok = move <= max_move_pct
    return Check("anti_chase", ok, f"moved {move:+.2f}% since news (max +{max_move_pct}%)")


# --- G14: one position per ticker, cooldown -----------------------------------------------

def check_ticker_free(ticker: str, open_tickers: set[str], stopped_out: dict[str, date], today: date,
                      cooldown_days: int, excluded: list[str]) -> Check:
    if ticker in {t.upper() for t in excluded}:
        return Check("ticker_allowed", False, f"{ticker} excluded by active rules")
    if ticker in open_tickers:
        return Check("ticker_allowed", False, f"already hold or pending {ticker}")
    last = stopped_out.get(ticker)
    if last and (today - last).days < cooldown_days:
        return Check("ticker_allowed", False, f"{ticker} stopped out on {last}, cooling down")
    return Check("ticker_allowed", True, "no open position, no cooldown")


def check_sector(sector: str | None, rules: dict) -> Check:
    s = (sector or "other").lower()
    if s in [x.lower() for x in rules.get("excluded_sectors", [])]:
        return Check("sector_allowed", False, f"sector {s} excluded by active rules")
    allowed = [x.lower() for x in rules.get("allowed_sectors", [])]
    if allowed and s not in allowed:
        return Check("sector_allowed", False, f"sector {s} not in allowed list")
    return Check("sector_allowed", True, f"sector {s}")


# --- G15/G16/G17: holding period, window and hours -----------------------------------------

def check_window(today: date, deadline: date | None, pilot_end: date, now_et_hhmm: str, rules: dict) -> Check:
    if today > pilot_end:
        return Check("window", False, "pilot has ended")
    if deadline is None:
        return Check("window", False, "cannot compute exit deadline")
    if now_et_hhmm < rules["no_entries_before_et"] or now_et_hhmm > rules["no_entries_after_et"]:
        return Check("window", False, f"outside entry hours {rules['no_entries_before_et']}-{rules['no_entries_after_et']} ET")
    return Check("window", True, f"must exit by close of {deadline.isoformat()}")


def must_exit(today: date, deadline: date, now_hhmm: str, exit_hhmm: str) -> bool:
    return today > deadline or (today == deadline and now_hhmm >= exit_hhmm)


def positions_to_trim(book: Book, max_pct: float) -> dict[str, float]:
    """G4: notional to sell per ticker so nothing exceeds the hard cap (trim to 1pt under)."""
    out = {}
    for t, mv in book.positions.items():
        if book.equity > 0 and mv / book.equity * 100 > max_pct:
            out[t] = mv - (max_pct - 1) / 100 * book.equity
    return out


def marketable_limit(ask: float | None, last: float | None, side: str, slippage_pct: float = 0.3) -> float | None:
    """G17: limit orders that cross the spread a little, never blind market orders."""
    base = ask if (side == "buy" and ask) else last
    if not base:
        return None
    f = 1 + slippage_pct / 100 if side == "buy" else 1 - slippage_pct / 100
    return round(base * f, 2)
