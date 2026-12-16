"""End-of-day email: a plain-language account of what happened today, sent after the US market closes.
Facts come only from our own ledger and the broker; same send gates as every other email (Settings)."""
from __future__ import annotations

import html as H
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import func, insert, select

from ..clock import ET, today_et
from ..config import settings
from ..db import emails, engine, kv_get, log_event, news_items, reports, trust_log, utcnow
from ..ledger import stats as S
from ..risk import rules as R

WHY = [  # (substring of a rejection reason, plain-language wording), first match wins
    ("not tradable", "can't be traded on Alpaca"),
    ("not a concrete event", "the news wasn't a clear, specific event"),
    ("direction 'none'", "the news wasn't clearly good for the stock"),
    ("news url returned", "the news link couldn't be opened to check it"),
    ("not found in article", "the article didn't clearly name the company"),
    ("priced-in", "the good news looked already priced in"),
    ("combined", "I wasn't confident enough"),
    ("below $", "the stock was too cheap or too thinly traded"),
    ("avg $ volume", "the stock was too thinly traded"),
    ("budget", "not enough of the trading budget was left"),
    ("outside entry hours", "it came outside my buying hours"),
    ("cooldown", "I'm avoiding it after a recent stop-out"),
    ("sector", "its sector is excluded"),
    ("stale", "the news was too old"),
    ("fresh", "the news was too old"),
]


def _why(reasons: list[str] | None) -> str:
    for r in reasons or []:
        low = r.lower()
        for key, words in WHY:
            if key in low:
                return words
    return "it didn't pass my checks"


def _m(x, cents: bool = True) -> str:
    if x is None:
        return "n/a"
    f = f"{abs(x):,.2f}" if cents else f"{abs(x):,.0f}"
    return f"-${f}" if x < 0 else f"${f}"


def _sm(x) -> str:
    return "n/a" if x is None else (f"+{_m(x)}" if x >= 0 else _m(x))


def _first_sentence(t: str | None, n: int = 220) -> str:
    t = " ".join((t or "").split())
    cut = t.split(". ")[0].rstrip(".") + "."
    return cut if len(cut) <= n else cut[: n - 1].rstrip() + "…"


EXIT_WORDS = {"take_profit": "it hit the profit target", "time_exit": "it reached its holding deadline",
              "stop_loss": "the stop-loss triggered", "pilot_end": "the pilot ended",
              "rule_change": "a rule change required it", "rule_change_close": "you asked me to sell it",
              "rule_change_close_all": "you asked me to sell everything", "trim_over_cap": "it grew past the per-stock limit"}


def build(b, d: date | None = None) -> dict:
    s = settings()
    d = d or today_et()
    iso = d.isoformat()
    acct = positions = None
    try:
        acct, positions = b.account(), b.positions()
    except Exception as e:
        log_event("error", f"Closing summary could not read Alpaca: {type(e).__name__}", level="warn")
        positions = []
    eq = float(acct["equity"]) if acct else None
    last_eq = float(acct["last_equity"]) if acct else None
    cash = float(acct["cash"]) if acct else None
    base = s.pilot["baseline"]
    day_chg = eq - last_eq if acct else None
    total = eq - base if acct else None

    def on_day(ts):
        return ts is not None and ts.astimezone(ET).date() == d

    ts = S.all_trades()
    bought = [t for t in ts if on_day(t["entry_at"])]
    sold = [t for t in ts if t["status"] == "closed" and on_day(t["exit_at"])]
    open_t = sorted([t for t in ts if t["status"] in ("open", "closing")], key=lambda t: t["deadline"] or "")
    pos_by = {x["symbol"]: x for x in positions}
    props = S.proposals_on(iso)
    rej = [x for x in props if x["status"] == "rejected"]
    why_counts: dict[str, int] = {}
    for x in rej:
        w = _why(x.get("reject_reasons"))
        why_counts[w] = why_counts.get(w, 0) + 1
    min_conf = R.params()["min_combined_confidence"]          # read once, not per idea
    good_unaffordable = [x for x in rej if (x["combined"] or 0) >= min_conf
                         and any("budget" in r.lower() for r in x.get("reject_reasons") or [])]
    day_start = datetime(d.year, d.month, d.day, tzinfo=ET).astimezone(timezone.utc)   # this ET day, in UTC
    day_end = day_start + timedelta(days=1)
    with engine().begin() as c:
        screened = c.execute(select(func.count()).select_from(news_items).where(
            news_items.c.fetched_at >= day_start, news_items.c.fetched_at < day_end)).scalar() or 0
        mails = [dict(r) for r in c.execute(select(emails).order_by(emails.c.id)).mappings()]
        tl = [dict(r) for r in c.execute(select(trust_log).order_by(trust_log.c.id)).mappings()]
    from ..mail.prefs import instruction_senders
    snd = set(instruction_senders())
    mails = [m for m in mails if m["verified"] and (m["from_addr"] or "").lower() in snd and m["received_at"]
             and m["received_at"].astimezone(ET).date() == d]
    changes = [r for r in R.history() if r["version"] > 1 and r["created_at"].astimezone(ET).date() == d]
    trust_today = [t for t in tl if t["at"].astimezone(ET).date() == d]
    costs = S.costs_by_day()
    cost_today = next((x["total"] for x in costs if x["date"] == iso), 0.0)
    cum = sum(x["total"] for x in costs)
    cap = kv_get("test_cap")

    # ------------------------------------------------------------------ wording
    day_label = d.strftime("%a %d %b")
    if bought or sold:
        tail = f"{len(bought)} bought, {len(sold)} sold, {len(open_t)} open"
    else:
        tail = f"quiet day, {len(open_t)} open"
    pct = f"{total / base * 100:+.2f}%" if acct else "n/a"
    subject = f"Anchorline Pilot | Close, {day_label} | {_m(eq, False)} ({pct}) | {tail}"

    if not acct:
        verdict = "I couldn't read the account at the close, so the figures below come from my own records."
    else:
        word = "up" if day_chg >= 0 else "down"
        verdict = (f"The portfolio ended the day at {_m(eq)}, {word} {_m(abs(day_chg))} today and "
                   f"{'up' if total >= 0 else 'down'} {_m(abs(total))} since the pilot started.")

    secs: list[tuple[str, list[str]]] = []
    if bought:
        lines = []
        for t in bought:
            amt = (t["entry_price"] or 0) * t["qty"]
            lines.append(f"{t['ticker']}: {t['qty']} share{'s' if t['qty'] != 1 else ''} at {_m(t['entry_price'])} "
                         f"({_m(amt, False)}). Why: {_first_sentence(t['reason'])}")
        secs.append(("What I bought", lines))
    else:
        secs.append(("What I bought", ["Nothing today. No news cleared every check, or I had no room to buy."]))
    if sold:
        lines = []
        for t in sold:
            lines.append(f"{t['ticker']}: sold {t['qty']} at {_m(t['exit_price'])} (bought at {_m(t['entry_price'])}), "
                         f"{'a gain' if (t['pnl'] or 0) >= 0 else 'a loss'} of {_m(abs(t['pnl'] or 0))} "
                         f"({(t['return_pct'] or 0):+.2f}%), because {EXIT_WORDS.get(t['exit_reason'], 'my rules required it')}.")
        secs.append(("What I sold", lines))
    if open_t:
        lines = []
        for t in open_t:
            p = pos_by.get(t["ticker"])
            upl = f", {_sm(float(p['unrealized_pl']))} so far" if p else ""
            dl = date.fromisoformat(t["deadline"]).strftime("%a %d %b") if t["deadline"] else "n/a"
            stop = f", stop at {_m(t['stop_price'])}" if t["stop_price"] else ""
            lines.append(f"{t['ticker']}: {t['qty']} share{'s' if t['qty'] != 1 else ''}{upl}{stop}. I'll sell it by the close on {dl}.")
        secs.append(("What I'm holding overnight", lines))
    else:
        secs.append(("What I'm holding overnight", ["Nothing. The portfolio is all cash."]))

    look = [f"I screened {screened:,} news items today and read {len(props)} of them closely as possible trades. "
            f"{len(bought)} became a purchase."]
    if why_counts:
        top = sorted(why_counts.items(), key=lambda kv: -kv[1])[:4]
        look.append("The rest were skipped mainly because " + "; ".join(f"{w} ({n})" for w, n in top) + ".")
    if good_unaffordable:
        names = ", ".join(sorted({x["ticker"] for x in good_unaffordable})[:6])
        look.append(f"Good ideas I couldn't afford under the trading budget: {names}.")
    secs.append(("What I looked at", look))

    rules_lines = []
    for r in changes:
        rules_lines.append(f"Rules changed: {r['summary']}.")
    for m in mails:
        rules_lines.append(f"I received your email \"{' '.join((m['subject'] or '').split())[:90]}\": {(m['detail'] or '').strip()}")
    if cap and cap.get("usd") and (cap.get("date_et") in (None, iso)):
        rules_lines.append(f"Trading budget in force: at most {_m(cap['usd'], False)} invested in total.")
    secs.append(("Rules and instructions", rules_lines or ["No rule changes and no instructions today."]))

    if trust_today:
        by_id = {t["id"]: t for t in ts}
        learn = []
        for t in trust_today[:4]:
            tr = by_id.get(t["trade_id"])
            after = f" after {tr['ticker']} closed {tr['return_pct']:+.2f}%" if tr and tr["return_pct"] is not None else ""
            learn.append(f"I now trust {S.source_label(t['source_key'])} a little {'more' if t['new'] >= t['old'] else 'less'} "
                         f"(from {t['old']:.2f} to {t['new']:.2f} out of 1){after}.")
        secs.append(("What I learned", learn))
    secs.append(("Cost", [f"AI and data cost today: {_m(cost_today)}. Total so far: {_m(cum)}."]))
    nxt = [f"{t['ticker']} by {date.fromisoformat(t['deadline']).strftime('%a %d %b')}" for t in open_t if t["deadline"]]
    secs.append(("Tomorrow", ["Next exits due: " + (", ".join(nxt) or "none") + ". I read the news again before the open "
                              "and only buy on clear, fresh news that passes every check."]))

    # ------------------------------------------------------------------ render
    text = f"Good evening,\n\nThe US market has closed. Here is how {day_label} went.\n\n{verdict}\n\n"
    for h, ls in secs:
        text += h + "\n" + "\n".join(f"  - {x}" for x in ls) + "\n\n"
    text += ("Anchorline Pilot · Paper-trading pilot on an Alpaca paper account: no real money is involved. "
             "Not investment advice.\nDashboard: https://anchorline-pilot-kappa.vercel.app\n")
    body = "".join(
        f"<h3 style='margin:22px 0 6px;color:#0f766e;font-size:15px'>{H.escape(h)}</h3>"
        "<ul style='margin:0;padding-left:18px'>" + "".join(f"<li style='margin:4px 0'>{H.escape(x)}</li>" for x in ls) + "</ul>"
        for h, ls in secs)
    html = ("<div style='font-family:Segoe UI,Arial,sans-serif;font-size:14px;line-height:1.5;color:#111827;max-width:640px'>"
            f"<p>Good evening,</p><p>The US market has closed. Here is how <b>{H.escape(day_label)}</b> went.</p>"
            f"<p style='font-size:16px'><b>{H.escape(verdict)}</b></p>{body}"
            "<p style='color:#6b7280;font-size:12px;margin-top:22px;border-top:1px solid #e5e7eb;padding-top:10px'>"
            "Anchorline Pilot · Paper-trading pilot on an Alpaca paper account: no real money is involved. Not investment "
            "advice. · <a href='https://anchorline-pilot-kappa.vercel.app' style='color:#0f766e'>Live dashboard</a></p></div>")
    return {"subject": subject, "text": text, "html": html}


def send_closing(b, d: date | None = None) -> dict:
    """Build and email the closing summary (once per day; the caller keys it). Honours Settings: sending on,
    approved and unpaused recipients only."""
    from ..mail import prefs
    from ..mail.client import SendingBlocked, send
    d = d or today_et()
    r = build(b, d)
    p = prefs.get()
    sent, problems = 0, []
    active = [x for x in p["recipients"] if x not in p["paused"]]
    if not p["sending_enabled"]:
        problems.append("sending is switched off in Settings")
    elif not active:
        problems.append("no active (unpaused) recipients in Settings")
    else:
        for to in active:
            try:
                send(to, r["subject"], r["text"], r["html"])
                sent += 1
            except SendingBlocked as e:
                problems.append(str(e))
            except Exception as e:
                problems.append(type(e).__name__)
                log_event("error", f"Closing summary email failed: {type(e).__name__}", level="error")
    status = "sent" if sent else f"saved, not emailed ({'; '.join(problems)})"
    with engine().begin() as c:
        key = f"closing:{d.isoformat()}"
        if not c.execute(select(reports.c.id).where(reports.c.report_key == key)).first():
            c.execute(insert(reports).values(report_key=key, subject=r["subject"], sent_at=utcnow(), status=status,
                                             body_text=r["text"]))
    log_event("report", f"Closing summary {'sent' if sent else 'saved, not emailed'}: {r['subject']}")
    return {"status": status, "subject": r["subject"]}
