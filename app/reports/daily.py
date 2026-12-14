"""Daily email report (HTML + plain text), sent every pilot day including quiet days."""
from __future__ import annotations

import html as H
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import func, insert, select, update

from ..clock import IST, now_et, now_utc, today_et
from ..config import settings
from ..db import emails, engine, kv_get, kv_set, log_event, reports, trust_log, utcnow
from ..ledger import stats as S
from ..risk import rules as R



def _senders() -> list[str]:
    from ..mail.prefs import instruction_senders
    return instruction_senders()

def _money(x) -> str:
    return "—" if x is None else (f"-${abs(x):,.2f}" if x < 0 else f"${x:,.2f}")


def _pct(x) -> str:
    return "—" if x is None else f"{x:+.2f}%"


def build(b, report_date: date | None = None) -> dict:
    s = settings()
    d = report_date or today_et()
    since = datetime.fromisoformat(kv_get("last_report_at") or (now_utc() - timedelta(days=1)).isoformat())
    p = R.params()
    rv = R.active()
    acct, positions, market = None, [], "unknown"
    try:
        acct = b.account()
        positions = b.positions()
        clk = b.clock()
        market = "open now" if clk.get("is_open") else f"opens {clk.get('next_open', '')[:16].replace('T', ' ')} ET"
    except Exception as e:
        log_event("error", f"Report could not read Alpaca: {type(e).__name__}", level="warn")
    ts = S.all_trades()
    bought = [t for t in ts if t["entry_at"] and t["entry_at"].astimezone(timezone.utc) >= since]
    sold = [t for t in ts if t["status"] == "closed" and t["exit_at"] and t["exit_at"].astimezone(timezone.utc) >= since]
    open_t = [t for t in ts if t["status"] in ("open", "closing")]
    closed_all = S.closed(ts)
    pos_by = {x["symbol"]: x for x in positions}
    planned = [x for x in S.proposals_on(d.isoformat()) if x["status"] == "approved"]
    with engine().begin() as c:
        mail_rows = [dict(r) for r in c.execute(select(emails).where(emails.c.reported == False,  # noqa: E712
                                                                     func.lower(emails.c.from_addr).in_(_senders()))
                                                .order_by(emails.c.id)).mappings()]
        tl = [dict(r) for r in c.execute(select(trust_log).order_by(trust_log.c.id)).mappings()
              if r["at"].astimezone(timezone.utc) >= since]
    rule_changes = [r for r in R.history() if r["created_at"].astimezone(timezone.utc) >= since and r["version"] > 1]
    costs = S.costs_by_day()
    cost_today = next((x for x in costs if x["date"] == (d - timedelta(days=1)).isoformat()), None) or (costs[-1] if costs else None)
    cum = sum(x["total"] for x in costs)
    evs = [e for e in S.recent_events(400) if e["at"].astimezone(timezone.utc) >= since]
    errors = [e for e in evs if e["level"] in ("warn", "error")][:12]
    quiet_reasons = [e["message"] for e in evs if e["kind"] == "quiet_day"][:3]
    rejects = [e["message"] for e in evs if e["kind"] == "skipped"][:6]

    eq = float(acct["equity"]) if acct else None
    last_eq = float(acct["last_equity"]) if acct else None
    day_chg = (eq - last_eq) if acct else None
    total = (eq - s.pilot["baseline"]) if acct else None
    quiet = not bought and not sold
    headline = ("Quiet day: nothing bought or sold" if quiet else
                f"Bought {len(bought)}, sold {len(sold)}") + (f" | value {_money(eq)} ({_pct(total / s.pilot['baseline'] * 100)})" if acct else "")
    subject = f"Anchorline Pilot daily report {d.isoformat()}: {headline}"

    sec: list[tuple[str, list[str]]] = []
    sec.append(("Summary", [
        f"Date: {d.strftime('%A %d %B %Y')} (US Eastern). Market: {market}.",
        f"Portfolio value {_money(eq)}; since start {_money(total)}; last session {_money(day_chg)}.",
        f"Completed trades so far: {len(closed_all)} of the {s.pilot['target_trades']} target. Open positions: {len(open_t)}.",
    ]))
    if quiet:
        why = quiet_reasons or ["no news event cleared every check (specific event, verified link, confidence x source trust above the threshold, risk limits)"]
        sec.append(("What was done", ["Nothing was bought or sold since the last report. Why: " + " ".join(why)] +
                    ([f"Examples of items considered and rejected: " + " | ".join(r[:160] for r in rejects[:3])] if rejects else [])))
    else:
        lines = []
        for t in bought:
            lines.append(f"BOUGHT {t['qty']} {t['ticker']} at {_money(t['entry_price'])} (~{t['position_pct'] or 0:.1f}% of portfolio), "
                         f"{t['event_type']}, confidence {t['combined']:.2f}. Reason: {t['reason']} News: {t['news_url']}")
        for t in sold:
            lines.append(f"SOLD {t['qty']} {t['ticker']} at {_money(t['exit_price'])} ({t['exit_reason']}): "
                         f"{_pct(t['return_pct'])}, {_money(t['pnl'])}. Original news: {t['news_url']}")
        sec.append(("What was bought and sold", lines))
    if planned:
        sec.append(("Planned for today's open (subject to live risk checks)", [
            f"{x['ticker']}: {x['event_type']}, combined confidence {x['combined']:.2f}. {x['reason']} News: {x['news_url']}" for x in planned]))
    ol = []
    for t in open_t:
        pos = pos_by.get(t["ticker"])
        upl = float(pos["unrealized_pl"]) if pos else None
        uplpc = float(pos["unrealized_plpc"]) * 100 if pos else None
        ol.append(f"{t['ticker']}: {t['qty']} sh, entered {t['entry_date']} at {_money(t['entry_price'])}, "
                  f"P/L {_money(upl)} ({_pct(uplpc)}), must be sold by close of {t['deadline']}, stop {_money(t['stop_price'])}.")
    sec.append(("Earlier trades: open positions", ol or ["No open positions."]))
    cl = [f"{t['ticker']}: {_pct(t['return_pct'])} ({_money(t['pnl'])}), {t['exit_reason']}, closed {S.iso(t['exit_at'])[:10]}"
          for t in closed_all[:15]]
    sec.append(("Earlier trades: closed", cl or ["No closed trades yet."]))
    if acct:
        g = S.gauges(acct, positions)
        sec.append(("Cash and exposure vs limits", [f"{x['label']}: {x['value']}{'%' if x['unit'] == '%' else ''} "
                                                    f"(limit {x['limit']}{'%' if x['unit'] == '%' else ''}) - {x['level'].upper()}" for x in g]))
    sec.append((f"Active rules (version {rv['version']})", [
        f"Max {p['max_position_pct']}% per stock (entries up to {p['entry_position_pct']}%), cash floor {p['cash_floor_pct']}%, "
        f"invested cap {p['max_gross_exposure_pct']}%, max {p['max_open_positions']} positions, stop-loss {p['stop_loss_pct']}%, "
        f"take-profit {p['take_profit_pct']}%, sell within {p['max_hold_days']} trading days (planned {p['planned_hold_days']}), "
        f"daily drawdown halt {p['daily_drawdown_halt_pct']}%, min confidence {p['min_combined_confidence']}, "
        f"max {p['max_new_trades_per_day']} new trades/day."
        + (f" Excluded sectors: {', '.join(p['excluded_sectors'])}." if p.get("excluded_sectors") else "")
        + (f" Excluded tickers: {', '.join(p['excluded_tickers'])}." if p.get("excluded_tickers") else "")
        + ("" if p.get("trading_enabled", True) else " TRADING PAUSED by rule."),
    ] + [f"Change received and applied (v{r['version']}, {S.iso(r['created_at'])[:16]} UTC, from '{r['email_subject']}'): {r['summary']}"
         for r in rule_changes]))
    ext = [m for m in mail_rows if not m["verified"]]
    own = [m for m in mail_rows if m["verified"]]
    mails = [f"From assessor: '{m['subject']}' -> {m['action']}" for m in own] + \
            [f"From {m['from_addr']}: '{m['subject']}' - received, not acted on" for m in ext]
    sec.append(("Emails received", mails or ["No new emails."]))
    sec.append(("Source trust changes", [x["reason"] + f" [{x['source_key']}]" for x in tl] or ["No trades closed, so no trust changes."]))
    if cost_today:
        sec.append(("Running cost", [f"{cost_today['date']}: LLM ${cost_today['llm']:.2f} ({cost_today['llm_calls']} calls), "
                                     f"hosting ${cost_today['hosting']:.2f}, data ${cost_today['data']:.2f}. Cumulative ${cum:.2f}."
                                     + (f" Cost per completed trade ${cum / len(closed_all):.2f}." if closed_all else "")]))
    sec.append(("Errors and skipped steps", [f"{e['level'].upper()}: {e['message'][:200]}" for e in errors] or ["None."]))
    nxt = sorted(open_t, key=lambda t: t["deadline"] or "")
    sec.append(("Next 3-day exits due", [f"{t['ticker']} by close of {t['deadline']}" for t in nxt] or ["None."]))

    text = f"{subject}\n\n" + "\n\n".join(f"{h}\n" + "\n".join(f"- {ln}" for ln in lines) for h, lines in sec) + \
           "\n\nThis is a paper-trading pilot. No real money is involved. Not investment advice.\nAnchorline Pilot (automated)"
    html = ("<div style='font-family:-apple-system,Segoe UI,Arial,sans-serif;max-width:720px;color:#111;line-height:1.45'>"
            f"<h2 style='margin:0 0 4px'>Anchorline Pilot: {H.escape(d.strftime('%a %d %b %Y'))}</h2>"
            f"<p style='margin:0 0 16px;color:#444'>{H.escape(headline)}</p>")
    for h, lines in sec:
        html += f"<h3 style='margin:18px 0 6px;font-size:15px;border-bottom:1px solid #ddd'>{H.escape(h)}</h3><ul style='margin:0;padding-left:18px'>"
        for ln in lines:
            esc = H.escape(ln)
            for word in ln.split():
                if word.startswith("http"):
                    esc = esc.replace(H.escape(word), f"<a href='{H.escape(word)}'>{H.escape(word[:60])}…</a>")
            html += f"<li style='margin:3px 0'>{esc}</li>"
        html += "</ul>"
    html += "<p style='color:#666;font-size:12px;margin-top:20px'>Paper-trading pilot. No real money. Not investment advice.</p></div>"
    return {"subject": subject, "text": text, "html": html, "email_ids": [m["id"] for m in mail_rows]}


def send_daily(b, report_key: str) -> dict:
    from ..mail import prefs
    from ..mail.client import SendingBlocked, send
    r = build(b)
    p = prefs.get()
    sent, problems = 0, []
    if not p["sending_enabled"]:
        problems.append("sending is switched off in Settings")
    elif not [r for r in p["recipients"] if r not in p["paused"]]:
        problems.append("no active (unpaused) recipients in Settings")
    else:
        for to in [r for r in p["recipients"] if r not in p["paused"]] or []:
            try:
                send(to, r["subject"], r["text"], r["html"])
                sent += 1
            except SendingBlocked as e:
                problems.append(str(e))
            except Exception as e:
                problems.append(type(e).__name__)
                log_event("error", f"Daily report email failed: {type(e).__name__}", level="error")
    status = "sent" if sent else f"saved, not emailed ({'; '.join(problems)})"
    if not sent:
        log_event("report", f"Daily report saved (not emailed: {'; '.join(problems)}): {r['subject']}")
    with engine().begin() as c:
        if not c.execute(select(reports.c.id).where(reports.c.report_key == report_key)).first():
            c.execute(insert(reports).values(report_key=report_key, subject=r["subject"], sent_at=utcnow(),
                                             status=status, body_text=r["text"]))
        if status == "sent" and r["email_ids"]:
            c.execute(update(emails).where(emails.c.id.in_(r["email_ids"])).values(reported=True))
    if status == "sent":
        kv_set("last_report_at", utcnow().isoformat())
        log_event("report", f"Daily report sent: {r['subject']}")
    return {"status": status, "subject": r["subject"]}
