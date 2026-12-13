# Anchorline Capital: News-Driven Paper-Trading Pilot

An autonomous system that reads public company news and filings, decides whether a specific event
justifies a short (≤ 3 trading days) long position in a US stock, trades it in an **Alpaca paper
account** ($100,000 of pretend money), learns which sources to trust, follows emailed changes to the
pilot's conditions from the assessor, emails a daily report, and shows everything on a live dashboard.

> Paper trading only. No real money. Not investment advice.

**The LLM proposes; deterministic code disposes.** Every limit is enforced in Python (`app/risk`),
unit-tested, and cannot be switched off by an email or by text inside a news article.

## Architecture

```mermaid
flowchart LR
  subgraph Sources
    E[SEC EDGAR 8-K] --> N
    A[Alpaca news API] --> N
    W[PR Newswire / Business Wire RSS] --> N
    G[CNBC / MarketWatch RSS] --> N
    M[Fed / BLS / BEA] -. context .-> R
  end
  N[Normalise + dedupe<br/>news_items] --> S[Shortlist<br/>ticker, not roundup, trust rank]
  S --> L[LLM extraction<br/>strict schema, untrusted-data wrapper]
  L --> C{Deterministic checks<br/>G9-G14}
  C -- rejected --> Log[(Activity log)]
  C -- approved --> X[Executor<br/>live risk checks G4-G8, G13, G16]
  X --> B[(Alpaca PAPER)]
  B --> Mon[Monitor: fills, GTC stops,<br/>TP, 3-day exit, reconcile]
  Mon --> T[Trust learning G27]
  I[IMAP inbox] --> V{Verified assessor?}
  V -- yes --> P[Rule parser + hard bounds] --> Rules[(Versioned rules)]
  V -- no --> Log
  Rules --> C & X & Mon
  R[Daily report] --> SMTP
  DB[(Postgres / SQLite)] --- API[FastAPI /api] --- UI[React dashboard]
```

One service: FastAPI + in-process APScheduler (`tick()` every minute) + Postgres (Neon) + the built
React SPA. An optional GitHub Actions heartbeat calls `/api/tick` every 5 minutes. Every job is keyed
by date (`runs.run_key`), so restarts and duplicate fires never repeat work; every order has a
deterministic `client_order_id`.

| Folder | Role |
|---|---|
| `app/sources` | EDGAR, Alpaca news, wires, general RSS, macro; visible-text extraction |
| `app/analysis` | Gemini Flash structured extraction (events, rule changes), cost tracking, daily cap |
| `app/risk` | All guardrails as pure functions; versioned rule set with hard bounds |
| `app/broker` | Alpaca paper client (paper-only), market calendar / trading-day counting |
| `app/engine` | Analysis runs, order execution, stops/exits, reconciliation, scheduler, alerts |
| `app/trust` | Source trust scores and learning |
| `app/mail` | SMTP/IMAP, sender verification, quoted/hidden-text stripping, rule-change handling |
| `app/reports` | Daily HTML + plain-text email |
| `app/ledger` | Read models for reports and dashboard |
| `app/web` | Dashboard API and demo data |
| `web/` | React + Vite + TypeScript dashboard (three views) |

## Guardrails

| # | Guardrail | Where |
|---|---|---|
| G1 | Paper endpoint only, checked at startup and on every call; account number must start `PA`; test fails if a live URL appears in code | `broker/alpaca.py`, `tests/test_paper_only.py` |
| G2 | Secrets only from env; `.env` ignored; pre-commit + CI secret scan | `config.py`, `.githooks/pre-commit`, `.github/workflows/ci.yml` |
| G3 | Kill switch: `TRADING_ENABLED` env, rule `trading_enabled`, auto-trip on negative cash | `engine/trading.py` |
| G4 | Max 10% per stock (entries ≤ 8%), counts holdings + pending orders; over-cap positions sold | `risk/guards.py` |
| G5 | Cash ≥ 10% of equity from live `cash` (never margin) incl. pending buys | `risk/guards.py` |
| G6 | Invested ≤ 80%, ≤ 10 open positions | `risk/guards.py`, `engine/trading.py` |
| G7 | 5% GTC protective stop after every fill (re-placed if missing); −3% daily drawdown halts entries | `engine/trading.py` |
| G8 | US equities, tradable, price ≥ $5, ≥ $20M avg dollar volume; long only | `risk/guards.py` |
| G9 | Proposal must have ticker, event, URL, time, source, direction, confidence, reason; URL returns 200 and mentions the ticker/company; malformed LLM output = no trade | `risk/guards.py`, `engine/analysis.py` |
| G10 | Concrete events only, ≤ 24h old, deduped per ticker/event/day | `engine/analysis.py` |
| G11-12 | LLM confidence × source trust ≥ 0.45; size 3–8% scaled by it | `risk/guards.py` |
| G13 | Skip if price is already > 8% above the price at news time | `risk/guards.py` |
| G14 | One position per ticker; 2-day cooldown after a stop-out | `risk/guards.py` |
| G15 | Exit by close of trading day 3 (entry = day 1) via Alpaca calendar; retries, then market + alert | `broker/calendar.py`, `engine/trading.py` |
| G16 | Nothing held past 18 Dec; entries 09:35–15:00 ET | `risk/guards.py` |
| G17 | Marketable limit orders; early closes handled | `risk/guards.py`, `engine/trading.py` |
| G18 | Run keys + deterministic `client_order_id`; state in DB | `db.py`, `engine/scheduler.py` |
| G19-20 | Fail-safe sources/LLM/broker; Alpaca is source of truth; orphan alert | `engine/trading.py` |
| G21 | Article cache, item cap per run, $3/day LLM cap, every call costed | `analysis/llm.py` |
| G22 | External text wrapped as untrusted data; structured output only | `analysis/llm.py` |
| G23 | Only exact assessor From with SPF/DKIM pass changes rules; quoted, forwarded, hidden HTML stripped | `mail/parse.py` |
| G24 | Changes become validated parameters within hard bounds; live/stop removal/secrets refused | `risk/rules.py`, `mail/handler.py` |
| G25 | Inbox polled every 5 min and before every decision; receipt confirmed by reply | `engine/scheduler.py` |
| G26 | Outgoing mail scrubbed of any configured secret; API never returns secrets | `mail/client.py` |
| G27 | Bounded trust (0.2–1.0) with prior and 6-trade smoother, logged per closed trade | `trust/scores.py` |

Defaults and reasoning: [DECISIONS.md](DECISIONS.md). Timeline: [PLAN.md](PLAN.md). Dashboard design: [DESIGN.md](DESIGN.md). API: [docs/API.md](docs/API.md).

## Run locally

```bash
python -m venv .venv && .venv/Scripts/pip install -r requirements.txt   # (bin/ on macOS/Linux)
cp .env.example .env        # fill in paper keys, mailbox, Gemini key
cd web && npm ci && npm run build && cd ..
.venv/Scripts/python -m uvicorn app.main:app --port 8000
```

Open http://localhost:8000 (add `?demo=1` for demo data). Tests: `python -m pytest -q`.

Useful commands:

```bash
python -m app.cli check          # verify paper account, calendar, sources, mail, LLM
python -m app.cli test-order     # place and cancel a 1-share limit order far from market (paper)
python -m app.cli analyse        # one analysis run now (no orders unless market open + approved)
python -m app.cli report --send  # build and send today's report
python -m app.cli tick           # one scheduler tick
```

## Deploy

**Vercel (production):** `vercel.json` builds the SPA into `web/dist` and serves the FastAPI app as one Python
function (`api/index.py`). Set the env vars from `.env.example` in the Vercel project (`DATABASE_URL` → Neon
Postgres, plus `CRON_SECRET`/`TICK_TOKEN`). The scheduler is driven by `.github/workflows/heartbeat.yml` (every
5 minutes; set repo variable `APP_URL` and secret `TICK_TOKEN`) with Vercel Cron as a backup.

**Always-on hosts:** the `Dockerfile` runs uvicorn with the in-process scheduler; `render.yaml` describes a Render service.

## Known limitations

- Sources that block automated readers (e.g. GlobeNewswire, some Benzinga article pages) cannot pass the
  "link resolves" check, so their news never triggers a trade.
- IEX quotes (free tier) are used for live prices; SIP bars (15-minute delayed) for volume and news-time price.
- Exits are limit orders that step down; a fast gap can fill a stop well below 5%.
- Family share is illustrative (7%); the brief does not define it.
- A rule change that tightens the hold period applies to open positions from the next monitor pass.
