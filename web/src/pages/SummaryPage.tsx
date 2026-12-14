import { Printer, Trophy, TrendingDown } from "lucide-react";
import type { ReactNode } from "react";
import { useSummary } from "../lib/api";
import { fmtDateTime, fmtPlainDate, money, pilotPhase, sMoney, sPct } from "../lib/format";
import { usePrefs } from "../lib/prefs";
import { PageHeader, PilotChip } from "../components/PageHeader";
import { Button, Card, Delta, ErrorState, LevelBadge, ProgressBar, Skeleton } from "../components/ui";
import { Sparkline } from "../components/Sparkline";

function Tile({ label, icon, children, sub }: { label: string; icon?: ReactNode; children: ReactNode; sub?: ReactNode }) {
  return (
    <div className="min-w-0 px-5 py-4 sm:px-6">
      <dt className="label flex h-4 items-center gap-1.5">{icon}{label}</dt>
      <dd className="mt-1.5 text-xl font-semibold tracking-tight">{children}</dd>
      {sub && <dd className="mt-1 text-xs text-muted">{sub}</dd>}
    </div>
  );
}

export default function SummaryPage() {
  const q = useSummary();
  const { tz } = usePrefs();
  const d = q.data;
  const before = d ? pilotPhase(d.meta) === "before" : false;
  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <PageHeader q={q} eyebrow="For Mr Anand" title="Pilot summary"
        right={<Button onClick={() => window.print()} disabled={!d}><Printer className="h-4 w-4" aria-hidden />Print</Button>} />
      {q.isPending ? (
        <Card className="p-8" aria-busy="true"><Skeleton className="h-4 w-40" /><Skeleton className="mt-4 h-14 w-72" /><Skeleton className="mt-8 h-24" /><Skeleton className="mt-6 h-32" /></Card>
      ) : q.isError && !d ? <Card><ErrorState error={q.error} onRetry={() => q.refetch()} /></Card> : d ? (
        <Card className="anim-rise print-avoid overflow-hidden">
          <div className="grid gap-6 px-5 pt-6 sm:grid-cols-[1fr_200px] sm:items-end sm:px-8 sm:pt-8">
            <div>
              <p className="label">Portfolio value</p>
              <p className="num-glow mt-1.5 tnum text-[40px] font-semibold leading-[44px] tracking-[-0.025em] sm:text-hero">{money(d.value)}</p>
              <p className="mt-2.5 text-sm"><Delta size="md" value={d.pnl} text={`${sMoney(d.pnl)} (${sPct(d.return_pct)})`} /> <span className="text-muted">on $100,000 paper money</span></p>
            </div>
            {d.equity_curve.length > 1 && (
              <Sparkline data={d.equity_curve.map((p) => p.equity)} height={64} label={`Portfolio value trend from ${money(d.equity_curve[0]?.equity)} to ${money(d.value)}`} />
            )}
          </div>
          <p className="mt-3 flex flex-wrap items-center gap-2 px-5 text-xs text-muted sm:px-8">
            <span className="hidden print:inline-flex"><PilotChip meta={d.meta} /></span>
            <span>Pilot runs {fmtPlainDate(d.meta.pilot.start)} – {fmtPlainDate(d.meta.pilot.end)} · as of {fmtDateTime(d.meta.as_of, tz)}</span>
          </p>

          <dl className="mt-6 grid grid-cols-2 gap-px border-y border-line bg-line sm:grid-cols-4 [&>*]:bg-surface">
            <Tile label="Trades completed" sub={<ProgressBar className="mt-2" value={d.completed_trades} max={d.target_trades} label={`${d.completed_trades} of ${d.target_trades} trades completed`} />}>
              <span className="tnum">{d.completed_trades}</span><span className="text-sm font-medium text-subtle"> / {d.target_trades}</span>
            </Tile>
            <Tile label="Best trade" icon={<Trophy className="h-3.5 w-3.5" aria-hidden />} sub={!d.best_trade && "After the first sale"}>
              {d.best_trade ? <>{d.best_trade.ticker} <Delta className="text-sm" value={d.best_trade.return_pct} text={sPct(d.best_trade.return_pct)} /></> : <span className="text-subtle">—</span>}
            </Tile>
            <Tile label="Worst trade" icon={<TrendingDown className="h-3.5 w-3.5" aria-hidden />} sub={!d.worst_trade && "After the first sale"}>
              {d.worst_trade ? <>{d.worst_trade.ticker} <Delta className="text-sm" value={d.worst_trade.return_pct} text={sPct(d.worst_trade.return_pct)} /></> : <span className="text-subtle">—</span>}
            </Tile>
            <Tile label="Risk">
              <LevelBadge level={d.risk.level} text={d.risk.label} className="px-2.5 py-1 text-sm" />
            </Tile>
          </dl>
          <p className="px-5 pt-3 text-xs text-muted sm:px-8">{d.risk.detail}</p>

          <div className="px-5 pb-6 pt-6 sm:px-8 sm:pb-8">
            <h2 className="text-sm font-semibold">{before ? "Before the pilot" : "This week in brief"}</h2>
            <p className="mt-2 text-md leading-relaxed text-ink/90">{d.narrative}</p>
            <p className="mt-8 text-2xs text-subtle">Paper trading on an Alpaca practice account. No real money is at risk.</p>
          </div>
        </Card>
      ) : null}
    </div>
  );
}
