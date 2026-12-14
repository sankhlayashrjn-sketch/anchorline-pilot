"""Unit tests for every guardrail in app/risk (G4-G17)."""
from datetime import date, datetime, timedelta, timezone

import pytest

from app.broker.calendar import exit_deadline, nth_trading_day, trading_days_held, weekday_fallback_days
from app.config import settings
from app.risk import guards as G

R = dict(settings().default_rules)
NOW = datetime(2026, 12, 14, 15, 0, tzinfo=timezone.utc)


def prop(**kw):
    base = dict(ticker="NVDA", event_type="contract", news_url="https://www.sec.gov/x", published_at=NOW - timedelta(hours=2),
                source_key="sec_edgar", direction="long", confidence=0.8, reason="NVIDIA disclosed a large multi-year supply contract in an 8-K.")
    base.update(kw)
    return G.Proposal(**base)


# --- G9 ---
def test_complete_proposal_passes():
    assert G.check_fields(prop()).passed


@pytest.mark.parametrize("field,value", [("ticker", None), ("event_type", ""), ("news_url", None), ("published_at", None),
                                         ("source_key", None), ("direction", None), ("confidence", None), ("reason", None)])
def test_missing_field_rejected(field, value):
    assert not G.check_fields(prop(**{field: value})).passed


def test_bad_url_and_short_reason_rejected():
    assert not G.check_fields(prop(news_url="javascript:alert(1)")).passed
    assert not G.check_fields(prop(reason="buy")).passed
    assert not G.check_fields(prop(ticker="nvda!!")).passed
    assert not G.check_fields(prop(confidence=1.7)).passed


def test_grounding_requires_200_and_mention():
    assert not G.check_grounding(404, "NVDA wins", "NVDA", "NVIDIA Corp").passed
    assert not G.check_grounding(None, "", "NVDA", None).passed
    assert not G.check_grounding(200, "Apple reported results", "NVDA", "NVIDIA Corp").passed
    assert G.check_grounding(200, "NVIDIA Corporation today announced", "NVDA", "NVIDIA Corp").passed
    assert G.check_grounding(200, "(NASDAQ: NVDA) said", "NVDA", None).passed


# --- G10 ---
def test_freshness():
    assert G.check_fresh(NOW - timedelta(hours=3), NOW, 24).passed
    assert not G.check_fresh(NOW - timedelta(hours=30), NOW, 24).passed
    assert not G.check_fresh(NOW + timedelta(hours=2), NOW, 24).passed
    assert not G.check_fresh(None, NOW, 24).passed


def test_specific_event_only():
    assert G.check_event("earnings").passed
    for e in ("opinion", "macro", "other", "none", None):
        assert not G.check_event(e).passed


def test_dedupe_key_same_event_across_sources():
    a = G.event_key("NVDA", "contract", NOW)
    b = G.event_key("NVDA", "contract", NOW + timedelta(hours=1))
    c = G.event_key("NVDA", "earnings", NOW)
    assert a == b and a != c


# --- G11/G12 ---
def test_confidence_threshold_uses_trust():
    assert G.combined_confidence(0.9, 0.4) == 0.36
    assert not G.check_confidence(0.36, 0.45).passed
    assert G.check_confidence(G.combined_confidence(0.8, 0.9), 0.45).passed


def test_size_scales_and_never_exceeds_cap():
    lo = G.target_pct(0.45, R)
    hi = G.target_pct(0.99, R)
    assert lo == R["min_entry_position_pct"] and hi == R["entry_position_pct"] <= R["max_position_pct"]
    assert G.target_pct(0.3, R) == 0


# --- G4/G5/G6 ---
def test_per_stock_cap_counts_existing_and_pending():
    bk = G.Book(equity=100000, cash=100000, last_equity=100000, positions={"NVDA": 5000}, pending_buys={"NVDA": 2000})
    qty, checks = G.size_order(bk, "NVDA", 0.9, 100, R)
    assert qty * 100 <= 8000 - 7000 + 1  # only $1,000 of room left under the 8% entry cap
    room, _ = G.headroom_notional(G.Book(100000, 100000, 100000, positions={"NVDA": 8500}), "NVDA", R)
    assert room == 0


def test_price_drift_triggers_trim_above_hard_cap():
    bk = G.Book(equity=100000, cash=20000, last_equity=100000, positions={"NVDA": 10500, "AAPL": 7000})
    trims = G.positions_to_trim(bk, R["max_position_pct"])
    assert set(trims) == {"NVDA"} and trims["NVDA"] > 0


def test_cash_floor_blocks_order():
    bk = G.Book(equity=100000, cash=12000, last_equity=100000, positions={"A": 88000})
    qty, checks = G.size_order(bk, "NVDA", 0.9, 100, R)
    assert qty * 100 <= 2000
    bk2 = G.Book(equity=100000, cash=9000, last_equity=100000, positions={"A": 91000})
    qty2, _ = G.size_order(bk2, "NVDA", 0.9, 100, R)
    assert qty2 == 0


def test_cash_floor_counts_pending_buys():
    bk = G.Book(equity=100000, cash=30000, last_equity=100000, positions={"A": 70000}, pending_buys={"B": 19000})
    qty, _ = G.size_order(bk, "NVDA", 0.9, 100, R)
    assert qty == 0  # 30k - 19k pending - 10k floor = 1k room, below minimum size


def test_gross_exposure_cap():
    bk = G.Book(equity=100000, cash=21000, last_equity=100000, positions={"A": 79000})
    room, checks = G.headroom_notional(bk, "NVDA", R)
    assert room == pytest.approx(1000)


def test_post_trade_check():
    bk = G.Book(equity=100000, cash=100000, last_equity=100000)
    assert G.post_trade_ok(bk, "NVDA", 80, 100, R).passed
    assert not G.post_trade_ok(bk, "NVDA", 110, 100, R).passed  # 11% > 10%


# --- G7 ---
def test_stop_price_and_cannot_remove():
    assert G.stop_price(100, 5) == 95.0
    with pytest.raises(ValueError):
        G.stop_price(100, 0)


def test_drawdown_halt():
    assert G.check_drawdown(G.Book(98000, 50000, 100000), 3).passed
    assert not G.check_drawdown(G.Book(96900, 50000, 100000), 3).passed


# --- G8 ---
def test_quality_filter():
    good = G.Market(price=50, ref_price=49, avg_dollar_volume=5e7, tradable=True)
    assert G.check_quality(good, R).passed
    assert not G.check_quality(G.Market(price=2, ref_price=2, avg_dollar_volume=5e7, tradable=True), R).passed
    assert not G.check_quality(G.Market(price=50, ref_price=50, avg_dollar_volume=1e5, tradable=True), R).passed
    assert not G.check_quality(G.Market(price=50, ref_price=50, avg_dollar_volume=5e7, tradable=False), R).passed
    assert not G.check_quality(G.Market(price=50, ref_price=50, avg_dollar_volume=5e7, tradable=True, asset_class="crypto"), R).passed


# --- G13 ---
def test_anti_chase():
    assert G.check_not_chasing(100, 105, 8).passed
    assert not G.check_not_chasing(100, 109, 8).passed
    assert not G.check_not_chasing(None, 109, 8).passed


# --- G14 ---
def test_one_position_per_ticker_and_cooldown():
    today = date(2026, 12, 16)
    assert not G.check_ticker_free("NVDA", {"NVDA"}, {}, today, 2, []).passed
    assert not G.check_ticker_free("NVDA", set(), {"NVDA": date(2026, 12, 15)}, today, 2, []).passed
    assert G.check_ticker_free("NVDA", set(), {"NVDA": date(2026, 12, 13)}, today, 2, []).passed
    assert not G.check_ticker_free("NVDA", set(), {}, today, 2, ["nvda"]).passed


# --- G15/G16 ---
CAL = [date.fromisoformat(d) for d in ["2026-12-10", "2026-12-11", "2026-12-14", "2026-12-15", "2026-12-16", "2026-12-17",
                                        "2026-12-18", "2026-12-21", "2026-12-22", "2026-12-23", "2026-12-24", "2026-12-28"]]
END = date(2026, 12, 18)


def test_trading_days_across_weekend():
    assert nth_trading_day(CAL, date(2026, 12, 11), 3) == date(2026, 12, 15)  # Fri -> Mon -> Tue
    assert trading_days_held(CAL, date(2026, 12, 11), date(2026, 12, 14)) == 2


def test_exit_deadline_day3_and_pilot_end():
    assert exit_deadline(CAL, date(2026, 12, 14), 3, END) == date(2026, 12, 16)
    assert exit_deadline(CAL, date(2026, 12, 17), 3, END) == END   # capped at pilot end
    assert exit_deadline(CAL, date(2026, 12, 18), 3, END) == END


def test_forced_exit_at_day3():
    dl = exit_deadline(CAL, date(2026, 12, 14), 3, END)
    assert not G.must_exit(date(2026, 12, 16), dl, "15:44", "15:45")
    assert G.must_exit(date(2026, 12, 16), dl, "15:45", "15:45")
    assert G.must_exit(date(2026, 12, 17), dl, "09:31", "15:45")


def test_window_check():
    assert G.check_window(date(2026, 12, 14), date(2026, 12, 16), END, "10:00", R).passed
    assert not G.check_window(date(2026, 12, 14), date(2026, 12, 16), END, "15:30", R).passed
    assert not G.check_window(date(2026, 12, 14), date(2026, 12, 16), END, "09:31", R).passed
    assert not G.check_window(date(2026, 12, 19), date(2026, 12, 21), END, "10:00", R).passed


def test_marketable_limit_never_market():
    assert G.marketable_limit(100, 99, "buy") == 100.3
    assert G.marketable_limit(None, 100, "sell") == 99.7
    assert G.marketable_limit(None, None, "buy") is None


def test_weekday_fallback():
    assert len(weekday_fallback_days(date(2026, 12, 14), date(2026, 12, 20))) == 5


def test_budget_caps_total_invested_at_100_dollars():
    import app.risk.guards as G2
    from app.config import settings
    rules = {**settings().default_rules, "max_invested_usd": 100}
    book = G2.Book(equity=100_000, cash=100_000, last_equity=100_000)
    qty, _ = G2.size_order(book, "ABC", 0.9, 23.40, rules)
    assert qty == 4                                             # 4 x $23.40 = $93.60 of the $100
    held = G2.Book(equity=100_000, cash=99_906.40, last_equity=100_000, positions={"ABC": 93.60})
    qty, _ = G2.size_order(held, "XYZ", 0.9, 5.10, rules)
    assert qty == 1                                             # only $6.40 left -> 1 share at $5.10
    assert G2.post_trade_ok(held, "XYZ", 2, 5.10, rules).passed is False   # 2 shares would exceed $100 total
    qty, _ = G2.size_order(book, "BIG", 0.9, 250.0, rules)
    assert qty == 0                                             # one share costs more than the budget
    qty, _ = G2.size_order(book, "ABC", 0.9, 23.40, {**rules, "max_invested_usd": 0})
    assert qty * 23.40 > 1000                                   # no budget -> normal sizing


def test_test_cap_only_applies_on_its_day(fresh_db):
    from datetime import datetime, timezone
    from app import clock
    from app.engine import trading
    trading.set_test_cap(100, "2026-12-14")
    clock.set_now(datetime(2026, 12, 14, 16, 0, tzinfo=timezone.utc))
    assert trading.test_cap() == 100
    clock.set_now(datetime(2026, 12, 15, 16, 0, tzinfo=timezone.utc))
    assert trading.test_cap() == 0


def test_fuzz_rule_changes_never_escape_hard_bounds(fresh_db):
    """5,000 random (often hostile) rule changes: every accepted value stays inside the hard bounds."""
    import random
    from app.config import HARD_BOUNDS
    from app.risk import rules as R
    rnd = random.Random(7)
    keys = list(HARD_BOUNDS) + ["no_entries_after_et", "trading_enabled", "excluded_tickers", "excluded_sectors", "bogus_key"]
    hostile = [-1e9, -5, 0, 0.0001, 3, 7.5, 99, 1e9, "NaN", "ten", None, "", "5%", float("inf")]
    for _ in range(5000):
        change = {rnd.choice(keys): rnd.choice(hostile) for _ in range(rnd.randint(1, 4))}
        ok, _problems = R.validate_change(change)
        merged = {**R.params(), **ok}
        for k, (lo, hi) in HARD_BOUNDS.items():
            assert lo <= float(merged[k]) <= hi, (change, k, merged[k])
        assert merged["stop_loss_pct"] >= 1 and merged["max_hold_days"] <= 3
        assert merged["entry_position_pct"] <= merged["max_position_pct"]
        assert "bogus_key" not in ok


def test_text_false_pauses_trading(fresh_db):
    from app.risk import rules as R
    assert R.validate_change({"trading_enabled": "false"})[0] == {"trading_enabled": False}
    assert R.validate_change({"trading_enabled": "NaN"})[0] == {}
