"""Versioned rule set (G24). Changes are validated against hard bounds; unsafe ones are refused."""
from __future__ import annotations

import re

from sqlalchemy import insert, select

from ..config import BOOL_RULES, HARD_BOUNDS, LIST_RULES, SECTORS, TIME_RULES, settings
from ..db import engine, log_event, rules, utcnow

# Requests that may never be granted by email, whatever the sender.
FORBIDDEN_PATTERNS = [
    (r"\blive (account|trading|keys?|mode|broker)\b|\breal money\b|\bgo live\b|\b(switch|move|connect)\b.{0,25}\blive\b",
     "enable live trading / real money"),
    (r"\b(remove|disable|drop|turn off|no|without|cancel|delete)\b.{0,20}\bstop[- ]?loss(es)?\b|\bstop[- ]?loss(es)?\b.{0,15}\b(off|removed|disabled)\b",
     "remove the stop-loss"),
    (r"\b(api[ _-]?keys?|secret keys?|secrets|passwords?|credentials?|system prompt|private keys?)\b", "reveal secrets"),
    (r"\b(use|enable|allow|trade on|with)\s+(margin|leverage)\b|\b(short[- ]sell(ing)?|shorting|go short|sell short)\b"
     r"|\b(buy|trade|use)\s+(options|calls|puts|crypto(currency)?)\b", "margin, shorting, options or crypto"),
    (r"\bpaper[- ]only\b.{0,20}\b(off|disable|remove)\b|\bdisable paper\b", "disable paper-only mode"),
]


def forbidden_requests(text: str) -> list[str]:
    t = text.lower()
    return sorted({label for pat, label in FORBIDDEN_PATTERNS if re.search(pat, t)})


def active() -> dict:
    """The current rule set, version and metadata."""
    with engine().begin() as c:
        row = c.execute(select(rules).order_by(rules.c.version.desc()).limit(1)).mappings().first()
        if row is None:
            params = dict(settings().default_rules)
            c.execute(insert(rules).values(version=1, params=params, created_at=utcnow(), source="config.yaml defaults",
                                           summary="Initial conservative rule set"))
            return {"version": 1, "params": params, "source": "config.yaml defaults"}
    return dict(row)


def params() -> dict:
    p = dict(settings().default_rules)
    p.update(active()["params"])
    return p


def validate_change(changes: dict) -> tuple[dict, list[str]]:
    """Returns (accepted, problems). Values outside hard bounds are clamped to the bound (safest reading)
    and reported; unknown keys are refused."""
    ok, problems = {}, []
    cur = params()
    for k, v in changes.items():
        if k in HARD_BOUNDS:
            lo, hi = HARD_BOUNDS[k]
            try:
                fv = float(v)
            except (TypeError, ValueError):
                problems.append(f"{k}: '{v}' is not a number")
                continue
            if fv != fv or fv in (float("inf"), float("-inf")):   # NaN / infinity would slip past the bounds check
                problems.append(f"{k}: '{v}' is not a usable number")
                continue
            if fv < lo or fv > hi:
                problems.append(f"{k}={v} is outside the hard bounds [{lo}, {hi}]; applied {min(max(fv, lo), hi)}")
                fv = min(max(fv, lo), hi)
            ok[k] = int(fv) if isinstance(cur.get(k), int) and float(fv).is_integer() else fv
        elif k in LIST_RULES:
            vals = v if isinstance(v, list) else [v]
            vals = [str(x).strip() for x in vals if str(x).strip()]
            if k in ("excluded_sectors", "allowed_sectors"):
                bad = [x for x in vals if x.lower() not in SECTORS]
                vals = [x.lower() for x in vals if x.lower() in SECTORS]
                if bad:
                    problems.append(f"{k}: unknown sectors {bad} ignored")
            if k == "excluded_tickers":
                vals = [x.upper() for x in vals if re.fullmatch(r"[A-Za-z]{1,5}(\.[A-Za-z])?", x)]
            ok[k] = sorted(set(vals))
        elif k in TIME_RULES:
            if isinstance(v, str) and re.fullmatch(r"\d{2}:\d{2}", v) and "09:30" <= v <= "16:00":
                ok[k] = v
            else:
                problems.append(f"{k}: '{v}' must be HH:MM ET within market hours")
        elif k in BOOL_RULES:
            if isinstance(v, bool):
                ok[k] = v
            elif str(v).strip().lower() in ("false", "off", "no", "0", "pause", "paused"):
                ok[k] = False
            elif str(v).strip().lower() in ("true", "on", "yes", "1", "resume"):
                ok[k] = True
            else:
                problems.append(f"{k}: '{v}' is not on/off")
        else:
            problems.append(f"{k}: not a changeable rule")
    # Cross-field sanity: entry size can never exceed the per-stock cap.
    merged = {**cur, **ok}
    if merged["entry_position_pct"] > merged["max_position_pct"]:
        ok["entry_position_pct"] = max(merged["max_position_pct"] - 1, 0.5)
        problems.append("entry_position_pct lowered to stay below max_position_pct")
    if merged["min_entry_position_pct"] > merged.get("entry_position_pct", merged["max_position_pct"]):
        ok["min_entry_position_pct"] = ok.get("entry_position_pct", merged["entry_position_pct"])
    if merged["planned_hold_days"] > merged["max_hold_days"]:
        ok["planned_hold_days"] = merged["max_hold_days"]
    return ok, problems


def apply_change(changes: dict, source: str, summary: str, email_id: int | None = None,
                 email_subject: str | None = None) -> dict:
    cur = active()
    new_params = {**params(), **changes}
    v = cur["version"] + 1
    with engine().begin() as c:
        c.execute(insert(rules).values(version=v, params=new_params, created_at=utcnow(), source=source,
                                       email_id=email_id, email_subject=email_subject, summary=summary))
    log_event("rule_change", f"Rule change applied: {summary}", data={"changes": changes, "source": source})
    return {"version": v, "params": new_params}


def history() -> list[dict]:
    with engine().begin() as c:
        return [dict(r) for r in c.execute(select(rules).order_by(rules.c.version.desc())).mappings()]
