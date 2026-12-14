import { useState } from "react";
import { ShieldCheck } from "lucide-react";
import { Line, LineChart, ResponsiveContainer, Tooltip, YAxis } from "recharts";
import type { TrustSource } from "../types";
import { conf, fmtDateTime, label } from "../lib/format";
import { usePrefs } from "../lib/prefs";
import { Badge, Card, CardHeader, Delta, EmptyState } from "../components/ui";

function TrustSpark({ s }: { s: TrustSource }) {
  const { tz } = usePrefs();
  const data = s.history.map((h, i) => ({ ...h, i }));
  return (
    <div className="h-9 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={data} margin={{ top: 5, right: 5, bottom: 5, left: 5 }}>
          <YAxis hide domain={[(m: number) => m - 0.02, (m: number) => m + 0.02]} />
          <Tooltip isAnimationActive={false} cursor={{ stroke: "var(--c-ref)", strokeWidth: 1 }} wrapperStyle={{ zIndex: 20 }}
            content={({ active, payload }) => {
              if (!active || !payload?.length) return null;
              const p = payload[0].payload as (typeof data)[number];
              const prev = data[p.i - 1];
              return (
                <div className="max-w-[240px] rounded-ctl border border-line bg-surface px-3 py-2 text-xs shadow-pop">
                  <div className="text-muted">{fmtDateTime(p.t, tz)}</div>
                  <div className="mt-0.5 flex items-center gap-2 font-semibold tnum">{conf(p.score)}
                    {prev && <Delta value={p.score - prev.score} text={`${p.score - prev.score >= 0 ? "+" : "−"}${Math.abs(p.score - prev.score).toFixed(3)}`} />}
                  </div>
                  <div className="mt-0.5 text-muted">{p.reason}</div>
                </div>
              );
            }} />
          <Line type="monotone" dataKey="score" stroke="var(--c-1)" strokeWidth={2} isAnimationActive={false}
            dot={{ r: 2.5, fill: "var(--c-1)", stroke: "var(--c-surface)", strokeWidth: 1.5 }} activeDot={{ r: 4, fill: "var(--c-1)", stroke: "var(--c-surface)", strokeWidth: 2 }} />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}

export function TrustBoard({ sources }: { sources: TrustSource[] }) {
  const [open, setOpen] = useState<string | null>(null);
  const { tz } = usePrefs();
  return (
    <Card aria-labelledby="trust-title">
      <CardHeader id="trust-title" title="Source trust" desc="Learned from how each source's stories actually played out. Hover the line for each change." />
      {sources.length === 0 ? <EmptyState icon={ShieldCheck} title="No sources yet" body="Each news source starts at a prior for its tier and learns from how its stories play out." /> : (
        <ol className="mt-3 divide-y divide-line border-t border-line">
          {sources.map((s, rank) => {
            const delta = s.score - s.prior;
            const changes = s.history.filter((h) => h.trade_id != null);
            const isOpen = open === s.key;
            return (
              <li key={s.key} className="px-4 py-3 sm:px-6">
                <div className="grid grid-cols-[16px_minmax(0,1fr)_72px_56px] items-center gap-3 sm:grid-cols-[20px_minmax(0,1fr)_140px_72px_80px]">
                  <span className="tnum text-sm text-subtle">{rank + 1}</span>
                  <div className="min-w-0">
                    <div className="text-sm font-medium leading-tight">{s.label}</div>
                    <div className="mt-0.5 flex items-center gap-2 text-xs text-muted">
                      <Badge className="py-0">{label(s.tier)}</Badge>
                      <span className="whitespace-nowrap tnum">{s.wins}W · {s.losses}L</span>
                    </div>
                  </div>
                  <TrustSpark s={s} />
                  <div className="text-right">
                    <div className="tnum text-md font-semibold">{conf(s.score)}</div>
                    <Delta className="text-xs" value={Math.round(delta * 100) / 100} text={Math.round(delta * 100) === 0 ? "0.00" : `${delta > 0 ? "+" : "−"}${Math.abs(delta).toFixed(2)}`} />
                  </div>
                  <button onClick={() => setOpen(isOpen ? null : s.key)} aria-expanded={isOpen} aria-controls={`trust-${s.key}`}
                    className="col-span-4 justify-self-start rounded text-xs font-medium text-accent hover:underline sm:col-span-1 sm:justify-self-end" disabled={!changes.length}>
                    {changes.length ? (isOpen ? "Hide changes" : `${changes.length} change${changes.length > 1 ? "s" : ""}`) : "No changes"}
                  </button>
                </div>
                {isOpen && (
                  <ul id={`trust-${s.key}`} className="mt-3 space-y-1.5 rounded-ctl bg-sunken/70 p-3 text-xs">
                    {changes.map((h, i) => {
                      const prev = s.history[s.history.indexOf(h) - 1];
                      const d = prev ? h.score - prev.score : 0;
                      return (
                        <li key={i} className="flex flex-wrap items-baseline gap-x-2">
                          <span className="tnum text-muted">{fmtDateTime(h.t, tz)}</span>
                          <Delta value={d} text={`${d >= 0 ? "+" : "−"}${Math.abs(d).toFixed(3)}`} />
                          <span className="text-ink">{h.reason}</span>
                        </li>
                      );
                    })}
                  </ul>
                )}
              </li>
            );
          })}
        </ol>
      )}
      <p className="px-4 pb-4 pt-2 text-xs text-muted sm:px-6">Score 0–1. Change shown against the starting prior for the source's tier.</p>
    </Card>
  );
}
