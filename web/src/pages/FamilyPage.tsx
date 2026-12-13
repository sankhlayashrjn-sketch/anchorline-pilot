import { motion } from "framer-motion";
import { Info, Lock } from "lucide-react";
import { useFamily } from "../lib/api";
import { money, pct, sMoney, sPct } from "../lib/format";
import { PageStatus } from "../components/PageStatus";
import { Badge, Card, CardHeader, Delta, EmptyState, ErrorState, Skeleton } from "../components/ui";
import { EquityChart } from "../features/EquityChart";

export default function FamilyPage() {
  const q = useFamily();
  const d = q.data?.data;
  const maxAbs = d ? Math.max(1, ...d.contributions.map((c) => Math.abs(c.amount))) : 1;

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <PageStatus q={q} />
      {q.isPending ? (
        <div className="space-y-6" aria-busy="true"><Card className="p-6"><Skeleton className="h-6 w-60" /><Skeleton className="mt-4 h-12 w-64" /><Skeleton className="mt-6 h-[240px]" /></Card><Card className="h-64 p-6"><Skeleton className="h-full" /></Card></div>
      ) : q.isError && !d ? <Card><ErrorState error={q.error} onRetry={() => q.refetch()} /></Card> : d ? (
        <motion.div initial={{ y: 6 }} animate={{ y: 0 }} transition={{ duration: 0.25 }} className="space-y-6">
          <Card className="overflow-hidden">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-warn/30 bg-warn-soft px-4 py-2.5 sm:px-6">
              <span className="inline-flex items-center gap-2 text-sm font-semibold"><Info className="h-4 w-4 text-warn" aria-hidden />Illustrative example</span>
              <span className="text-sm text-muted">{d.family.note}</span>
            </div>
            <div className="px-4 pt-5 sm:px-6">
              <div className="flex flex-wrap items-center gap-2">
                <h1 className="text-xl font-semibold tracking-tight">{d.family.name}</h1>
                <Badge tone="warn">Illustrative</Badge>
                <Badge><Lock className="h-3 w-3" aria-hidden />Private to this family</Badge>
              </div>
              <p className="mt-1 text-sm text-muted">Your share of the Anchorline pilot portfolio: <span className="tnum font-medium text-ink">{pct(d.family.share_pct, 1)}</span></p>
              <div className="mt-5 grid gap-6 sm:grid-cols-[1fr_auto] sm:items-end">
                <div>
                  <p className="text-sm text-muted">What your share is worth today</p>
                  <p className="mt-1 text-[40px] font-semibold leading-[44px] tracking-tight sm:text-hero">{money(d.value)}</p>
                  <p className="mt-2 text-sm"><Delta size="md" value={d.gain} text={`${sMoney(d.gain)} (${sPct(d.gain_pct)})`} /> <span className="text-muted">since you started with {money(d.invested)}</span></p>
                </div>
                <dl className="grid grid-cols-2 gap-6 text-sm">
                  <div><dt className="text-muted">Kept in cash</dt><dd className="mt-1 tnum text-lg font-semibold">{money(d.cash_share)}</dd></div>
                  <div><dt className="text-muted">Invested now</dt><dd className="mt-1 tnum text-lg font-semibold">{money(Math.max(0, d.value - d.cash_share))}</dd></div>
                </dl>
              </div>
            </div>
            <div className="px-1 pb-3 pt-4 sm:px-3">
              {d.equity_curve.length > 1
                ? <EquityChart points={d.equity_curve} baseline={d.invested} height={240} baselineLabel="You started with" idPrefix="fam" />
                : <div className="grid h-[240px] place-items-center text-sm text-muted">Your chart appears after the first trading day.</div>}
            </div>
          </Card>

          <Card aria-labelledby="week-title">
            <CardHeader id="week-title" title="What happened this week" />
            <p className="px-4 pb-5 pt-2 text-md leading-relaxed sm:px-6">{d.week_summary}</p>
          </Card>

          <Card aria-labelledby="contrib-title">
            <CardHeader id="contrib-title" title="Where your gain came from" desc="Each company's contribution to your share, in dollars" />
            {d.contributions.length === 0 ? <EmptyState title="No investments yet — the pilot starts Mon 14 Dec" /> : (
              <ul className="mt-3 divide-y divide-line border-t border-line">
                {d.contributions.map((c) => {
                  const w = (Math.abs(c.amount) / maxAbs) * 50;
                  return (
                    <li key={c.ticker} className="grid grid-cols-[56px_minmax(0,1fr)_96px] items-center gap-3 px-4 py-2.5 sm:grid-cols-[72px_minmax(0,1fr)_120px] sm:px-6">
                      <span className="text-sm font-semibold">{c.ticker}{c.status === "open" && <span className="block text-2xs font-normal text-muted">still held</span>}</span>
                      <span className="relative h-2.5" aria-hidden>
                        <span className="absolute left-1/2 top-[-3px] h-4 w-px bg-line" />
                        <span className={`absolute top-0 h-2.5 ${c.amount >= 0 ? "left-1/2 rounded-r bg-pos" : "right-1/2 rounded-l bg-neg"}`} style={{ width: `${w}%` }} />
                      </span>
                      <span className="text-right text-sm"><Delta value={c.amount} text={sMoney(c.amount)} /></span>
                    </li>
                  );
                })}
              </ul>
            )}
            <p className="px-4 pb-4 pt-3 text-xs text-muted sm:px-6">Paper-trading pilot. No real money is invested; figures show what a {pct(d.family.share_pct, 1)} share would look like.</p>
          </Card>
        </motion.div>
      ) : null}
    </div>
  );
}
