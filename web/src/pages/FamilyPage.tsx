import { useEffect } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { ChevronDown, Info, Lock, PieChart, Users } from "lucide-react";
import { useFamilies, useFamily } from "../lib/api";
import { fmtPlainDate, money, pct, pilotPhase, sMoney, sPct } from "../lib/format";
import { PageHeader } from "../components/PageHeader";
import { Badge, Card, CardHeader, Delta, EmptyState, ErrorState, Skeleton } from "../components/ui";
import { EmptyChart, EquityChart } from "../features/EquityChart";

const LAST = "al-last-family";

function FamilyPicker({ current }: { current: string }) {
  const list = useFamilies().data?.families ?? [];
  const nav = useNavigate();
  if (list.length < 2) return null;
  return (
    <label className="relative inline-flex items-center">
      <span className="sr-only">Choose a family</span>
      <select value={current} onChange={(e) => nav(`/family/${e.target.value}`)}
        className="field h-10 min-w-[200px] appearance-none pr-9 text-sm font-medium">
        {list.map((f) => <option key={f.id} value={f.id}>{f.name} · {f.share_pct}%</option>)}
      </select>
      <ChevronDown className="pointer-events-none absolute right-3 h-4 w-4 text-muted" aria-hidden />
    </label>
  );
}

export default function FamilyPage() {
  const { id: routeId } = useParams();
  const families = useFamilies();
  const list = families.data?.families ?? [];
  // No id in the link: reopen the family viewed last, else the first one ("demo" = first, per the brief's link).
  let stored: string | null = null;
  try { stored = localStorage.getItem(LAST); } catch { /* ignore */ }
  const id = routeId ?? (stored && list.some((f) => f.id === stored) ? stored : "demo");
  const q = useFamily(id);
  const d = q.data;
  useEffect(() => { if (d) { try { localStorage.setItem(LAST, d.family.id); } catch { /* ignore */ } } }, [d]);
  const none = families.isSuccess && list.length === 0;
  const maxAbs = d ? Math.max(1, ...d.contributions.map((c) => Math.abs(c.amount))) : 1;
  const before = d ? pilotPhase(d.meta) === "before" : false;

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <PageHeader q={none ? undefined : q} eyebrow="Your family's share" title={none ? "Family view" : d ? d.family.name : "Family view"}
        right={d && !none && <><FamilyPicker current={d.family.id} /><Badge><Lock className="h-3 w-3" aria-hidden />Private to this family</Badge></>} />
      {d?.family.members && !none && <p className="-mt-3 px-1 text-sm text-muted">{d.family.members}</p>}
      {none ? (
        <Card><EmptyState icon={Users} title="No families added yet"
          body={<>Add each client family, with the amount it invested, in <Link to="/settings#families" className="font-medium text-accent hover:underline">Settings</Link>. Its share of the portfolio is worked out for you.</>} /></Card>
      ) : q.isPending ? (
        <div className="space-y-6" aria-busy="true"><Card className="p-6"><Skeleton className="h-4 w-48" /><Skeleton className="mt-4 h-12 w-64" /><Skeleton className="mt-8 h-[220px]" /></Card><Card className="h-48 p-6"><Skeleton className="h-full" /></Card></div>
      ) : q.isError && !d ? <Card><ErrorState error={q.error} onRetry={() => q.refetch()} /></Card> : d ? (
        <div className="anim-rise space-y-6">
          <Card className="overflow-hidden">
            <div className="px-4 pt-5 sm:px-6 sm:pt-6">
              <p className="label">What your share is worth today</p>
              <p className="mt-1.5 tnum text-[40px] font-semibold leading-[44px] tracking-[-0.025em] sm:text-hero">{money(d.value)}</p>
              <p className="mt-2.5 text-sm">
                <Delta size="md" value={d.gain} text={`${sMoney(d.gain)} (${sPct(d.gain_pct)})`} />{" "}
                <span className="text-muted">since you started with {money(d.invested)}</span>
              </p>
            </div>
            <div className="py-4">
              {d.equity_curve.length > 1
                ? <div className="px-1 sm:px-3"><EquityChart points={d.equity_curve} baseline={d.invested} height={220} baselineLabel="You started with" idPrefix="fam" /></div>
                : <EmptyChart height={180} title={before ? `Investing starts ${fmtPlainDate(d.meta.pilot.start)}` : "Your chart is on its way"} body="Your chart appears after the first trading day." />}
            </div>
            <dl className="grid grid-cols-3 gap-px border-t border-line bg-line [&>*]:bg-surface">
              <div className="px-4 py-4 sm:px-6"><dt className="label">Your share</dt><dd className="mt-1 tnum text-lg font-semibold">{pct(d.family.share_pct, 1)}</dd></div>
              <div className="px-4 py-4 sm:px-6"><dt className="label">Invested now</dt><dd className="mt-1 tnum text-lg font-semibold">{money(Math.max(0, d.value - d.cash_share)).replace(/\.\d+$/, "")}</dd></div>
              <div className="px-4 py-4 sm:px-6"><dt className="label">Kept in cash</dt><dd className="mt-1 tnum text-lg font-semibold">{money(d.cash_share).replace(/\.\d+$/, "")}</dd></div>
            </dl>
          </Card>

          <Card aria-labelledby="week-title">
            <CardHeader id="week-title" title="What happened this week" />
            <p className="px-4 pb-6 pt-2 text-md leading-relaxed text-ink/90 sm:px-6">{d.week_summary}</p>
          </Card>

          <Card aria-labelledby="contrib-title">
            <CardHeader id="contrib-title" title="Where your gain came from" desc="Each company's contribution to your share, in dollars" />
            {d.contributions.length === 0 ? (
              <EmptyState icon={PieChart} title="No investments yet" body={before ? `The pilot starts ${fmtPlainDate(d.meta.pilot.start)}. Each company the pilot invests in will show here.` : "Each company the pilot invests in will show here."} />
            ) : (
              <ul className="mt-4 divide-y divide-line border-t border-line">
                {d.contributions.map((c) => {
                  const w = (Math.abs(c.amount) / maxAbs) * 50;
                  return (
                    <li key={c.ticker} className="grid grid-cols-[60px_minmax(0,1fr)_96px] items-center gap-3 px-4 py-3 sm:grid-cols-[80px_minmax(0,1fr)_120px] sm:px-6">
                      <span className="text-sm font-semibold">{c.ticker}{c.status === "open" && <span className="block text-2xs font-normal text-muted">still held</span>}</span>
                      <span className="relative h-2" aria-hidden>
                        <span className="absolute left-1/2 top-[-4px] h-4 w-px bg-line" />
                        <span className={`absolute top-0 h-2 ${c.amount >= 0 ? "left-1/2 rounded-r-full bg-pos" : "right-1/2 rounded-l-full bg-neg"}`} style={{ width: `${w}%` }} />
                      </span>
                      <span className="text-right text-sm"><Delta value={c.amount} text={sMoney(c.amount)} /></span>
                    </li>
                  );
                })}
              </ul>
            )}
          </Card>

          <p className="flex items-start gap-2 px-1 text-xs leading-relaxed text-muted">
            <Info className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden />
            <span>{d.family.note} That is a {pct(d.family.share_pct, 1)} share. This is a paper-trading pilot: no real money is invested, and the figures show what that share would be worth.</span>
          </p>
        </div>
      ) : null}
    </div>
  );
}
