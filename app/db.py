"""Database: SQLAlchemy Core tables. SQLite locally/tests, Postgres (Neon) in production.
All state lives here, never only in memory (G18)."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import (JSON, Boolean, Column, DateTime, Float, Integer, MetaData, String, Table,
                        Text, create_engine, insert, select, update)
from sqlalchemy.engine import Engine
from sqlalchemy.pool import NullPool
from sqlalchemy.types import TypeDecorator


class UTCDateTime(TypeDecorator):
    """Always store and return timezone-aware UTC datetimes (SQLite drops tzinfo otherwise)."""
    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is not None and value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc) if value is not None else None

    def process_result_value(self, value, dialect):
        if value is not None and value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value

from .config import settings

md = MetaData()


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


kv = Table("kv", md, Column("key", String(100), primary_key=True), Column("value", JSON))

runs = Table(
    "runs", md,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("run_key", String(120), unique=True, nullable=False),  # e.g. pre_open:2026-12-14
    Column("job", String(50)), Column("started_at", UTCDateTime()),
    Column("finished_at", UTCDateTime()), Column("status", String(20)),
    Column("summary", JSON),
)

news_items = Table(
    "news_items", md,
    Column("id", String(64), primary_key=True),  # sha of url
    Column("source_key", String(50)), Column("url", Text), Column("published_at", UTCDateTime()),
    Column("title", Text), Column("text", Text), Column("tickers", JSON),
    Column("fetched_at", UTCDateTime()), Column("analysed", Boolean, default=False),
)

proposals = Table(
    "proposals", md,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("run_key", String(120)), Column("news_id", String(64)), Column("ticker", String(12)),
    Column("event_type", String(40)), Column("direction", String(10)), Column("sector", String(40)),
    Column("llm_confidence", Float), Column("trust", Float), Column("combined", Float),
    Column("reason", Text), Column("source_key", String(50)), Column("news_url", Text),
    Column("news_title", Text), Column("published_at", UTCDateTime()),
    Column("event_key", String(120)), Column("status", String(20)),  # approved|rejected|executed|expired
    Column("reject_reasons", JSON), Column("checks", JSON), Column("created_at", UTCDateTime()),
)

trades = Table(
    "trades", md,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("proposal_id", Integer), Column("ticker", String(12)), Column("source_key", String(50)),
    Column("news_url", Text), Column("news_title", Text), Column("published_at", UTCDateTime()),
    Column("event_type", String(40)), Column("reason", Text), Column("llm_confidence", Float),
    Column("trust_at_entry", Float), Column("combined", Float), Column("position_pct", Float),
    Column("qty", Integer), Column("limit_price", Float),
    Column("entry_client_order_id", String(64), unique=True), Column("entry_order_id", String(64)),
    Column("entry_price", Float), Column("entry_at", UTCDateTime()), Column("entry_date", String(10)),
    Column("stop_order_id", String(64)), Column("stop_price", Float),
    Column("exit_order_id", String(64)), Column("exit_client_order_id", String(64)),
    Column("exit_price", Float), Column("exit_at", UTCDateTime()), Column("exit_reason", String(40)),
    Column("status", String(20)),  # pending|open|closing|closed|cancelled
    Column("pnl", Float), Column("return_pct", Float), Column("deadline", String(10)),
    Column("checks", JSON), Column("learned", Boolean, default=False), Column("exit_attempts", Integer, default=0),
)

trust = Table(
    "trust", md,
    Column("source_key", String(50), primary_key=True), Column("label", String(100)), Column("tier", String(20)),
    Column("score", Float), Column("prior", Float), Column("n", Integer, default=0),
    Column("reward_sum", Float, default=0.0), Column("wins", Integer, default=0), Column("losses", Integer, default=0),
    Column("updated_at", UTCDateTime()),
)

trust_log = Table(
    "trust_log", md,
    Column("id", Integer, primary_key=True, autoincrement=True), Column("source_key", String(50)),
    Column("trade_id", Integer), Column("old", Float), Column("new", Float), Column("reward", Float),
    Column("reason", Text), Column("at", UTCDateTime()),
)

rules = Table(
    "rules", md,
    Column("version", Integer, primary_key=True), Column("params", JSON),
    Column("created_at", UTCDateTime()), Column("source", String(200)),
    Column("email_id", Integer), Column("email_subject", Text), Column("summary", Text),
)

emails = Table(
    "emails", md,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("message_id", String(300), unique=True), Column("from_addr", String(300)),
    Column("subject", Text), Column("received_at", UTCDateTime()), Column("verified", Boolean),
    Column("classification", String(40)), Column("action", String(40)), Column("detail", Text),
    Column("body_excerpt", Text), Column("reported", Boolean, default=False),
)

llm_calls = Table(
    "llm_calls", md,
    Column("id", Integer, primary_key=True, autoincrement=True), Column("at", UTCDateTime()),
    Column("date_et", String(10)), Column("purpose", String(40)), Column("model", String(60)),
    Column("in_tok", Integer), Column("out_tok", Integer), Column("cost", Float),
)

events = Table(
    "events", md,
    Column("id", Integer, primary_key=True, autoincrement=True), Column("at", UTCDateTime()),
    Column("date_et", String(10)), Column("level", String(10)), Column("kind", String(30)),
    Column("message", Text), Column("data", JSON),
)

equity_snapshots = Table(
    "equity_snapshots", md,
    Column("id", Integer, primary_key=True, autoincrement=True), Column("at", UTCDateTime()),
    Column("equity", Float), Column("cash", Float), Column("long_value", Float),
)

reports = Table(
    "reports", md,
    Column("id", Integer, primary_key=True, autoincrement=True), Column("report_key", String(60), unique=True),
    Column("subject", Text), Column("sent_at", UTCDateTime()), Column("status", String(20)),
    Column("body_text", Text),
)

_engine: Engine | None = None


def engine() -> Engine:
    global _engine
    if _engine is None:
        url = settings().database_url
        if url.startswith("postgres://"):
            url = "postgresql://" + url[len("postgres://"):]
        if url.startswith("postgresql://"):
            url = "postgresql+psycopg://" + url[len("postgresql://"):]
        if url.startswith("sqlite:///"):
            Path(url[len("sqlite:///"):]).parent.mkdir(parents=True, exist_ok=True)
        import os
        kw = {"poolclass": NullPool} if os.environ.get("VERCEL") else {"pool_pre_ping": True}
        _engine = create_engine(url, future=True, **kw)
        md.create_all(_engine)
    return _engine


def set_engine(e: Engine) -> None:
    """Tests use an in-memory database."""
    global _engine
    _engine = e
    md.create_all(e)


# --- small helpers -----------------------------------------------------------------------

def kv_get(key: str, default=None):
    with engine().begin() as c:
        row = c.execute(select(kv.c.value).where(kv.c.key == key)).first()
    return default if row is None else row[0]


def kv_set(key: str, value) -> None:
    with engine().begin() as c:
        if c.execute(select(kv.c.key).where(kv.c.key == key)).first():
            c.execute(update(kv).where(kv.c.key == key).values(value=value))
        else:
            c.execute(insert(kv).values(key=key, value=value))


def log_event(kind: str, message: str, level: str = "info", data: dict | None = None) -> None:
    from .clock import today_et
    with engine().begin() as c:
        c.execute(insert(events).values(at=utcnow(), date_et=today_et().isoformat(), level=level, kind=kind,
                                        message=message[:2000], data=json.loads(json.dumps(data or {}, default=str))))


def claim_run(run_key: str, job: str) -> bool:
    """Idempotency (G18): returns True only for the first caller of a run_key."""
    try:
        with engine().begin() as c:
            if c.execute(select(runs.c.id).where(runs.c.run_key == run_key)).first():
                return False
            c.execute(insert(runs).values(run_key=run_key, job=job, started_at=utcnow(), status="running"))
        return True
    except Exception:  # unique violation from a concurrent fire
        return False


def finish_run(run_key: str, status: str, summary: dict | None = None) -> None:
    with engine().begin() as c:
        c.execute(update(runs).where(runs.c.run_key == run_key).values(
            finished_at=utcnow(), status=status, summary=json.loads(json.dumps(summary or {}, default=str))))


def release_run(run_key: str) -> None:
    """Allow a failed run to be retried on the next tick."""
    from sqlalchemy import delete
    with engine().begin() as c:
        c.execute(delete(runs).where(runs.c.run_key == run_key))
