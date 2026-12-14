import { useMemo, useState } from "react";
import { Activity, AlertTriangle, CircleDot, ExternalLink, Sparkles } from "lucide-react";
import type { ActivityItem } from "../types";
import { conf, fmtDay, fmtTime, isoDateIn, label, TZ_ID } from "../lib/format";
import { usePrefs } from "../lib/prefs";
import { useExplain } from "../lib/api";
import { cn } from "../lib/utils";
import { Badge, Button, Card, CardHeader, EmptyState, ErrorState, Modal, Skeleton } from "../components/ui";

const KINDS = ["run_start", "considered", "skipped", "proposal", "order", "fill", "exit", "rule_change", "email", "learning", "report", "quiet_day", "error"];

function ExplainDialog({ date, onClose }: { date: string | null; onClose: () => void }) {
  const q = useExplain(date);
  const { tz } = usePrefs();
  const d = q.data;
  const executed = d?.proposals.filter((p) => p.reject_reasons.length === 0) ?? [];
  const rejected = d?.proposals.filter((p) => p.reject_reasons.length > 0) ?? [];
  return (
    <Modal open={!!date} onOpenChange={(o) => !o && onClose()} title={date ? `Explain ${fmtDay(`${date}T17:00:00Z`, "ET")}` : "Explain"}
      desc="Every proposal the agent considered that day, and why it acted or held back">
      {q.isPending ? (
        <div className="space-y-3">{[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-14" />)}</div>
      ) : q.isError ? (
        <ErrorState error={q.error} onRetry={() => q.refetch()} />
      ) : d ? (
        <div className="space-y-6">
          <section>
            <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-subtle">Acted on ({executed.length})</h3>
            {executed.length === 0 ? <p className="text-sm text-muted">No trades this day — nothing cleared every check. That is an acceptable outcome.</p> : (
              <ul className="space-y-2">
                {executed.map((p, i) => (
                  <li key={i} className="flex items-start justify-between gap-3 rounded-ctl border border-line p-3">
                    <div className="min-w-0"><div className="flex items-center gap-2"><span className="font-semibold">{p.ticker}</span><Badge tone={p.status === "executed" ? "pos" : "neutral"}>{label(p.status)}</Badge></div>
                      <p className="mt-0.5 text-sm text-muted">{p.reason}</p></div>
                    <span className="shrink-0 tnum text-sm">{conf(p.combined_confidence)}</span>
                  </li>
                ))}
              </ul>
            )}
          </section>
          <section>
            <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-subtle">Considered and rejected ({rejected.length})</h3>
            {rejected.length === 0 ? <p className="text-sm text-muted">No rejected proposals recorded.</p> : (
              <ul className="space-y-2">
                {rejected.map((p, i) => (
                  <li key={i} className="rounded-ctl border border-line p-3">
                    <div className="flex items-start justify-between gap-3">
                      <div className="flex items-center gap-2"><span className="font-semibold">{p.ticker}</span><Badge tone={p.status === "refused" ? "neg" : "warn"}>{label(p.status)}</Badge></div>
                      <span className="tnum text-sm">{conf(p.combined_confidence)}</span>
                    </div>
                    <p className="mt-0.5 text-sm text-muted">{p.reason}</p>
                    <ul className="mt-2 flex flex-wrap gap-1.5">{p.reject_reasons.map((r) => <li key={r}><Badge>{r}</Badge></li>)}</ul>
                    <a className="mt-2 inline-flex items-center gap-1 text-xs font-medium text-accent hover:underline" href={p.news_url} target="_blank" rel="noopener noreferrer">Source article <ExternalLink className="h-3 w-3" aria-hidden /><span className="sr-only">(opens in new tab)</span></a>
                  </li>
                ))}
              </ul>
            )}
          </section>
          <section>
            <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-subtle">Log ({d.items.length})</h3>
            <ul className="space-y-1 text-sm">
              {[...d.items].sort((a, b) => a.at.localeCompare(b.at)).map((it) => (
                <li key={it.id} className="flex gap-3"><span className="w-12 shrink-0 tnum text-muted">{fmtTime(it.at, tz)}</span><span className="min-w-0">{it.message}</span></li>
              ))}
            </ul>
          </section>
        </div>
      ) : null}
    </Modal>
  );
}

const dotTone = (a: ActivityItem) => (a.level === "error" ? "text-neg" : a.level === "warn" ? "text-warn" : a.kind === "quiet_day" ? "text-subtle" : "text-accent");

export function ActivityTimeline({ items }: { items: ActivityItem[] }) {
  const { tz } = usePrefs();
  const [kind, setKind] = useState("all");
  const [explain, setExplain] = useState<string | null>(null);
  const [limit, setLimit] = useState(4);
  const present = useMemo(() => KINDS.filter((k) => items.some((i) => i.kind === k)), [items]);

  const groups = useMemo(() => {
    const f = items.filter((i) => kind === "all" || i.kind === kind);
    const m = new Map<string, ActivityItem[]>();
    for (const it of f) {
      const k = isoDateIn(it.at, TZ_ID.ET); // trading day = US Eastern date
      if (!m.has(k)) m.set(k, []);
      m.get(k)!.push(it);
    }
    return [...m.entries()].sort((a, b) => b[0].localeCompare(a[0]));
  }, [items, kind]);

  return (
    <Card aria-labelledby="act-title">
      <CardHeader id="act-title" title="Agent activity" desc="What the agent did, grouped by US trading day"
        right={items.length > 0 && (
          <>
            <label htmlFor="act-kind" className="sr-only">Filter by kind</label>
            <select id="act-kind" value={kind} onChange={(e) => setKind(e.target.value)} className="select">
              <option value="all">All activity</option>
              {present.map((k) => <option key={k} value={k}>{label(k)}</option>)}
            </select>
          </>
        )} />
      {groups.length === 0 ? <EmptyState icon={Activity} title="No activity yet" body="From Mon 14 Dec every run, proposal, order and rule change is logged here, grouped by US trading day." /> : (
        <div className="divide-y divide-line px-4 pb-2 pt-3 sm:px-6">
          {groups.slice(0, limit).map(([date, list]) => (
            <section key={date} className="py-4 first:pt-1" aria-label={`Activity on ${date}`}>
              <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                <h3 className="text-sm font-semibold">{fmtDay(`${date}T17:00:00Z`, "ET")} <span className="font-normal text-muted">· {list.length} events</span></h3>
                <Button size="sm" variant="secondary" onClick={() => setExplain(date)}><Sparkles className="h-4 w-4 text-accent" aria-hidden />Explain this day</Button>
              </div>
              <ol className="space-y-2">
                {list.slice(0, 40).map((a) => (
                  <li key={a.id} className={cn("grid grid-cols-[48px_16px_minmax(0,1fr)] items-start gap-2 text-sm", a.kind === "quiet_day" && "rounded-ctl bg-sunken/70 py-1.5")}>
                    <time dateTime={a.at} className="tnum text-xs leading-5 text-muted">{fmtTime(a.at, tz)}</time>
                    {a.level === "info" ? <CircleDot className={cn("mt-0.5 h-4 w-4", dotTone(a))} aria-hidden /> : <AlertTriangle className={cn("mt-0.5 h-4 w-4", dotTone(a))} aria-label={a.level} />}
                    <span className="min-w-0"><span className="mr-2 text-xs font-medium text-subtle">{label(a.kind)}</span>{a.message}</span>
                  </li>
                ))}
              </ol>
            </section>
          ))}
          {groups.length > limit && (
            <div className="py-3"><Button variant="ghost" onClick={() => setLimit((l) => l + 5)}>Show earlier days</Button></div>
          )}
        </div>
      )}
      <ExplainDialog date={explain} onClose={() => setExplain(null)} />
    </Card>
  );
}
