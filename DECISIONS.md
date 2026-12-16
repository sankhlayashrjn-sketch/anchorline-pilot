# DECISIONS

Assumptions and choices the brief leaves open. Each is conservative and configurable (`config.yaml`,
and for rules, by authenticated email within hard bounds in `app/config.py`).

## Trading rules

| Decision | Value | Why |
|---|---|---|
| Per-stock hard cap | 10% (brief) | Brief. Entries sized to max 8% so price drift does not breach 10%. Any position above the cap is sold in full on the next monitor pass (the simplest, safest "trim"). |
| Cash floor | 10% of equity, checked against live `cash` (not margin buying power) before every order, counting pending buys | "Never run out of cash"; margin is never used. |
| Gross exposure cap | 80% | Leaves room for the floor and for gaps. |
| Max open positions | 10 | Diversification; 10 × 8% = 80%. |
| Stop-loss | 5% below fill, GTC stop order placed right after the fill; re-placed if missing | One bad decision costs ≤ ~0.4% of the portfolio (8% × 5%), gaps aside. An email cannot remove it (bounds 1–10%). |
| Take-profit | +6% | Locks in a news move and frees capital for more trades. |
| Daily drawdown halt | −3% vs previous close | Stops new entries for the rest of the day; exits continue. |
| Confidence | LLM confidence × source trust ≥ 0.45 | A general-news item (trust 0.4) can never qualify alone. |
| Position size | 3% at the threshold rising linearly to 8% at combined confidence 0.85 | Size follows conviction, never above the cap. |
| Anti-chasing | Skip if price is > 8% above the price at news time (minute bar at publication, else prior close) | Avoids buying the top. |
| Liquidity | Price ≥ $5, 20-day average dollar volume ≥ $20M, Alpaca `tradable`, `us_equity` | No penny stocks, no illiquid names. |
| Long only | No shorting, margin, options or crypto | Brief's risk concern; also simpler to audit. |
| Max new trades/day | 6 | Enough to reach 20 completed trades in 5 days without forcing them. |
| Entry hours | 09:35–15:00 ET | Avoid the opening auction and leave time to exit the same day if needed. |
| Order type | Marketable limit (ask + 0.3%, day). Exits: limit at bid − 0.3% × attempt; 4th attempt market (liquid names only) + alert email | G17: never blind market orders on entry. |

## Holding period and counting

- **"Sold within 3 trading days"**: the entry day counts as day 1, so a Monday entry must be sold by the close of Wednesday. Trading days come from Alpaca's market calendar (weekends/holidays/early closes handled). The default *planned* exit is the close of day 2 (configurable, `planned_hold_days`), which recycles capital; the hard limit is day 3.
- **Forced exits** run from 15:15 ET (15 minutes before an early close), leaving 45 minutes of margin on the deadline day, regardless of thesis.
- **Late-window entries**: no position may be held past the pilot end (Fri 18 Dec). A Thursday entry is sold Friday; a Friday entry is sold by Friday 15:15–16:00 ET. Entries stop at 15:00 ET each day.
- **Completed trade** = one full round trip (buy filled, then sold). Only closed trades count toward the 20. The system never forces trades to hit 20; quiet days are allowed and reported with the reason.

## Sources and trust

| Source | Tier | Prior trust | Notes |
|---|---|---|---|
| SEC EDGAR 8-K (current filings feed) | official | 0.90 | Descriptive User-Agent as SEC requires; CIK → ticker via SEC's company_tickers.json. |
| PR Newswire (all + earnings feeds) | wire | 0.75 | Company press releases; ticker from "(NYSE: XYZ)". |
| Business Wire RSS | wire | 0.75 | Used if its feed returns items. |
| Alpaca news API (Benzinga) | aggregator | 0.60 | Ticker-tagged. |
| CNBC, MarketWatch RSS | general | 0.40 | Low trust; cannot clear the threshold alone. |
| Fed / BLS / BEA | official | — | Macro context only, never a single-stock trigger. |

GlobeNewswire answers HTTP 403 to automated readers, so it is not used: the system respects site blocks
and never disguises itself as a browser.

**Learning (G27)**: after each closed trade, reward = clip(0.5 + return / (2 × stop%), 0, 1); trust =
clip((6 × prior + Σ reward) / (6 + n), 0.2, 1.0). Six pseudo-trades of prior mean one trade moves a
score by at most about 0.07. Every update is logged with its reason and shown on the dashboard.

**Grounding (G9)**: a trade needs a news URL that returns HTTP 200 to our honest bot User-Agent and whose
visible text mentions the ticker or company. Sites that block bots therefore cannot trigger trades.

## Email

- Only `From: squad_1@pg27.mesaschool.co` (exactly one address, exact match) whose Authentication-Results
  show SPF or DKIM pass (and no DMARC fail) can change rules. Without auth headers we accept on address alone.
- Quoted replies, forwarded blocks and hidden HTML are removed before parsing. The LLM maps the email to
  a fixed schema of rule keys; a deterministic regex parser is the fallback. Values are clamped to hard
  bounds. Live trading, stop-loss removal, secrets, margin/shorting/options/crypto are always refused.
- Ambiguous changes: the conservative reading is applied and a clarification is requested by reply.
  "Close all positions" is honoured at the next market opportunity. "Pause trading" sets `trading_enabled=false`.
- Non-assessor emails: logged, listed in the next report as "received, not acted on", and answered once with a
  neutral acknowledgement (never to no-reply addresses or to mail that fails authentication).

## Other assumptions

- **Family share** (dashboard `/family`): client families are added in Settings with the amount each invested;
  a family's share = amount / $100,000 pool (the total can't exceed the pool). The Family tab has a picker, each
  family has its own link (`/family/<id>`), and the brief's `/family/demo` link opens the first family. This replaced
  the earlier single illustrative family (owner request, 14 Dec 2026).
- **Running cost**: LLM cost is measured per call from token usage; hosting is an estimate ($0.25/day); data is free.
- **LLM**: Google `gemini-3.8-flash` (low thinking level, temperature 0) with JSON-schema structured output validated by Pydantic, capped at $3/day (configurable). If the cap is hit,
  analysis stops and the report says so. A refusal or malformed output means no trade.
- **Kill switch**: `TRADING_ENABLED=false` (env) or rule `trading_enabled=false` stops new orders; reports and exits continue.
  It auto-trips if cash ever goes negative and clears at end of day once cash is positive.
- **Orphan positions** (held at Alpaca but not in the ledger): alert email, then sold at the next time-exit window since they have no news reason.
- **Hosting**: Vercel (serverless Python function for the API + static SPA) and Neon Postgres for all state. Serverless has
  no always-on process, so the scheduler is driven from outside: a GitHub Actions heartbeat calls `/api/tick` every 5
  minutes, and Vercel Cron calls it at the critical times each weekday as a backup (Hobby cron fires once a day per job,
  within the hour). Each tick has a 240 s budget; news analysis continues across ticks from a backlog. A Postgres advisory
  lock ensures only one tick runs at a time. Jobs are keyed by date, so late or duplicate ticks are safe. Time exits start
  at 15:15 ET so a late heartbeat still has 45 minutes to sell before the close.

## Mailbox privacy (13 Dec 2026)
- The system mailbox is the team member's own school inbox, so the system **only opens unread emails from the
  assessor address** (`squad_1@pg27.mesaschool.co`). It never opens, stores, marks read or replies to anyone else's
  mail. Each assessor email still has its sender authentication checked (G23), so a spoofed "From" is still refused.
- **No automatic replies** to anyone other than the verified assessor.
- The dashboard and reports list only assessor emails. Trade-off: other emails are not logged as "received,
  not acted on". In a personal inbox, logging them would expose private mail on a public page.
- **Outgoing mail is off by default** (`MAIL_SEND_ENABLED=false`). Even when it is on, mail goes only to addresses
  in `MAIL_ALLOWED_RECIPIENTS`. Anything else is refused before SMTP is touched. Reports are still built and
  stored, and shown in the database and on the dashboard, but they are emailed only after the owner turns sending on.
- **Settings page (`/settings`)**: the owner can switch sending on or off and edit the approved recipients without a
  redeploy. (Originally protected by `ADMIN_KEY`; see the later "Settings unlocked" entry.)
  Wrong keys are rate-limited to 10 an hour. Anyone can open the page, but addresses are masked unless it is unlocked. The
  mailbox address and password are never editable on the web; they stay in env vars (G2). Each change is logged.
- **Trading budget (owner setting)**: Settings → Trading budget sets the most money that may be invested in
  total at once (open positions + open buy orders), for "today only" (that US trading date) or "every day" until
  removed. Owner set $100 for Mon 14 Dec 2026 as a test run. Whole shares, so a stock whose one share costs more
  than what is left is skipped; the usual minimum position size is waived under a budget; every other guardrail
  still applies. Stored in `kv` (`test_cap`), checked in sizing and again in the final pre-order check.
- **Paused recipients**: an approved address can be paused in Settings; it gets no email until resumed.
- **Timer moved to Neon (14 Dec 2026)**: GitHub's 5-minute schedule ran only about once every few hours, and
  Vercel's Hobby plan allows only daily crons. A tiny Neon Function (`deploy/neon-timer/index.mjs`, slug
  `pilottimer`) now calls `/api/tick` every 5 min, 07:00–16:55 ET on weekdays, and every 30 min at other times
  (for the assessor inbox). Its key is a dedicated random token stored only in the database (`kv.timer_token`),
  so no secret sits in code, Neon config or chat. GitHub and the Vercel crons remain as backups; the advisory
  lock means overlapping ticks are harmless.
- **Instruction senders (owner setting)**: Settings lists the addresses whose authenticated (SPF/DKIM) emails may
  change pilot conditions. The assessor is always included and cannot be removed; up to 5 more can be added.
  Only mail from these addresses is ever opened. G24's forbidden changes stay forbidden for every sender.
- **Settings unlocked (owner, 14 Dec 2026)**: at the owner's request the admin key was removed, so anyone with
  the dashboard link can change the trading budget, email recipients and instruction senders, and the addresses
  are shown in full. Accepted trade-off for a paper pilot with a private link. Hard guardrails are untouched:
  paper only, stop-loss, hard limits, and the G24 forbidden requests apply to every email from every sender.
- **Email scope (owner, 14 Dec 2026)**: instruction emails (assessor or approved senders) may change only
  trading rules and thresholds (position size, stop-loss, hold days, exposure, cash floor, confidence, entry
  window, excluded/allowed stocks and sectors, pause/resume) and act on positions held (sell one, several or
  all). Anything about the system design (news sources, AI model, schedules, reports, email settings, dashboard,
  code) is refused and listed in the reply and the daily report. Enforced twice: in the AI prompt and in code
  (`EMAIL_RULE_KEYS`), so a mis-read email still cannot change anything else.
- **Rules stress test (14 Dec 2026)**: `evals/rules_eval.py` runs 36 emails (normal, out-of-bounds, forbidden,
  system-design, injection, spoofed senders) through the real inbox handler with Gemini and with the fallback
  parser, checking invariants after every email. Gaps found and fixed: holding period could be set to 5 days by
  email (hard bound now 1-3, per the brief); a new exclusion replaced earlier ones (now additive, removal only on
  an explicit "may trade X again"); "NaN"/infinity slipped past bounds; the text "false" read as true for
  pause/resume; the fallback parser missed several common phrasings. Result: 36/36 on both parsers, plus a
  5,000-case fuzz test of rule changes in the unit suite. Rule version numbers were removed from the dashboard,
  replies and report (owner request).
- **Human-sounding email replies (16 Dec 2026)**: replies to instruction emails are now written like a person who
  read the email: a greeting by the sender's own name (never guessed), what was understood, each change as
  "from X to Y" with what it means, anything not done and why, the rules now in force. The model writes the wording
  from FACTS only (it never sees the email body, so an email cannot steer the reply, G22); the text is checked
  (new values stated, no links, no rule codes) and a hand-written plain template is used if it fails or the
  model is down. "Sell X" for a stock not held says so and queues nothing. Code: `app/mail/reply.py`.
- **Closing summary email + plain rule-change wording (16 Dec 2026)**: (1) After the US close (right after the
  16:15 ET end-of-day run, once per day) the system emails a plain-language account of the day: result, what it
  bought and sold and why, what it holds overnight with sell-by dates, what it screened and why ideas were
  skipped, rule changes and instructions, learning, cost, tomorrow. Same gates as every email (sending on,
  approved and unpaused recipients). (2) Rule changes are recorded in plain words everywhere (dashboard history,
  inbox, activity log, reports): "Stop-loss: 5% -> 4%", not `stop_loss_pct = 4.0`. Code: `app/reports/closing.py`,
  `app/mail/reply.py::summary_line`.
