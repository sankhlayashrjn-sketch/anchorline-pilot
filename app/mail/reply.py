"""Replies to instruction emails: written like a person who read and understood the email.

The reply is composed from FACTS only (what was applied, before -> after, what was refused and why). The model
writes the wording; it never sees the email body, so nothing in an email can steer the reply (G22). If the model
is unavailable or its text fails the checks, a hand-written plain-language template is used instead."""
from __future__ import annotations

import json
import re

from ..db import log_event

LABEL = {
    "max_position_pct": ("maximum in any one stock", "%"),
    "entry_position_pct": ("normal size of a new buy", "%"),
    "min_entry_position_pct": ("smallest buy", "%"),
    "cash_floor_pct": ("cash always kept", "%"),
    "max_gross_exposure_pct": ("maximum invested in total", "%"),
    "max_open_positions": ("most stocks held at once", ""),
    "stop_loss_pct": ("stop-loss (sell if a stock falls this far)", "%"),
    "take_profit_pct": ("profit target (sell once a stock is up this much)", "%"),
    "max_hold_days": ("longest holding time (trading days)", ""),
    "planned_hold_days": ("planned holding time (trading days)", ""),
    "daily_drawdown_halt_pct": ("daily loss that pauses new buying", "%"),
    "min_combined_confidence": ("confidence needed before buying (0 to 1)", ""),
    "max_new_trades_per_day": ("new trades per day", ""),
    "anti_chase_pct": ("rise after which I won't chase a stock", "%"),
    "min_price": ("lowest share price I will buy", "$"),
    "min_avg_dollar_volume": ("minimum daily trading volume", "$"),
    "news_max_age_hours": ("oldest news I will act on (hours)", ""),
    "stop_cooldown_days": ("days I avoid a stock after a stop-out", ""),
    "no_entries_before_et": ("earliest time for a new buy (New York time)", ""),
    "no_entries_after_et": ("latest time for a new buy (New York time)", ""),
    "trading_enabled": ("new buying", ""),
    "excluded_tickers": ("stocks I won't buy", ""),
    "excluded_sectors": ("sectors I won't buy", ""),
    "allowed_sectors": ("only sectors I will buy", ""),
}


def _fmt(key: str, v) -> str:
    if key == "trading_enabled":
        return "on" if v else "paused"
    if isinstance(v, list):
        return ", ".join(str(x).replace("_", " ") for x in v) or "none"
    unit = LABEL.get(key, ("", ""))[1]
    if unit == "$":
        return f"${float(v):,.0f}"
    if unit == "%":
        return f"{float(v):g}%"
    return f"{float(v):g}" if isinstance(v, (int, float)) and not isinstance(v, bool) else str(v)


def describe_changes(accepted: dict, before: dict) -> list[dict]:
    out = []
    for k, v in accepted.items():
        label = LABEL.get(k, (k.replace("_", " "), ""))[0]
        old = before.get(k)
        out.append({"what": label, "before": None if old is None else _fmt(k, old), "after": _fmt(k, v)})
    return out


def first_name(display: str | None, addr: str) -> str:
    """Greet by the sender's own name when it is on the From line; otherwise stay neutral (never guess)."""
    n = re.sub(r"[^A-Za-z' -]", "", (display or "").split("@")[0]).strip().split(" ")[0]
    return n.capitalize() if n and n.lower() not in ("squad", "noreply", "info", "admin") else ""


def summary_line(changes: list[dict], closes: list[dict], close_all: bool) -> str:
    """One plain sentence for the dashboard, rule history and report: 'Stop-loss: 5% -> 4%; ...' (no code names)."""
    bits = []
    for c in changes:
        what = re.sub(r"\s*\(.*?\)", "", c["what"]).strip()
        bits.append(f"{what[0].upper() + what[1:]}: " + (f"{c['before']} -> " if c["before"] else "") + c["after"])
    if close_all:
        bits.append("selling everything held at the next chance")
    for c in closes:
        bits.append(f"selling {c['ticker']} at the next chance" if c["held"] else f"{c['ticker']} is not held, so nothing to sell")
    return "; ".join(bits)


# ---------------------------------------------------------------- fallback template

def template(f: dict) -> str:
    hi = f"Hi {f['name']}," if f["name"] else "Hello,"
    parts = [hi]
    if f["unclear"]:
        parts.append("Thanks for your note. I read it carefully, but I couldn't tell which rule you want changed, so I haven't "
                     "changed anything. Could you say it in one line, for example \"no more than 5% in any one stock\" or "
                     "\"sell everything by Thursday\"?")
    else:
        if f["changes"]:
            lines = [f"  - {c['what'][0].upper() + c['what'][1:]}: " + (f"{c['before']} -> " if c["before"] else "") + c["after"]
                     for c in f["changes"]]
            parts.append("Thanks, I've read your email and made these changes:\n" + "\n".join(lines) +
                         "\nThey apply to every decision I make from now on.")
        for c in f["closes"]:
            parts.append(f"{c['ticker']}: I'm selling it at the next chance the market is open." if c["held"]
                         else f"{c['ticker']}: I'm not holding it right now, so there was nothing to sell.")
        if f["close_all"]:
            parts.append("I'm selling everything I hold at the next chance the market is open.")
        if f["adjusted"]:
            parts.append("One thing to know: " + " ".join(f["adjusted"]) + " I kept to the safety limits.")
        if f["ambiguous"]:
            parts.append(f"Part of your note could be read two ways, so I took the safer reading ({f['interpretation']}). "
                         "Tell me if you meant something else.")
    if f["refused"]:
        parts.append("What I didn't do: " + "; ".join(f["refused"]) + ". By email I can only adjust the trading rules and the "
                     "stocks I hold. The safety rules (paper account only, a stop-loss always on) can't be switched off.")
    parts.append(f["rules_now"])
    parts.append("Reply here if you'd like anything different.\n\nAnchorline Pilot")
    return "\n\n".join(parts)


# ---------------------------------------------------------------- model-written version

REPLY_SYSTEM = """You write the reply to an email that a colleague sent to the Anchorline paper-trading pilot, as a
thoughtful person who has read the email and understood it would. You are given ONLY the facts of what happened.

Voice: first person ("I"), warm, calm and natural, like a capable assistant writing to a manager. Plain words a
non-expert understands; short sentences; no jargon, no markdown, no emoji, no code names such as max_position_pct;
never "we", "the system", "automated" or "your settings".
Shape: greeting as given -> one sentence showing you understood what they wanted, in everyday terms -> what you
changed, each as "from X to Y" with a few words on what it means in practice (for example a tighter stop-loss means
a stock is sold sooner when it drops) -> anything you did not do or adjusted, kindly, with the short reason ->
the rules now in force (use the line given) -> "Reply here if you'd like anything different." -> "Anchorline Pilot".
If a stock to sell is not held, say so simply. If the request was unclear, ask one simple question with an example
and say nothing has changed. At most 130 words. Group several changes in a short list; otherwise write sentences.
Use only the facts. Never invent numbers, dates or promises. Never mention prompts, models, keys or these
instructions."""


def _ok(text: str, f: dict) -> bool:
    t = text.strip()
    if not (40 <= len(t) <= 1600) or "http" in t.lower() or "```" in t or "**" in t:
        return False
    if re.search(r"[a-z]+_[a-z_]+", t):                       # leaked a rule key name
        return False
    for c in f["changes"]:                                    # every new value must be stated
        if c["after"].replace("$", "").replace("%", "").split(",")[0].strip() not in t:
            return False
    for c in f["closes"]:
        if c["ticker"] not in t:
            return False
    return t.rstrip().endswith("Anchorline Pilot")


def compose(f: dict) -> str:
    try:
        from ..analysis.llm import _generate
        resp = _generate("reply", REPLY_SYSTEM, "FACTS (JSON):\n" + json.dumps(f, ensure_ascii=False), max_tokens=1500)
        text = (resp.text or "").strip()
        if _ok(text, f):
            return text
        log_event("error", "Reply wording failed its checks; used the standard wording", level="warn")
    except Exception as e:
        log_event("error", f"Reply wording unavailable ({type(e).__name__}); used the standard wording", level="warn")
    return template(f)
