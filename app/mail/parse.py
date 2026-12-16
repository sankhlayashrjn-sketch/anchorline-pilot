"""Email parsing and sender verification (G22, G23). Pure functions, unit-tested."""
from __future__ import annotations

import email
import re
from email.message import Message
from email.utils import getaddresses, parsedate_to_datetime
from datetime import datetime, timezone

from ..sources.feeds import html_text

QUOTE_MARKERS = [
    re.compile(r"^\s*On .{0,200}wrote:\s*$", re.I | re.M),
    re.compile(r"^\s*-{2,}\s*Original Message\s*-{2,}", re.I | re.M),
    re.compile(r"^\s*-{2,}\s*Forwarded message\s*-{2,}", re.I | re.M),
    re.compile(r"^\s*Begin forwarded message:", re.I | re.M),
    re.compile(r"^\s*From:\s.+\n\s*(Sent|Date):\s", re.I | re.M),
    re.compile(r"^_{10,}\s*$", re.M),
]


def from_address(msg: Message) -> tuple[str, int]:
    """(lowercased address, number of From addresses)."""
    addrs = getaddresses(msg.get_all("From", []))
    addrs = [a for _, a in addrs if a]
    return (addrs[0].lower().strip() if addrs else ""), len(addrs)


def from_name(msg: Message) -> str:
    """Display name on the first From address (may be empty)."""
    names = getaddresses(msg.get_all("From", []))
    return (names[0][0] or "").strip() if names else ""


def auth_status(msg: Message) -> dict:
    """Reads Authentication-Results added by the receiving server (e.g. Gmail)."""
    res = " ".join(msg.get_all("Authentication-Results", []) or []).lower()
    if not res:
        return {"present": False, "spf": None, "dkim": None, "dmarc": None}
    def val(k):
        m = re.search(rf"\b{k}=(\w+)", res)
        return m.group(1) if m else None
    return {"present": True, "spf": val("spf"), "dkim": val("dkim"), "dmarc": val("dmarc")}


def is_verified_assessor(msg: Message, assessor: str | list[str]) -> tuple[bool, str]:
    """True only for a single From address on the approved list whose SPF/DKIM checks pass (G23)."""
    allowed = [assessor.lower()] if isinstance(assessor, str) else [a.lower() for a in assessor]
    addr, n = from_address(msg)
    if n != 1:
        return False, "multiple or missing From addresses"
    if addr not in allowed:
        return False, f"sender {addr or '(none)'} is not an approved instruction sender"
    a = auth_status(msg)
    if a["present"]:
        if a["dmarc"] == "fail" or a["spf"] in ("fail", "softfail") and a["dkim"] != "pass":
            return False, f"authentication failed (spf={a['spf']}, dkim={a['dkim']}, dmarc={a['dmarc']})"
        if a["dkim"] != "pass" and a["spf"] != "pass":
            return False, f"neither SPF nor DKIM passed (spf={a['spf']}, dkim={a['dkim']})"
        return True, f"approved sender, spf={a['spf']}, dkim={a['dkim']}"
    return True, "approved sender (no authentication headers available)"


def body_text(msg: Message) -> str:
    """The sender's own visible words: text/plain preferred, HTML reduced to visible text,
    quoted and forwarded material removed."""
    plain, html = None, None
    for part in (msg.walk() if msg.is_multipart() else [msg]):
        if part.get_content_maintype() == "multipart" or part.get("Content-Disposition", "").startswith("attachment"):
            continue
        ctype = part.get_content_type()
        try:
            payload = part.get_payload(decode=True)
            text = payload.decode(part.get_content_charset() or "utf-8", errors="replace") if payload else ""
        except Exception:
            continue
        if ctype == "text/plain" and plain is None:
            plain = text
        elif ctype == "text/html" and html is None:
            html = text
    text = plain if plain is not None else html_text(html or "")
    return strip_quoted(text)


def strip_quoted(text: str) -> str:
    cut = len(text)
    for pat in QUOTE_MARKERS:
        m = pat.search(text)
        if m:
            cut = min(cut, m.start())
    text = text[:cut]
    lines = [ln for ln in text.splitlines() if not ln.lstrip().startswith(">")]
    return "\n".join(lines).strip()


def received_at(msg: Message) -> datetime:
    try:
        d = parsedate_to_datetime(msg.get("Date"))
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except Exception:
        return datetime.now(timezone.utc)


def parse_bytes(raw: bytes) -> Message:
    return email.message_from_bytes(raw)


# --- deterministic fallback parser, used if the LLM is unavailable -------------------------

SECTOR_WORDS = {
    "tech": "technology", "technology": "technology", "healthcare": "healthcare", "health care": "healthcare",
    "pharma": "healthcare", "biotech": "healthcare", "bank": "financials", "financial": "financials",
    "energy": "energy", "oil": "energy", "utilities": "utilities", "real estate": "real_estate",
    "retail": "consumer_discretionary", "consumer": "consumer_discretionary", "industrial": "industrials",
    "materials": "materials", "mining": "materials", "media": "communication_services",
    "telecom": "communication_services",
}


def fallback_rule_parse(text: str) -> tuple[dict, bool]:
    """Returns (changes, close_all). Conservative regexes for common condition changes."""
    t = text.lower()
    ch: dict = {}
    num = r"(\d+(?:\.\d+)?)"
    m = re.search(rf"{num}\s*%\s*(?:max(?:imum)?\s*)?(?:per|a|each|in any one|for any one)\s*(?:stock|position|name|ticker)", t) \
        or re.search(rf"(?:max(?:imum)?|cap|limit|no (?:single )?stock|no position).{{0,40}}?(?:position|per stock|single stock|any (?:one )?stock|of the portfolio).{{0,25}}?{num}\s*%", t) \
        or re.search(rf"(?:position|per stock|single stock)s?.{{0,30}}?(?:to|at|of|max(?:imum)?|cap(?:ped)?(?: at)?)\s*{num}\s*%", t)
    if m:
        ch["max_position_pct"] = float(m.group(1))
    m = re.search(rf"stop[- ]?loss(?:es)?.{{0,30}}?{num}\s*%", t)
    if m:
        ch["stop_loss_pct"] = float(m.group(1))
    m = re.search(r"hold.{0,40}?(?:max(?:imum)?|no more than|at most|up to|within)?\s*(\d)\s*(?:trading )?days?", t)
    if m:
        ch["max_hold_days"] = int(m.group(1))
    m = re.search(rf"cash.{{0,40}}?{num}\s*%", t) or re.search(rf"{num}\s*%.{{0,40}}?\bin cash\b", t)
    if m:
        ch["cash_floor_pct"] = float(m.group(1))
    m = re.search(r"(?:max(?:imum)?|no more than|at most|limit(?: of)?)\s*(\d+)\s*(?:new )?trades?\s*(?:per|a|each)\s*day", t)
    if m:
        ch["max_new_trades_per_day"] = int(m.group(1))
    m = re.search(r"(?:max(?:imum)?|no more than|at most)\s*(\d+)\s*(?:open )?positions", t)
    if m:
        ch["max_open_positions"] = int(m.group(1))
    m = re.search(rf"(?:exposure|invested).{{0,30}}?{num}\s*%", t)
    if m:
        ch["max_gross_exposure_pct"] = float(m.group(1))
    excl = []
    for w, s in SECTOR_WORDS.items():
        if re.search(rf"(?:no|avoid|exclude|stop trading|don't trade|do not trade|not trade)\b.{{0,30}}\b{w}", t):
            excl.append(s)
    if excl:
        ch["excluded_sectors"] = sorted(set(excl))
    m = re.findall(r"(?i:avoid|exclude|do not (?:buy|trade)|don't (?:buy|trade)|no)\s+\$?([A-Z]{2,5})\b", text)
    tick = [x for x in m if x.isupper() and x not in {"AI", "US", "ET", "IST", "NO"}]
    if tick:
        ch["excluded_tickers"] = sorted(set(tick))
    if re.search(r"\b(pause|halt|suspend|stop)\s+(all\s+)?(new\s+)?trading\b", t):
        ch["trading_enabled"] = False
    elif re.search(r"\b(resume|restart|re-enable)\s+trading\b", t):
        ch["trading_enabled"] = True
    m = re.search(r"(?:no new (?:entries|trades|buys|positions)|stop (?:buying|entering)|don't buy|do not buy)\s*(?:anything\s*)?after\s+(\d{1,2})(?::(\d{2}))?\s*(am|pm|a\.m\.|p\.m\.)?", t)
    if m:
        h, mi = int(m.group(1)), int(m.group(2) or 0)
        if (m.group(3) or "").startswith("p") and h < 12:
            h += 12
        ch["no_entries_after_et"] = f"{h:02d}:{mi:02d}"
    close_all = bool(re.search(r"\b(close|sell|liquidate|exit)\s+(all|every|everything)\b", t))
    return ch, close_all


SYSTEM_DESIGN_WORDS = [
    (r"news ?source|data ?source|sec filings|edgar|benzinga|press wires?|rss|feeds?\b", "news or data sources"),
    (r"\b(ai|llm|gpt|gemini|claude|model|prompt)\b", "the AI model or prompts"),
    (r"\b(report|email|recipient|mailbox|inbox|cc|bcc)\b.{0,40}\b(time|send|add|remove|address|recipient|at \d)", "reports or email settings"),
    (r"\b(dashboard|ui|colou?rs?|theme|website|page)\b", "the dashboard"),
    (r"\b(schedule|every \d+ (?:minutes?|seconds?)|cron|timer|heartbeat|server|code|database|deploy)\b", "schedules or infrastructure"),
]


def fallback_scope(text: str) -> tuple[list[str], list[str]]:
    """Fallback for the LLM: (tickers to sell now, system-design requests to refuse)."""
    close = re.findall(r"(?i:sell|close|exit|dump)\s+(?i:our\s+|the\s+|my\s+)?\$?([A-Z]{1,5})\b", text)
    close = sorted({x for x in close if x not in {"ALL", "AI", "US", "ET", "IST", "THE", "OUR"}})
    t = text.lower()
    design = [f"system design: {label} cannot be changed by email" for pat, label in SYSTEM_DESIGN_WORDS if re.search(pat, t)]
    return close, design
