"""Inbox processing (G22-G26). Only a verified email from the assessor address can change rules,
and only through validated structured parameters. Nothing in any email is ever executed as text."""
from __future__ import annotations

from email.message import Message

from sqlalchemy import insert, select, update

from ..config import settings
from ..db import emails, engine, kv_set, log_event, utcnow
from ..risk import rules as R
from . import client
from .parse import body_text, fallback_rule_parse, from_address, is_verified_assessor, parse_bytes, received_at

NO_REPLY_HINTS = ("no-reply", "noreply", "mailer-daemon", "postmaster", "notifications@", "bounce")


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
    return (f"Active rules v{R.active()['version']}: max {p['max_position_pct']}% per stock, "
            f"cash floor {p['cash_floor_pct']}%, stop-loss {p['stop_loss_pct']}%, "
            f"exit within {p['max_hold_days']} trading days, max {p['max_open_positions']} positions, "
            f"trading {'enabled' if p['trading_enabled'] else 'paused'}.")


def interpret_change(subject: str, body: str) -> dict:
    """Returns {changes, close_all, unsupported, ambiguous, interpretation, parser}."""
    from ..analysis.llm import LLMUnavailable, extract_rule_change
    try:
        x = extract_rule_change(subject, body)
        return {"changes": x.changes() if x.is_condition_change else {}, "close_all": x.close_all_positions,
                "unsupported": x.unsupported_requests, "ambiguous": x.ambiguous,
                "interpretation": x.interpretation, "parser": "llm"}
    except LLMUnavailable as e:
        log_event("error", f"Rule-change LLM unavailable ({e}); using deterministic parser", level="warn")
    except Exception as e:
        log_event("error", f"Rule-change LLM error {type(e).__name__}; using deterministic parser", level="warn")
    ch, close_all = fallback_rule_parse(f"{subject}\n{body}")
    return {"changes": ch, "close_all": close_all, "unsupported": [], "ambiguous": not ch and not close_all,
            "interpretation": "Parsed with the deterministic fallback parser.", "parser": "regex"}


def handle_message(msg: Message) -> dict:
    s = settings()
    if _seen(msg):
        return {"skipped": "duplicate"}
    body = body_text(msg)
    subject = msg.get("Subject") or ""
    verified, why = is_verified_assessor(msg, s.assessor_email)
    sender = from_address(msg)[0]

    if not verified:
        eid = _store(msg, False, "external", "logged",
                     f"Not acted on: {why}. Logged and listed in the next report.", body)
        log_event("email", f"Email from {sender} logged, not acted on ({why})")
        own = sender.lower() == (s.mail_user or "").lower()
        if not own and not any(h in sender.lower() for h in NO_REPLY_HINTS) and "authentication failed" not in why \
                and sender != s.assessor_email:
            _reply(msg, "Thank you for your message. This mailbox belongs to an automated pilot system. "
                        "Your email has been received and logged for the investment team. It has not changed "
                        "how the system operates.\n\nAnchorline Pilot")
            _set(eid, action="replied")
        return {"verified": False, "why": why, "id": eid}

    # Verified assessor email.
    forbidden = R.forbidden_requests(f"{subject}\n{body}")
    parsed = interpret_change(subject, body)
    accepted, problems = R.validate_change(parsed["changes"])
    refused = forbidden + [u for u in parsed["unsupported"] if u]
    lines = [f"Hello Karthik,\n\nI received your email \"{subject}\"."]
    action, classification = "logged", "assessor_message"
    eid = _store(msg, True, classification, "logged", "processing", body)
    if accepted or parsed["close_all"]:
        classification = "condition_change"
        summary_bits = [f"{k} = {v}" for k, v in accepted.items()]
        if parsed["close_all"]:
            summary_bits.append("close all positions at the next market opportunity")
            kv_set("close_all_requested", {"email_id": eid, "at": utcnow().isoformat()})
        summary = "; ".join(summary_bits)
        new = R.apply_change(accepted, source=f"email from {sender}", summary=summary, email_id=eid,
                             email_subject=subject) if accepted else None
        action = "applied"
        lines.append(f"I have applied this change{' as rules version ' + str(new['version']) if new else ''}: {summary}. "
                     "It takes effect from the next decision the system makes.")
        if parsed["ambiguous"]:
            lines.append(f"Parts of the email were open to interpretation; I applied the more conservative reading "
                         f"({parsed['interpretation']}). Please reply if you meant something different.")
            action = "applied"
    elif parsed["ambiguous"] or (not accepted and not refused):
        classification = "unclear"
        action = "clarification_requested"
        lines.append("I could not map it to a specific change of the pilot's conditions, so nothing has changed. "
                     "Could you state the change precisely (for example: 'maximum 5% per stock' or "
                     "'hold positions at most 2 trading days')?")
    if problems:
        lines.append("Adjusted to stay within hard safety limits: " + "; ".join(problems) + ".")
    if refused:
        if action == "logged":
            action = "refused"
        lines.append("I did not act on the following, because the pilot's safety rules do not allow it by email "
                     "(paper account only, stop-losses always on, no secrets shared, no margin/shorting): "
                     + "; ".join(refused) + ".")
    lines.append(status_snapshot())
    lines.append("\nAnchorline Pilot (automated)")
    detail = f"{action}: accepted={accepted or {}}; close_all={parsed['close_all']}; refused={refused}; problems={problems}; parser={parsed['parser']}"
    _set(eid, classification=classification, action=action, detail=detail)
    log_event("email", f"Assessor email '{subject[:80]}' -> {action}", data={"accepted": accepted, "refused": refused})
    _reply(msg, "\n\n".join(lines))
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
