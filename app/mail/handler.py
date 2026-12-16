"""Inbox processing (G22-G26). Only a verified email from the assessor address can change rules,
and only through validated structured parameters. Nothing in any email is ever executed as text."""
from __future__ import annotations

from email.message import Message

from sqlalchemy import insert, select, update

from ..config import settings
from ..db import emails, engine, kv_set, log_event, utcnow
from ..risk import rules as R
from . import client
from .parse import body_text, fallback_rule_parse, from_address, from_name, is_verified_assessor, parse_bytes, received_at



def _store(msg: Message, verified: bool, classification: str, action: str, detail: str, body: str) -> int:
    mid = (msg.get("Message-ID") or f"<nomid-{hash(msg.as_bytes()[:500])}>").strip()[:300]
    with engine().begin() as c:
        c.execute(insert(emails).values(
            message_id=mid, from_addr=from_address(msg)[0][:300], subject=(msg.get("Subject") or "")[:500],
            received_at=received_at(msg), verified=verified, classification=classification, action=action,
            detail=detail[:2000], body_excerpt=body[:600], reported=False))
        return c.execute(select(emails.c.id).where(emails.c.message_id == mid)).scalar()


def _seen(msg: Message) -> bool:
    mid = (msg.get("Message-ID") or "").strip()
    if not mid:
        return False
    with engine().begin() as c:
        return c.execute(select(emails.c.id).where(emails.c.message_id == mid[:300])).first() is not None


def _set(email_id: int, **vals) -> None:
    with engine().begin() as c:
        c.execute(update(emails).where(emails.c.id == email_id).values(**vals))


def _reply(msg: Message, text: str) -> None:
    s = settings()
    subj = msg.get("Subject") or "(no subject)"
    to = from_address(msg)[0]
    try:
        client.send(to, subj if subj.lower().startswith("re:") else f"Re: {subj}", text,
                    in_reply_to=msg.get("Message-ID"))
    except Exception as e:
        log_event("error", f"Reply to {to} failed: {type(e).__name__}", level="warn")


def status_snapshot() -> str:
    p = R.params()
    return (f"The rules in force now: at most {p['max_position_pct']:g}% in one stock, a {p['stop_loss_pct']:g}% stop-loss, "
            f"{p['cash_floor_pct']:g}% always kept in cash, every position sold within {p['max_hold_days']} trading days, "
            f"and new buying is {'on' if p['trading_enabled'] else 'paused'}.")


def _held(tickers: list[str]) -> set[str]:
    """Which of these tickers the pilot is actually holding (or has an order working for)."""
    from ..db import trades
    if not tickers:
        return set()
    want = {t.upper() for t in tickers}
    with engine().begin() as c:
        rows = c.execute(select(trades.c.ticker).where(trades.c.status.in_(["pending", "open", "closing"]))).all()
    return {r[0] for r in rows} & want


def _merge_exclusions(ch: dict, include_tickers: list[str], include_sectors: list[str]) -> None:
    """Emailed exclusions ADD to the current lists (a new 'avoid NVDA' must not drop an earlier 'avoid TSLA');
    only an explicit 'may trade X again' removes a name."""
    cur = R.params()
    for key, inc in (("excluded_tickers", {t.strip().upper() for t in include_tickers}),
                     ("excluded_sectors", {t.strip().lower() for t in include_sectors})):
        if key in ch or inc:
            norm = str.upper if key == "excluded_tickers" else str.lower
            merged = {norm(x) for x in (cur.get(key) or [])} | {norm(x) for x in (ch.get(key) or [])}
            ch[key] = sorted(merged - inc)


def interpret_change(subject: str, body: str) -> dict:
    """Returns {changes, close_all, unsupported, ambiguous, interpretation, parser}."""
    from ..analysis.llm import LLMUnavailable, extract_rule_change
    try:
        x = extract_rule_change(subject, body)
        ch = x.changes() if x.is_condition_change else {}
        _merge_exclusions(ch, x.include_tickers or [], x.include_sectors or [])
        return {"changes": ch, "close_all": x.close_all_positions,
                "close_tickers": [t.strip().upper() for t in (x.close_tickers or []) if t and t.strip()],
                "unsupported": x.unsupported_requests, "ambiguous": x.ambiguous,
                "interpretation": x.interpretation, "parser": "llm"}
    except LLMUnavailable as e:
        log_event("error", f"Rule-change LLM unavailable ({e}); using deterministic parser", level="warn")
    except Exception as e:
        log_event("error", f"Rule-change LLM error {type(e).__name__}; using deterministic parser", level="warn")
    from .parse import fallback_scope
    ch, close_all = fallback_rule_parse(f"{subject}\n{body}")
    close_tickers, design = fallback_scope(body)
    _merge_exclusions(ch, [], [])
    return {"changes": ch, "close_all": close_all, "close_tickers": [] if close_all else close_tickers, "unsupported": design,
            "ambiguous": not ch and not close_all and not close_tickers and not design,
            "interpretation": "Parsed with the deterministic fallback parser.", "parser": "regex"}


def handle_message(msg: Message) -> dict:
    s = settings()
    if _seen(msg):
        return {"skipped": "duplicate"}
    body = body_text(msg)
    subject = " ".join((msg.get("Subject") or "").split())    # unfold wrapped subjects
    from .prefs import instruction_senders
    verified, why = is_verified_assessor(msg, instruction_senders())
    sender = from_address(msg)[0]

    if not verified:
        eid = _store(msg, False, "external", "logged",
                     f"Not acted on: {why}. Logged and listed in the next report.", body)
        log_event("email", f"Email from {sender} logged, not acted on ({why})")
        # No auto-reply: the mailbox can be a personal inbox, and a spoofed sender must not get a response either.
        return {"verified": False, "why": why, "id": eid}

    # Verified assessor email.
    forbidden = R.forbidden_requests(f"{subject}\n{body}")
    parsed = interpret_change(subject, body)
    from ..config import EMAIL_RULE_KEYS
    out_of_scope = [k for k in parsed["changes"] if k not in EMAIL_RULE_KEYS]
    accepted, problems = R.validate_change({k: v for k, v in parsed["changes"].items() if k in EMAIL_RULE_KEYS})
    refused = forbidden + [u for u in parsed["unsupported"] if u] + \
        [f"system design: '{k}' cannot be changed by email" for k in out_of_scope]
    close_tickers = parsed.get("close_tickers") or []
    before = R.params()
    held = _held(close_tickers)
    action, classification = "logged", "assessor_message"
    eid = _store(msg, True, classification, "logged", "processing", body)
    adjusted: list[str] = []
    ambiguous_note = bool(parsed["ambiguous"])
    unclear = False
    if accepted or parsed["close_all"] or close_tickers:
        classification = "condition_change"
        from . import reply as RP0
        summary = RP0.summary_line(RP0.describe_changes(accepted, before),
                                   [{"ticker": t, "held": t in held} for t in close_tickers] if not parsed["close_all"] else [],
                                   bool(parsed["close_all"]))
        if parsed["close_all"]:
            kv_set("close_all_requested", {"email_id": eid, "at": utcnow().isoformat()})
        elif close_tickers:
            if held:
                kv_set("close_tickers_requested", {"tickers": sorted(held), "email_id": eid, "at": utcnow().isoformat()})
        new = R.apply_change(accepted, source=f"email from {sender}", summary=summary, email_id=eid,
                             email_subject=subject) if accepted else None
        action = "applied"
    elif parsed["ambiguous"] or (not accepted and not refused):
        classification = "unclear"
        action = "clarification_requested"
        unclear = True
    if problems:
        adjusted = [str(x) for x in problems]
    if refused and action == "logged":
        action = "refused"
    from . import reply as RP
    facts = {
        "name": RP.first_name(from_name(msg), sender), "unclear": unclear,
        "changes": RP.describe_changes(accepted, before),
        "closes": [{"ticker": t, "held": t in held} for t in close_tickers] if not parsed["close_all"] else [],
        "close_all": bool(parsed["close_all"]), "adjusted": adjusted, "refused": refused,
        "ambiguous": ambiguous_note and not unclear, "interpretation": parsed.get("interpretation") or "",
        "rules_now": status_snapshot(),
    }
    said = {"applied": "Applied", "refused": "Not done", "clarification_requested": "Asked for clarification",
            "logged": "Logged"}[action]
    detail = " ".join(x for x in [
        f"{said}." if action != "applied" else "Applied.",
        (RP.summary_line(facts["changes"], facts["closes"], facts["close_all"]) + ".") if (facts["changes"] or facts["closes"] or facts["close_all"]) else "",
        ("Adjusted to stay within safety limits: " + "; ".join(adjusted) + ".") if adjusted else "",
        ("Not done: " + "; ".join(refused) + ".") if refused else "",
        "I couldn't tell which rule to change, so nothing changed." if unclear else ""] if x)
    _set(eid, classification=classification, action=action, detail=detail)
    log_event("email", f"Assessor email '{subject[:80]}' -> {action}", data={"accepted": accepted, "refused": refused})
    _reply(msg, RP.compose(facts))
    return {"verified": True, "action": action, "accepted": accepted, "refused": refused, "id": eid}


def poll_inbox() -> dict:
    try:
        raws = client.fetch_unseen()
    except client.MailUnavailable as e:
        return {"error": str(e)}
    except Exception as e:
        log_event("error", f"Inbox poll failed: {type(e).__name__}", level="warn")
        return {"error": type(e).__name__}
    results = []
    for raw in raws:
        try:
            results.append(handle_message(parse_bytes(raw)))
        except Exception as e:
            log_event("error", f"Email processing error: {type(e).__name__}: {str(e)[:200]}", level="error")
    kv_set("last_inbox_poll", utcnow().isoformat())
    return {"processed": len(results), "results": results}
