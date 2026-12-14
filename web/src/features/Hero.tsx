import { ChevronRight } from "lucide-react";
import type { Dashboard, Level } from "../types";
import { fmtPlainDate, money, pct, pilotPhase, sMoney, sPct } from "../lib/format";
import { cn } from "../lib/utils";
import { Card, Delta, LEVEL, ProgressBar } from "../components/ui";
import { EmptyChart, EquityChart, MarkerLegend } from "./EquityChart";

/** One word for the guardrail state, used in the hero and the Risk tab badge. */
export function riskState(d: Dashboard): { level: Level; text: string } {
  const g = d.guardrails;
  if (!g.trading_enabled) return { level: "breach", text: "Trading halted" };
  const worst = g.gauges.reduce<Level>((w, x) => (x.level === "breach" || (x.level === "warn" && w === "ok") ? x.level : w), "ok");
  if (worst === "breach") return { level: "breach", text: "Limit breached" };
  if (worst === "warn" || g.entries_halted_today) return { level: "warn", text: g.entries_halted_today ? "Entries paused" : "Watch" };
  return { level: "ok", text: "All clear" };
}

const TONE_TEXT = { pos: "text-pos", warn: "text-warn", neg: "text-neg" } as const;

function Kpi({ label, children, sub, className }: { label: string; children: React.ReactNode; sub?: React.ReactNode; className?: string }) {
  return (
    <div className={cn("min-w-0 px-4 py-4 sm:px-6 sm:py-5", className)}>
      <dt className="label">{label}</dt>
      <dd className="mt-1.5 tnum text-xl font-semibold tracking-tight">{children}</dd>
      {sub && <dd className="mt-1 text-xs text-muted">{sub}</dd>}
    </div>
  );
}

export function Hero({ d, onTrade, onRisk }: { d: Dashboard; onTrade: (id: number) => void; onRisk: () => void }) {
  const h = d.hero;
  const phase = pilotPhase(d.meta);
  const risk = riskState(d);
  const R = LEVEL[risk.level];
  return (
    <Card aria-labelledby="hero-title" className="overflow-hidden">
      <div className="px-4 pt-5 sm:px-6 sm:pt-6">
        <h2 id="hero-title" className="label">Portfolio value</h2>
        <p className="num-glow mt-1.5 tnum text-[40px] font-semibold leading-[44px] tracking-[-0.025em] sm:text-hero">{money(h.equity)}</p>
        <div className="mt-2.5 flex flex-wrap items-center gap-x-5 gap-y-1 text-sm">
          <span className="inline-flex items-center gap-1.5"><Delta size="md" value={h.pnl_total} text={`${sMoney(h.pnl_total)} (${sPct(h.pnl_total_pct)})`} /><span className="text-muted">since start</span></span>
          <span className="inline-flex items-center gap-1.5"><Delta value={h.pnl_day} text={`${sMoney(h.pnl_day)} (${sPct(h.pnl_day_pct)})`} /><span className="text-muted">today</span></span>
        </div>
      </div>

      {d.equity_curve.length > 1 ? (
        <>
          <div className="mt-5 flex flex-wrap items-center justify-between gap-2 px-4 sm:px-6">
            <MarkerLegend />
            <span className="hidden text-xs text-subtle sm:inline">Select a ▲/▼ marker to open that trade</span>
          </div>
          <div className="px-1 pb-2 pt-2 sm:px-3">
            <EquityChart points={d.equity_curve} baseline={h.baseline} markers={d.markers} onMarker={onTrade} baselineLabel="Start" height={260} />
          </div>
        </>
      ) : (
        <div className="py-4">
          <EmptyChart height={200}
            title={phase === "before" ? `Trading starts ${fmtPlainDate(d.meta.pilot.start)}` : "No value history yet"}
            body={`The line starts at the ${money(h.baseline).replace(".00", "")} paper balance and fills in after the first session.`} />
        </div>
      )}

      <dl className="grid grid-cols-2 gap-px border-t border-line bg-line sm:grid-cols-4 [&>*]:bg-surface">
        <Kpi label="Trades completed" sub={<ProgressBar className="mt-2" value={h.completed_trades} max={h.target_trades} label={`Completed trades: ${h.completed_trades} of ${h.target_trades}`} />}>
          {h.completed_trades}<span className="text-sm font-medium text-subtle"> / {h.target_trades}</span>
        </Kpi>
        <Kpi label="Win rate" sub={h.win_rate_pct == null ? "After the first closed trade" : "Of closed trades"}>{h.win_rate_pct == null ? "—" : pct(h.win_rate_pct, 0)}</Kpi>
        <Kpi label="Open positions" sub={`${money(d.account.cash).replace(/\.\d+$/, "")} in cash`}>{h.open_positions}</Kpi>
        <div className="group relative min-w-0 px-4 py-4 transition-colors hover:bg-sunken/50 sm:px-6 sm:py-5">
          <dt className="label">Guardrails</dt>
          <dd className={cn("mt-1.5 inline-flex items-center gap-1.5 text-xl font-semibold tracking-tight", TONE_TEXT[R.tone])}>
            <R.Icon className="h-5 w-5" aria-hidden />{risk.text}
          </dd>
          <dd className="mt-1">
            <button onClick={onRisk} className="inline-flex items-center text-xs font-medium text-muted after:absolute after:inset-0 group-hover:text-ink">
              View risk<span className="sr-only"> details</span> <ChevronRight className="h-3.5 w-3.5" aria-hidden />
            </button>
          </dd>
        </div>
      </dl>
    </Card>
  );
}
