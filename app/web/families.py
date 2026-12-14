"""Client families (owner-managed in Settings). Each family's share = amount invested / pooled baseline."""
from __future__ import annotations

import re

from ..config import settings
from ..db import kv_get, kv_set, log_event, utcnow

KEY = "families"
MAX_FAMILIES = 30


def _slug(name: str, taken: set[str]) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:40] or "family"
    slug, n = base, 2
    while slug in taken or slug == "demo":
        slug, n = f"{base}-{n}", n + 1
    return slug


def all_families() -> list[dict]:
    base = settings().pilot["baseline"]
    out = []
    for f in kv_get(KEY) or []:
        out.append({**f, "share_pct": round(f["invested"] / base * 100, 4)})
    return out


def save(items: list[dict]) -> list[dict]:
    """Replace the list. Each item: {id?, name, members?, invested}. Validates and assigns ids to new entries."""
    base = settings().pilot["baseline"]
    if len(items) > MAX_FAMILIES:
        raise ValueError(f"At most {MAX_FAMILIES} families")
    clean, taken = [], set()
    for it in items:
        name = (it.get("name") or "").strip()
        if not (1 <= len(name) <= 80):
            raise ValueError("Each family needs a name (up to 80 characters)")
        try:
            invested = float(it.get("invested"))
        except (TypeError, ValueError):
            raise ValueError(f"{name}: the amount invested must be a number")
        if not (invested > 0) or invested != invested or invested > base:
            raise ValueError(f"{name}: the amount invested must be between $1 and ${base:,.0f}")
        members = (it.get("members") or "").strip()[:200]
        fid = it.get("id") if it.get("id") and re.fullmatch(r"[a-z0-9-]{1,50}", it["id"]) and it["id"] not in taken \
            and it["id"] != "demo" else _slug(name, taken)
        taken.add(fid)
        clean.append({"id": fid, "name": name, "members": members, "invested": round(invested, 2)})
    total = sum(f["invested"] for f in clean)
    if total > base + 0.01:
        raise ValueError(f"Families add up to ${total:,.0f}, more than the ${base:,.0f} pooled portfolio")
    kv_set(KEY, clean)
    log_event("rule_change", f"Client families updated from Settings: {len(clean)} famil{'y' if len(clean) == 1 else 'ies'}, "
                             f"${total:,.0f} of ${base:,.0f} allocated", data={"at": utcnow().isoformat()})
    return all_families()


def find(fid: str) -> dict | None:
    fams = all_families()
    if fid == "demo":            # the brief's fixed link opens the first family
        return fams[0] if fams else None
    return next((f for f in fams if f["id"] == fid), None)
