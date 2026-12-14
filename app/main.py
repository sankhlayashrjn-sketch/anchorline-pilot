"""FastAPI service: dashboard API + SPA + in-process scheduler. Run: uvicorn app.main:app"""
from __future__ import annotations

import hmac
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .config import ROOT, settings
from .db import engine, kv_get
from .web.api import router

VERSION = "1.0.0"
DIST = ROOT / "web" / "dist"


@asynccontextmanager
async def lifespan(app: FastAPI):
    engine()
    from .risk.rules import active
    from .trust.scores import ensure_sources
    active(); ensure_sources()
    yield


app = FastAPI(title="Anchorline Pilot", version=VERSION, lifespan=lifespan, docs_url=None, redoc_url=None)
app.include_router(router)


@app.get("/health")
def health():
    db_ok = True
    try:
        kv_get("last_tick")
    except Exception:
        db_ok = False
    from .engine.trading import trading_allowed
    allowed, _ = trading_allowed() if db_ok else (False, "")
    return {"status": "ok" if db_ok else "degraded", "db": db_ok,
            "trading_enabled": allowed, "version": VERSION,
            "last_tick": kv_get("last_tick") if db_ok else None}


@app.api_route("/api/tick", methods=["GET", "POST"])
def external_tick(x_tick_token: str | None = Header(None), authorization: str | None = Header(None),
                  token: str | None = None):
    """External heartbeat (GitHub Actions / Vercel Cron) that triggers due jobs. Requires a shared token if set."""
    s = settings()
    supplied = x_tick_token or token or (authorization or "").removeprefix("Bearer ").strip()
    valid = [v for v in (s.tick_token, os.environ.get("CRON_SECRET")) if v]
    # Neon scheduled timer: its key lives only in the database (kv "timer_token"), never in code or chat.
    if supplied and valid:
        try:
            tt = (kv_get("timer_token") or {}).get("token")
            if tt:
                valid.append(tt)
        except Exception:
            pass
    if valid and not any(hmac.compare_digest(supplied, v) for v in valid):
        raise HTTPException(401, "bad token")
    from .engine.scheduler import tick
    return tick()


if DIST.exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.api_route("/{path:path}", methods=["GET", "HEAD"], include_in_schema=False)
    def spa(path: str):
        f = (DIST / path).resolve()
        if path and f.is_file() and DIST.resolve() in f.parents:
            return FileResponse(f)
        return FileResponse(DIST / "index.html")
else:
    @app.get("/", include_in_schema=False)
    def root():
        return JSONResponse({"status": "dashboard not built; run npm run build in web/"})
