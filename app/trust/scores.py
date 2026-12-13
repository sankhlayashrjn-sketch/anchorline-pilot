"""Source trust (G27). Bounded scores with a documented prior and a minimum-sample smoother.

score = clamp( (K * prior + sum(reward)) / (K + n), 0.2, 1.0 )
reward per closed trade in [0, 1]: 0.5 + return / (2 * stop_loss_pct), clipped. A trade that hit the
full stop scores 0, a flat trade 0.5, a trade that gained one stop-width or more scores 1.
K = 6 pseudo-trades, so one lucky or unlucky trade moves the score by at most ~0.1.
"""
from __future__ import annotations

from sqlalchemy import insert, select, update

from ..db import engine, log_event, trust, trust_log, utcnow

K = 6.0
LO, HI = 0.2, 1.0

# key: (label, tier, prior). Prior order: official filings > wires / company releases > aggregator > general news.
SOURCES = {
    "sec_edgar": ("SEC EDGAR 8-K filings", "official", 0.90),
    "prnewswire": ("PR Newswire (company releases)", "wire", 0.75),
    "businesswire": ("Business Wire (company releases)", "wire", 0.75),
    "alpaca_news": ("Alpaca / Benzinga news feed", "aggregator", 0.60),
    "general_rss": ("General market news (CNBC, MarketWatch, Yahoo)", "general", 0.40),
    "macro": ("Fed / BLS / BEA releases (context only)", "official", 0.90),
}


def ensure_sources() -> None:
    with engine().begin() as c:
        have = {r[0] for r in c.execute(select(trust.c.source_key))}
        for k, (label, tier, prior) in SOURCES.items():
            if k not in have:
                c.execute(insert(trust).values(source_key=k, label=label, tier=tier, score=prior, prior=prior, n=0,
                                               reward_sum=0.0, wins=0, losses=0, updated_at=utcnow()))


def score(source_key: str) -> float:
    ensure_sources()
    with engine().begin() as c:
        row = c.execute(select(trust.c.score).where(trust.c.source_key == source_key)).first()
    return row[0] if row else LO


def all_scores() -> list[dict]:
    ensure_sources()
    with engine().begin() as c:
        return [dict(r) for r in c.execute(select(trust).order_by(trust.c.score.desc())).mappings()]


def reward(return_pct: float, stop_loss_pct: float) -> float:
    return max(0.0, min(1.0, 0.5 + return_pct / (2 * stop_loss_pct)))


def new_score(prior: float, reward_sum: float, n: int) -> float:
    return round(max(LO, min(HI, (K * prior + reward_sum) / (K + n))), 4)


def update_after_trade(source_key: str, trade_id: int, return_pct: float, stop_loss_pct: float, ticker: str) -> dict:
    ensure_sources()
    r = reward(return_pct, stop_loss_pct)
    with engine().begin() as c:
        row = c.execute(select(trust).where(trust.c.source_key == source_key)).mappings().first()
        if row is None:
            return {}
        n = row["n"] + 1
        rs = row["reward_sum"] + r
        new = new_score(row["prior"], rs, n)
        c.execute(update(trust).where(trust.c.source_key == source_key).values(
            score=new, n=n, reward_sum=rs, wins=row["wins"] + (1 if return_pct > 0 else 0),
            losses=row["losses"] + (1 if return_pct <= 0 else 0), updated_at=utcnow()))
        reason = (f"{ticker} closed {return_pct:+.2f}% -> reward {r:.2f}; "
                  f"trust {row['score']:.3f} -> {new:.3f} after {n} trade(s)")
        c.execute(insert(trust_log).values(source_key=source_key, trade_id=trade_id, old=row["score"], new=new,
                                           reward=r, reason=reason, at=utcnow()))
    log_event("learning", f"Trust update {source_key}: {reason}")
    return {"source": source_key, "old": row["score"], "new": new, "reason": reason}
