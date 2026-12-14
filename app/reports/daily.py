"""Daily email report (HTML + plain text), sent every pilot day including quiet days."""
from __future__ import annotations

import html as H
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import func, insert, select, update

from ..clock import IST, now_et, now_utc, today_et
from ..config import settings
from ..db import emails, engine, kv_get, kv_set, log_event, news_items, proposals, reports, trust_log, utcnow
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
    base = s.pilot["baseline"]
    total = (eq - base) if acct else None
    cash = float(acct["cash"]) if acct else None
    held_val = sum(float(x["market_value"]) for x in positions)
    quiet = not bought and not sold
    wins = sum(1 for t in closed_all if (t["pnl"] or 0) > 0)
    target = s.pilot["target_trades"]

    # Screening since the last report: what was read, what was rejected and why.
    with engine().begin() as c:
        screened = c.execute(select(func.count()).select_from(news_items).where(news_items.c.fetched_at >= since)).scalar() or 0
        props = [dict(r) for r in c.execute(select(proposals).where(proposals.c.created_at >= since)).mappings()]
    rejected = [x for x in props if x["status"] == "rejected"]
    why: dict[str, int] = {}
    for x in rejected:
        r0 = ((x.get("reject_reasons") or ["other"])[0] or "other").split(":")[0].split("(")[0].strip().lower()
        why[r0] = why.get(r0, 0) + 1
    closest = max(rejected, key=lambda x: x["combined"] or 0, default=None)

    gs = S.gauges(acct, positions) if acct else []
    issues = [g for g in gs if g["level"] != "ok"]
    paused = not p.get("trading_enabled", True)
    if not acct:
        guard = "Broker unavailable at report time; limits will be re-checked before any order."
    elif any(g["level"] == "breach" for g in issues):
        guard = "BREACH: " + "; ".join(f"{g['label']} {g['value']} vs limit {g['limit']}" for g in issues if g["level"] == "breach")
    elif issues:
        guard = "Within limits; near the limit: " + ", ".join(g["label"].lower() for g in issues) + "."
    else:
        guard = "All within limits. No breaches, no halts."
    if paused:
        guard += " Trading is PAUSED by rule."

    def dd(x: str | None) -> str:
        try:
            return date.fromisoformat(x).strftime("%a %d %b")
        except Exception:
            return x or "—"

    def m0(x) -> str:
        return "—" if x is None else (f"-${abs(x):,.0f}" if x < 0 else f"${x:,.0f}")

    def pc(x, base_) -> str:
        return "—" if x is None or not base_ else f"{x / base_ * 100:.1f}%"

    exit_words = {"take_profit": "Take-profit reached", "time_exit": "Sold at its holding deadline",
                  "stop_loss": "Stop-loss triggered", "pilot_end": "Sold at the end of the pilot",
                  "rule_change": "Sold after a rule change", "rule_change_close": "Sold on an emailed instruction",
                  "rule_change_close_all": "Sold on an emailed instruction to close all", "trim_over_cap": "Sold to respect the per-stock cap"}

    day_label = d.strftime("%a %d %b")
    if quiet:
        tail = f"Quiet day, 0 trades, {len(open_t)} open"
    else:
        tail = f"{len(bought)} bought, {len(sold)} sold, {len(open_t)} open"
    subject = f"Anchorline Pilot | {day_label} | {m0(eq)} ({_pct(total / base * 100) if acct else '—'}) | {tail}"
    headline = tail

    # blocks: (heading, kind, payload) with kind in para | bullets | table
    blocks: list[tuple[str, str, object]] = []
    blocks.append(("At a glance", "table", (None, [
        ["Portfolio value", f"{_money(eq)} ({'+' if (total or 0) >= 0 else ''}{_money(total)}, {_pct(total / base * 100) if acct else '—'} since start)"],
        ["Last session", f"{_money(day_chg)} ({_pct(day_chg / last_eq * 100) if acct and last_eq else '—'})"],
        ["Completed trades", f"{len(closed_all)} of {target} target ({wins} won, {len(closed_all) - wins} lost)"],
        ["Open positions", f"{len(open_t)}, holding {m0(held_val)} ({pc(held_val, eq)})"],
        ["Cash", f"{m0(cash)} ({pc(cash, eq)}), " + ("above" if acct and cash / eq * 100 >= p['cash_floor_pct'] else "BELOW")
         + f" the {p['cash_floor_pct']:g}% floor" if acct else "—"],
        ["Guardrails", guard],
    ])))

    if quiet:
        q = [f"No trades since the last report. {screened} news items were screened and none cleared every check."]
        if closest:
            q.append(f"Closest: {closest['ticker']} ({(closest['event_type'] or 'event').replace('_', ' ')}, "
                     f"confidence {closest['combined']:.2f}, below the {p['min_combined_confidence']:g} threshold or failed a check). "
                     "Standing aside is the correct outcome when no news qualifies.")
        blocks.append(("1. Trades since the last report", "bullets", q))
    else:
        tl_ = []
        for t in bought:
            notional = (t["qty"] or 0) * (t["entry_price"] or 0)
            tl_.append(f"BOUGHT {t['ticker']}: {t['qty']} sh at {_money(t['entry_price'])} ({m0(notional)}, {t['position_pct'] or 0:.1f}%). "
                       f"{t['reason']} Confidence {t['combined']:.2f} ({S.source_label(t['source_key'])}, trust {t['trust_at_entry'] or 0:.2f}). "
                       f"Source: {t['news_url']} | Stop {_money(t['stop_price'])} (-{p['stop_loss_pct']:g}%) | Sell by close {dd(t['deadline'])}.")
        for t in sold:
            tl_.append(f"SOLD {t['ticker']}: {t['qty']} sh at {_money(t['exit_price'])}, {_pct(t['return_pct'])} ({_money(t['pnl'])}). "
                       f"{exit_words.get(t['exit_reason'], (t['exit_reason'] or '').replace('_', ' ').capitalize())}. Original news: {t['news_url']}")
        blocks.append(("1. Trades since the last report", "bullets", tl_))

    rows = []
    for t in sorted(open_t, key=lambda t: t["deadline"] or ""):
        pos = pos_by.get(t["ticker"])
        upl = float(pos["unrealized_pl"]) if pos else None
        uplpc = float(pos["unrealized_plpc"]) * 100 if pos else None
        w = float(pos["market_value"]) / eq * 100 if pos and eq else (t["position_pct"] or 0)
        rows.append([t["ticker"], f"{dd(t['entry_date'])}, {_money(t['entry_price'])}", f"{w:.1f}%",
                     f"{m0(upl)} ({_pct(uplpc)})", _money(t["stop_price"]), dd(t["deadline"])])
    blocks.append(("2. Open positions", "table", (["Stock", "Entered", "Size", "P/L", "Stop", "Must sell by"], rows))
                  if rows else ("2. Open positions", "bullets", ["No open positions."]))

    plan = [f"{x['ticker']}: {(x['event_type'] or 'event').replace('_', ' ')}, confidence {x['combined']:.2f}. {x['reason']} "
            f"Bought at the open only if live risk and anti-chase checks still pass. News: {x['news_url']}" for x in planned]
    if screened or rejected:
        top = ", ".join(f"{n} {k}" for k, n in sorted(why.items(), key=lambda kv: -kv[1])[:4])
        plan.append(f"{screened} news items screened since the last report; {len(rejected)} candidates rejected"
                    + (f" ({top})." if top else "."))
    blocks.append(("3. Today's plan (subject to live checks at the open)", "bullets", plan or ["No candidates queued for the open."]))

    ins = []
    for m in mail_rows:
        when = m["received_at"].astimezone(now_et().tzinfo).strftime("%d %b %H:%M ET") if m.get("received_at") else ""
        who = m["from_addr"].split("@")[0]
        if m["verified"]:
            ins.append(f"'{m['subject']}' ({who}, {when}): {m['action']}.")
        else:
            ins.append(f"'{m['subject']}' ({who}, {when}): received, not acted on.")
    ins += [f"Rules v{r['version']} in force: {r['summary']}" for r in rule_changes]
    ins.append(f"Active rules v{rv['version']}: max {p['max_position_pct']:g}% per stock, stop-loss {p['stop_loss_pct']:g}%, "
               f"sell within {p['max_hold_days']} trading days, cash floor {p['cash_floor_pct']:g}%, invested cap "
               f"{p['max_gross_exposure_pct']:g}%, min confidence {p['min_combined_confidence']:g}."
               + (f" Excluded: {', '.join((p.get('excluded_sectors') or []) + (p.get('excluded_tickers') or []))}."
                  if (p.get('excluded_sectors') or p.get('excluded_tickers')) else ""))
    blocks.append(("4. Instructions and rules", "bullets", ins))

    blocks.append(("5. Learning", "bullets",
                   [f"{S.source_label(x['source_key'])} trust {x['old']:.2f} -> {x['new']:.2f}: {x['reason']}" for x in tl]
                   or ["No trades closed since the last report, so source trust is unchanged."]))

    ce = []
    if cost_today:
        ce.append(f"AI cost {cost_today['date']}: ${cost_today['llm']:.2f} ({cost_today['llm_calls']} calls). "
                  f"Pilot total ${cum:.2f}" + (f", ${cum / len(closed_all):.2f} per completed trade." if closed_all else "."))
    ce += [f"{e['level'].upper()}: {e['message'][:180]}" for e in errors[:6]] or ["Exceptions: none."]
    blocks.append(("6. Cost and exceptions", "bullets", ce))

    nxt = sorted(open_t, key=lambda t: t["deadline"] or "")
    exits = " | ".join(f"{t['ticker']} by {dd(t['deadline'])} close" for t in nxt) or "None."

    # ---- plain text ----
    def text_block(h, kind, payload):
        if kind == "table":
            head, rws = payload
            out = []
            if head:
                out.append(" | ".join(head))
            out += [" | ".join(str(c) for c in r) if head else f"{r[0]}: {r[1]}" for r in rws]
            return f"{h}\n" + "\n".join(f"  {x}" for x in out)
        return f"{h}\n" + "\n".join(f"- {x}" for x in payload)

    intro = "Good morning,\n\nHere is the position going into today's US open" + (f" ({market})." if market and market != "unknown" else ".")
    footer = ("Anchorline Pilot (automated)\nPaper-trading pilot on an Alpaca paper account: no real money is involved. "
              "Not investment advice.\nLive dashboard: https://anchorline-pilot-kappa.vercel.app")
    text = f"{intro}\n\n" + "\n\n".join(text_block(*b_) for b_ in blocks) + f"\n\nNext exits due: {exits}\n\n{footer}"

    # ---- HTML ----
    def link(ln: str) -> str:
        esc = H.escape(ln)
        for word in ln.split():
            w = word.rstrip(".,)")
            if w.startswith("http"):
                short = w.split("//", 1)[-1][:56]
                esc = esc.replace(H.escape(w), f"<a href='{H.escape(w)}' style='color:#0f766e'>{H.escape(short)}</a>", 1)
        for tag in ("BOUGHT ", "SOLD "):
            if ln.startswith(tag):
                esc = f"<b>{esc[:len(tag)]}{H.escape(ln[len(tag):].split(':')[0])}</b>" + esc[len(tag) + len(ln[len(tag):].split(':')[0]):]
        return esc

    td = "padding:6px 10px;border-bottom:1px solid #e5e7eb;vertical-align:top;font-size:14px"
    html = ("<div style='font-family:-apple-system,Segoe UI,Arial,sans-serif;max-width:720px;color:#111827;line-height:1.5'>"
            f"<p style='margin:0 0 4px;font-size:12px;letter-spacing:.08em;text-transform:uppercase;color:#0f766e'>Anchorline Pilot · {H.escape(d.strftime('%A %d %B %Y'))}</p>"
            f"<h2 style='margin:0 0 14px;font-size:20px'>{H.escape(headline)}</h2>"
            "<p style='margin:0 0 16px'>Good morning,<br>Here is the position going into today's US open.</p>")
    for h, kind, payload in blocks:
        html += f"<h3 style='margin:22px 0 8px;font-size:15px;color:#0f172a;border-bottom:2px solid #0f766e;padding-bottom:4px'>{H.escape(h)}</h3>"
        if kind == "table":
            head, rws = payload
            html += "<table style='border-collapse:collapse;width:100%'>"
            if head:
                html += "<tr>" + "".join(f"<th style='{td};text-align:left;color:#6b7280;font-weight:600'>{H.escape(c)}</th>" for c in head) + "</tr>"
                for r in rws:
                    html += "<tr>" + "".join(f"<td style='{td}'>{H.escape(str(c))}</td>" for c in r) + "</tr>"
            else:
                for r in rws:
                    html += f"<tr><td style='{td};color:#6b7280;width:34%'>{H.escape(r[0])}</td><td style='{td};font-weight:600'>{H.escape(r[1])}</td></tr>"
            html += "</table>"
        else:
            html += "<ul style='margin:0;padding-left:18px'>" + "".join(f"<li style='margin:4px 0'>{link(x)}</li>" for x in payload) + "</ul>"
    html += (f"<p style='margin:20px 0 0'><b>Next exits due:</b> {H.escape(exits)}</p>"
             "<p style='color:#6b7280;font-size:12px;margin-top:22px;border-top:1px solid #e5e7eb;padding-top:10px'>"
             "Anchorline Pilot (automated) · Paper-trading pilot on an Alpaca paper account: no real money is involved. "
             "Not investment advice. · <a href='https://anchorline-pilot-kappa.vercel.app' style='color:#0f766e'>Live dashboard</a></p></div>")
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
