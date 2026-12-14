"""Email settings the owner can change from the dashboard (key-protected).

Stored in the kv table so a change takes effect on the next send without a redeploy. Only non-secret values live
here; the mailbox address and app password stay in environment variables (G2). Sending is OFF until the owner turns
it on, and mail only ever goes to the approved recipients.
"""
from __future__ import annotations

import re

from ..config import settings
from ..db import kv_get, kv_set, log_event, utcnow

KEY = "mail_settings"
EMAIL = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
MAX_SENDERS = 5
MAX_RECIPIENTS = 10


def get() -> dict:
    s = settings()
    stored = kv_get(KEY) or {}
    return {
        "sending_enabled": bool(stored.get("sending_enabled", s.mail_send_enabled)),
        "recipients": list(stored.get("recipients", sorted(s.mail_allowed_recipients))),
        "paused": list(stored.get("paused", [])),   # approved but temporarily not emailed
        # Extra addresses whose (authenticated) emails may change pilot conditions, besides the assessor.
        "instruction_senders": list(stored.get("instruction_senders", [])),
        "updated_at": stored.get("updated_at"),
    }


def update(sending_enabled: bool | None = None, recipients: list[str] | None = None,
           paused: list[str] | None = None, instruction_senders: list[str] | None = None) -> dict:
    cur = get()
    if recipients is not None:
        clean, seen = [], set()
        for r in recipients:
            a = (r or "").strip().lower()
            if not EMAIL.match(a):
                raise ValueError(f"Not a valid email address: {r!r}")
            if a not in seen:
                seen.add(a)
                clean.append(a)
        if len(clean) > MAX_RECIPIENTS:
            raise ValueError(f"At most {MAX_RECIPIENTS} recipients")
        cur["recipients"] = clean
    if instruction_senders is not None:
        extra, seen = [], {settings().assessor_email}
        for r in instruction_senders:
            a = (r or "").strip().lower()
            if not EMAIL.match(a):
                raise ValueError(f"Not a valid email address: {r!r}")
            if a not in seen:
                seen.add(a)
                extra.append(a)
        if len(extra) > MAX_SENDERS:
            raise ValueError(f"At most {MAX_SENDERS} extra instruction senders")
        cur["instruction_senders"] = extra
    if paused is not None:
        cur["paused"] = sorted({(a or "").strip().lower() for a in paused})
    cur["paused"] = [a for a in cur.get("paused", []) if a in cur["recipients"]]  # drop pauses for removed addresses
    if sending_enabled is not None:
        cur["sending_enabled"] = bool(sending_enabled)
    cur["updated_at"] = utcnow().isoformat()
    kv_set(KEY, cur)
    paused_note = f", {len(cur['paused'])} paused" if cur["paused"] else ""
    if cur["instruction_senders"]:
        paused_note += f"; instructions accepted from the assessor + {len(cur['instruction_senders'])} more address(es)"
    log_event("rule_change", f"Email settings changed from the dashboard: sending "
                             f"{'ON' if cur['sending_enabled'] else 'OFF'}, {len(cur['recipients'])} approved recipient(s)"
                             f"{paused_note}")
    return cur


def instruction_senders() -> list[str]:
    """Addresses allowed to change pilot conditions by email. The assessor is always first and cannot be removed."""
    return [settings().assessor_email] + [a for a in get()["instruction_senders"] if a != settings().assessor_email]


def can_send_to(addr: str) -> tuple[bool, str]:
    p = get()
    if not p["sending_enabled"]:
        return False, "sending is switched off"
    a = (addr or "").strip().lower()
    if a not in p["recipients"]:
        return False, "recipient is not on the approved list"
    if a in p["paused"]:
        return False, "recipient is paused"
    return True, ""


def mask(addr: str | None) -> str | None:
    if not addr or "@" not in addr:
        return addr
    user, dom = addr.split("@", 1)
    return f"{user[0]}{'*' * max(len(user) - 1, 3)}@{dom}"
