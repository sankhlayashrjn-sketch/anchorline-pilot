# PLAN

Goal: a deployed, autonomous, safe news-driven paper-trading pilot that runs unattended 14–18 Dec 2026,
plus a three-view dashboard. Safety and a working live link beat breadth.

## Phases and verification

| # | Phase | Done when |
|---|---|---|
| 1 | Skeleton: config, DB, paper-only broker client | `/health` returns ok; G1 tests pass |
| 2 | Guardrails in `app/risk` as pure functions | unit tests for every guardrail pass |
| 3 | Sources (EDGAR, Alpaca news, PR Newswire, Business Wire, general RSS, Fed/BLS/BEA) | live fetch returns items with tickers |
| 4 | LLM extraction with strict schema + grounding + trust | injection tests pass; malformed output means no trade |
| 5 | Execution: entries, GTC stops, time/TP/stop exits, reconciliation | fake-broker tests: idempotent entry, stop attached, day-N exit, stop-out learning |
| 6 | Email: IMAP poll, sender verification, rule parser, replies | spoof/hidden/quoted/unsafe tests pass; genuine change applied |
| 7 | Daily report (HTML + text), quiet-day wording | report tests pass; real email received |
| 8 | Dashboard (React) – three views | screenshots of all views, desktop + phone, light + dark |
| 9 | Deploy (Vercel + Neon Postgres + GitHub heartbeat) | public URL opens; state in Postgres; ticks run on schedule |
| 10 | Dry run with paper keys: place and cancel a tiny order | order visible in Alpaca paper, then cancelled |

## Daily timeline (US Eastern; IST = ET + 10:30 in December)

| ET | IST | Job |
|---|---|---|
| every 5 min | | inbox poll (always before decisions) |
| 08:00 | 18:30 | pre-open analysis: fetch news since last run, shortlist, LLM extract, deterministic checks |
| 08:45 | 19:15 | daily email report (sent every pilot day, quiet days included) |
| 09:35–15:00 | 20:05–01:30 | execute approved proposals with live checks (entries) |
| 10:30, 12:30, 14:00 | 21:00, 23:00, 00:30 | intraday analysis runs |
| every 2 min while open | | monitor: fills, stops, take-profit, cap trims, reconciliation |
| 15:15 (early close −15 min) | 01:45 | forced time exits for positions at their deadline |
| 16:15 | 02:45 | end of day: reconcile, snapshot, expire proposals, learning already applied per close |
| 18 Dec 16:30 | 19 Dec 03:00 | final wrap-up report |
