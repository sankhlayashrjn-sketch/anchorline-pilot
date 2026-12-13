import type { Dashboard } from "../types";
import { money, pct, sMoney, sPct } from "../lib/format";
import { Card, Delta } from "../components/ui";
import { ProgressRing } from "../components/ProgressRing";
import { EquityChart, MarkerLegend } from "./EquityChart";

export function Hero({ d, onTrade }: { d: Dashboard; onTrade: (id: number) => void }) {
  const h = d.hero;
  return (
    <Card aria-labelledby="hero-title" className="overflow-hidden">
      <div className="grid gap-6 px-4 pt-5 sm:px-6 lg:grid-cols-[1fr_auto] lg:items-end">
        <div className="min-w-0">
          <h1 id="hero-title" className="text-sm font-medium text-muted">Portfolio value</h1>
          <p className="mt-1 text-[40px] font-semibold leading-[44px] tracking-tight sm:text-hero">{money(h.equity)}</p>
          <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-sm">
            <span className="inline-flex items-center gap-1.5"><Delta size="md" value={h.pnl_total} text={`${sMoney(h.pnl_total)} (${sPct(h.pnl_total_pct)})`} /><span className="text-muted">since start</span></span>
            <span className="inline-flex items-center gap-1.5"><Delta value={h.pnl_day} text={`${sMoney(h.pnl_day)} (${sPct(h.pnl_day_pct)})`} /><span className="text-muted">today</span></span>
          </div>
        </div>
        <dl className="grid grid-cols-3 gap-x-6 gap-y-4 sm:flex sm:items-center sm:gap-8">
          <div>
            <dt className="text-xs font-medium text-muted">Win rate</dt>
            <dd className="mt-1 tnum text-xl font-semibold">{h.win_rate_pct == null ? "—" : pct(h.win_rate_pct, 0)}</dd>
            <dd className="text-xs text-muted">{h.win_rate_pct == null ? "after first close" : "of closed trades"}</dd>
          </div>
          <div>
            <dt className="text-xs font-medium text-muted">Open positions</dt>
            <dd className="mt-1 tnum text-xl font-semibold">{h.open_positions}</dd>
            <dd className="text-xs text-muted">{money(d.account.cash).replace(/\.\d+$/, "")} cash</dd>
          </div>
          <div className="col-span-3 flex items-center gap-3 sm:col-span-1">
            <ProgressRing value={h.completed_trades} max={h.target_trades} label="Completed trades" />
            <div>
              <dt className="text-xs font-medium text-muted">Completed trades</dt>
              <dd className="text-sm text-muted">{Math.max(0, h.target_trades - h.completed_trades)} to target</dd>
            </div>
          </div>
        </dl>
      </div>
      <div className="mt-4 flex flex-wrap items-center justify-between gap-2 px-4 sm:px-6">
        <MarkerLegend />
        <span className="text-xs text-muted">Click a ▲/▼ marker to open that trade</span>
      </div>
      <div className="px-1 pb-3 pt-2 sm:px-3">
        {d.equity_curve.length > 1 ? (
          <EquityChart points={d.equity_curve} baseline={h.baseline} markers={d.markers} onMarker={onTrade} baselineLabel="Start" />
        ) : (
          <div className="grid h-[280px] place-items-center text-sm text-muted">The equity curve appears after the first trading session.</div>
        )}
      </div>
    </Card>
  );
}
