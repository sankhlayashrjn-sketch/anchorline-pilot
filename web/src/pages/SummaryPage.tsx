import { motion } from "framer-motion";
import { Printer, Trophy, TrendingDown } from "lucide-react";
import { useSummary } from "../lib/api";
import { fmtDateTime, fmtPlainDate, money, sMoney, sPct } from "../lib/format";
import { usePrefs } from "../lib/prefs";
import { PageStatus } from "../components/PageStatus";
import { Button, Card, Delta, ErrorState, LevelBadge, Skeleton } from "../components/ui";
import { Sparkline } from "../components/Sparkline";

export default function SummaryPage() {
  const q = useSummary();
  const { tz } = usePrefs();
  const d = q.data?.data;
  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <PageStatus q={q} />
      {q.isPending ? (
        <Card className="p-8" aria-busy="true"><Skeleton className="h-5 w-48" /><Skeleton className="mt-4 h-14 w-72" /><Skeleton className="mt-8 h-24" /><Skeleton className="mt-6 h-32" /></Card>
      ) : q.isError && !d ? <Card><ErrorState error={q.error} onRetry={() => q.refetch()} /></Card> : d ? (
        <motion.div initial={{ y: 6 }} animate={{ y: 0 }} transition={{ duration: 0.25 }}>
          <Card className="print-avoid p-5 sm:p-8">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <p className="text-sm font-medium text-muted">Anchorline Capital · News-Driven Pilot</p>
                <h1 className="mt-0.5 text-lg font-semibold">Pilot summary for Mr Anand</h1>
                <p className="text-xs text-muted">{fmtPlainDate(d.meta.pilot.start)} – {fmtPlainDate(d.meta.pilot.end)} · as of {fmtDateTime(d.meta.as_of, tz)}{d.meta.demo && " · demo data"}</p>
              </div>
              <Button className="no-print" onClick={() => window.print()}><Printer className="h-4 w-4" aria-hidden />Print</Button>
            </div>

            <div className="mt-6 grid gap-6 sm:grid-cols-[1fr_200px] sm:items-end">
              <div>
                <p className="text-sm text-muted">Portfolio value</p>
                <p className="mt-1 text-[40px] font-semibold leading-[44px] tracking-tight sm:text-hero">{money(d.value)}</p>
                <p className="mt-2 text-sm"><Delta size="md" value={d.pnl} text={`${sMoney(d.pnl)} (${sPct(d.return_pct)})`} /> <span className="text-muted">on $100,000 paper money</span></p>
              </div>
              <Sparkline data={d.equity_curve.map((p) => p.equity)} height={64} label={`Portfolio value trend from ${money(d.equity_curve[0]?.equity)} to ${money(d.value)}`} />
            </div>

            <dl className="mt-8 grid grid-cols-2 gap-x-6 gap-y-6 border-t border-line pt-6 sm:grid-cols-4">
              <div><dt className="text-xs text-muted">Trades completed</dt><dd className="mt-1 tnum text-xl font-semibold">{d.completed_trades}<span className="text-sm font-normal text-muted"> / {d.target_trades}</span></dd></div>
              <div><dt className="inline-flex items-center gap-1 text-xs text-muted"><Trophy className="h-3.5 w-3.5" aria-hidden />Best trade</dt>
                <dd className="mt-1 text-xl font-semibold">{d.best_trade ? <>{d.best_trade.ticker} <Delta className="text-sm" value={d.best_trade.return_pct} text={sPct(d.best_trade.return_pct)} /></> : "—"}</dd></div>
              <div><dt className="inline-flex items-center gap-1 text-xs text-muted"><TrendingDown className="h-3.5 w-3.5" aria-hidden />Worst trade</dt>
                <dd className="mt-1 text-xl font-semibold">{d.worst_trade ? <>{d.worst_trade.ticker} <Delta className="text-sm" value={d.worst_trade.return_pct} text={sPct(d.worst_trade.return_pct)} /></> : "—"}</dd></div>
              <div><dt className="text-xs text-muted">Risk</dt><dd className="mt-1.5"><LevelBadge level={d.risk.level} text={d.risk.label} className="px-2.5 py-1 text-sm" /></dd></div>
            </dl>
            <p className="mt-3 text-xs text-muted">{d.risk.detail}</p>

            <div className="mt-8 border-t border-line pt-6">
              <h2 className="text-sm font-semibold">This week in brief</h2>
              <p className="mt-2 text-md leading-relaxed">{d.narrative}</p>
            </div>
            <p className="mt-8 text-2xs text-subtle">Paper trading on an Alpaca practice account. No real money is at risk.</p>
          </Card>
        </motion.div>
      ) : null}
    </div>
  );
}
