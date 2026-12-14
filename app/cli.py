"""Operator commands. Usage: python -m app.cli {check|test-order|analyse|report [--send]|tick|poll}"""
from __future__ import annotations

import sys
import time

from .config import settings


def _b():
    from .engine.scheduler import broker
    return broker()


def check() -> None:
    s = settings()
    print("database:", s.database_url.split("@")[-1].split("?")[0] if "@" in s.database_url else s.database_url)
    try:
        a = _b().account()
        print(f"alpaca paper: OK account {a['account_number'][:4]}… equity ${float(a['equity']):,.2f} cash ${float(a['cash']):,.2f}")
        from .engine.trading import _cal_days
        print("calendar days loaded:", len(_cal_days(_b())))
        print("clock:", _b().clock())
    except Exception as e:
        print("alpaca: FAILED", type(e).__name__, str(e)[:200])
    print("llm key:", "set" if s.gemini_key else "MISSING", "| model", s.llm_model, "| cap $", s.llm_daily_cap)
    from .mail import prefs
    p = prefs.get()
    print("mail:", "set" if s.mail_user and s.mail_password else "MISSING", "| sending", "ON" if p["sending_enabled"] else "OFF",
          "| approved recipients:", len(p["recipients"]))


def test_order() -> None:
    """Prove connectivity: 1-share limit buy far below market, then cancel it."""
    b = _b()
    sym = "SPY"
    snap = b.snapshot(sym) or {}
    px = (snap.get("latestTrade") or {}).get("p") or 500
    o = b.submit_order(symbol=sym, qty="1", side="buy", type="limit", time_in_force="day",
                       limit_price=f"{round(px * 0.5, 2):.2f}", client_order_id=f"al-connectivity-{int(time.time())}")
    print("placed", o["id"], o["status"], "limit", o.get("limit_price"))
    time.sleep(2)
    b.cancel_order(o["id"])
    time.sleep(1)
    print("after cancel:", b.order(o["id"])["status"])


def main(argv: list[str]) -> None:
    cmd = argv[1] if len(argv) > 1 else "check"
    if cmd == "check":
        check()
    elif cmd == "test-order":
        test_order()
    elif cmd == "analyse":
        from .engine.analysis import analyse
        print(analyse(f"manual:{int(time.time())}", _b()))
    elif cmd == "report":
        from .reports.daily import build, send_daily
        if "--send" in argv:
            print(send_daily(_b(), f"manual:{int(time.time())}"))
        else:
            print(build(_b())["text"])
    elif cmd == "tick":
        from .engine.scheduler import tick
        print(tick())
    elif cmd == "poll":
        from .mail.handler import poll_inbox
        print(poll_inbox())
    else:
        print(__doc__)


if __name__ == "__main__":
    main(sys.argv)
