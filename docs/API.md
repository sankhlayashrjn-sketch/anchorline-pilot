# Dashboard API contract

All endpoints are public, read-only GET, JSON. No secrets, keys, prompts or email bodies from
non-assessor senders are ever returned. Money is USD as numbers (2 dp), percentages are numbers
in percent units (e.g. `8.5` means 8.5%). Times are ISO-8601 UTC strings.

Every endpoint accepts `?demo=1` to return clearly-labelled demo data. When the pilot has no real
trades yet, the server returns real account data and `demo: false`; the UI offers a "Show demo
data" toggle that adds `?demo=1`.

## Types (TypeScript)

```ts
type Level = "ok" | "warn" | "breach";

interface Meta { demo: boolean; as_of: string; pilot: { start: string; end: string; day_index: number | null; days_total: number } }

interface Market { is_open: boolean; next_open: string | null; next_close: string | null }

interface Alert { id: string; level: "info" | "warn" | "critical"; title: string; detail: string; at: string }

interface Account { equity: number; cash: number; long_market_value: number; last_equity: number; baseline: number }

interface Hero {
  equity: number; baseline: number;
  pnl_total: number; pnl_total_pct: number;
  pnl_day: number; pnl_day_pct: number;
  win_rate_pct: number | null;          // null until first closed trade
  completed_trades: number; target_trades: number;  // target 20
  open_positions: number;
}

interface EquityPoint { t: string; equity: number }
interface TradeMarker { t: string; trade_id: number; side: "buy" | "sell"; ticker: string; price: number }

interface GuardrailCheck { name: string; passed: boolean; detail: string }

interface Trade {
  id: number; ticker: string; side: "long";
  status: "pending" | "open" | "closing" | "closed" | "cancelled";
  qty: number;
  entry_price: number | null; entry_at: string | null;
  exit_price: number | null; exit_at: string | null;
  exit_reason: string | null;          // "time_exit" | "stop_loss" | "take_profit" | "rule_change" | "trim" | "pilot_end" ...
  pnl: number | null; return_pct: number | null;  // realised when closed, unrealised when open
  hold_days: number;                   // trading days held so far
  deadline: string | null;             // date (YYYY-MM-DD) it must be sold by
  event_type: string;                  // earnings | guidance | filing_8k | deal | regulatory | contract | management | other
  source: string;                      // source key, e.g. "sec_edgar"
  source_label: string;                // "SEC EDGAR 8-K"
  news_title: string; news_url: string; news_published_at: string;
  reason: string;                      // plain-English written reason
  llm_confidence: number;              // 0..1
  trust_at_entry: number;              // 0..1
  combined_confidence: number;         // 0..1
  position_pct_at_entry: number | null;
  stop_price: number | null;
  entry_order_id: string | null; entry_client_order_id: string | null;
  exit_order_id: string | null; stop_order_id: string | null;
  checks: GuardrailCheck[];            // guardrails that passed at entry
}

interface Gauge { key: string; label: string; value: number; limit: number; unit: "%" | "count"; level: Level; direction: "max" | "min"; help: string }

interface Position {
  ticker: string; qty: number; market_value: number; weight_pct: number;
  unrealized_pl: number; unrealized_plpc: number;
  days_held: number; days_left: number; deadline: string; trade_id: number | null;
}

interface Guardrails { gauges: Gauge[]; positions: Position[]; trading_enabled: boolean; kill_reason: string | null; entries_halted_today: boolean }

interface CostDay { date: string; llm: number; data: number; hosting: number; total: number; llm_calls: number }
interface Costs { days: CostDay[]; cumulative: number; cost_per_trade: number | null; daily_cap: number }

interface TrustPoint { t: string; score: number; trade_id: number | null; reason: string }
interface TrustSource { key: string; label: string; tier: "official" | "wire" | "aggregator" | "general"; score: number; prior: number; samples: number; wins: number; losses: number; history: TrustPoint[] }

interface RuleVersion { version: number; created_at: string; source: string; summary: string; params: Record<string, number | string | boolean | string[]> ; email_subject: string | null }
interface Rules { active: RuleVersion; history: RuleVersion[] }

interface InboxItem { id: number; received_at: string; from: string; subject: string; verified: boolean; classification: string; action: "applied" | "refused" | "clarification_requested" | "logged" | "replied"; detail: string }

interface ActivityItem { id: number; at: string; level: "info" | "warn" | "error"; kind: string; message: string }
// kind: run_start | considered | skipped | proposal | order | fill | exit | rule_change | email | learning | report | quiet_day | error

interface Dashboard {
  meta: Meta; market: Market; alerts: Alert[];
  account: Account; hero: Hero;
  equity_curve: EquityPoint[]; markers: TradeMarker[];
  trades: Trade[];
  guardrails: Guardrails;
  costs: Costs;
  trust: TrustSource[];
  rules: Rules;
  inbox: InboxItem[];
  activity: ActivityItem[];   // most recent 200
}

interface FamilyView {
  meta: Meta;
  family: { id: string; name: string; share_pct: number; illustrative: true; note: string };
  value: number; invested: number; gain: number; gain_pct: number;
  equity_curve: EquityPoint[];               // family share of the portfolio
  contributions: { ticker: string; amount: number; status: "open" | "closed" }[];
  week_summary: string;                      // plain language, no jargon
  cash_share: number;
}

interface Summary {
  meta: Meta;
  value: number; return_pct: number; pnl: number;
  completed_trades: number; target_trades: number;
  best_trade: { ticker: string; return_pct: number; trade_id: number } | null;
  worst_trade: { ticker: string; return_pct: number; trade_id: number } | null;
  risk: { level: Level; label: string; detail: string };
  narrative: string;                         // short weekly narrative
  equity_curve: EquityPoint[];
}

interface DayExplain { date: string; items: ActivityItem[]; proposals: { ticker: string; status: string; combined_confidence: number; reason: string; reject_reasons: string[]; news_url: string }[] }
```

## Endpoints

| Method | Path | Returns |
|---|---|---|
| GET | `/health` | `{status:"ok", db:bool, scheduler:bool, trading_enabled:bool, version:string}` |
| GET | `/api/dashboard` | `Dashboard` (Karthik view) |
| GET | `/api/family/demo` | `FamilyView` |
| GET | `/api/summary` | `Summary` |
| GET | `/api/explain/{YYYY-MM-DD}` | `DayExplain` ("Explain this day") |
