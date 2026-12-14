"""Alert emails for critical problems (G15 escalation, G19 mismatches, kill switch). Rate-limited."""
from __future__ import annotations

from datetime import timedelta

from ..db import kv_get, kv_set, log_event, utcnow


def alert(title: str, detail: str) -> None:
    key = f"alert:{title}"
    last = kv_get(key)
    if last and utcnow().isoformat() < last:
        return
    kv_set(key, (utcnow() + timedelta(hours=2)).isoformat())
    log_event("error", f"ALERT {title}: {detail}", level="error")
    try:
        from ..mail import prefs
        from ..mail.client import send
        p = prefs.get()
        if not p["sending_enabled"]:
            return
        for to in [r for r in p["recipients"] if r not in p["paused"]]:
            send(to, f"[Anchorline Pilot ALERT] {title}",
                 f"{detail}\n\nThe system continues to run; exits and reporting are unaffected.\n\nAnchorline Pilot (automated)")
    except Exception as e:
        log_event("error", f"Alert email failed: {type(e).__name__}", level="warn")
