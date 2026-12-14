import { Bar, BarChart, CartesianGrid, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Receipt } from "lucide-react";
import type { Costs } from "../types";
import { fmtPlainDate, money } from "../lib/format";
import { Card, CardHeader, EmptyState } from "../components/ui";

const SERIES = [
  { key: "llm", label: "LLM", color: "var(--c-1)" },
  { key: "data", label: "Data", color: "var(--c-2)" },
  { key: "hosting", label: "Hosting", color: "var(--c-3)" },
] as const;

export function CostPanel({ c, completed }: { c: Costs; completed: number }) {
  const today = c.days[c.days.length - 1];
  const data = c.days.map((d) => ({ ...d, label: fmtPlainDate(d.date).split(" ")[0] }));
  return (
    <Card aria-labelledby="cost-title">
      <CardHeader id="cost-title" title="Running cost" desc="What the agent costs to run" />
      <dl className="grid grid-cols-3 gap-4 px-4 pt-5 sm:px-6">
        <div><dt className="text-xs text-muted">Cumulative</dt><dd className="mt-1 tnum text-xl font-semibold">{money(c.cumulative)}</dd></div>
        <div><dt className="text-xs text-muted">Today</dt><dd className="mt-1 tnum text-xl font-semibold">{today ? money(today.total) : "—"}</dd><dd className="text-xs text-muted tnum">cap {money(c.daily_cap)}</dd></div>
        <div><dt className="text-xs text-muted">Per completed trade</dt><dd className="mt-1 tnum text-xl font-semibold">{c.cost_per_trade == null ? "—" : money(c.cost_per_trade)}</dd><dd className="text-xs text-muted tnum">{completed} trades</dd></div>
      </dl>
      {c.days.length > 0 && <div className="mt-5 flex flex-wrap gap-x-4 gap-y-1 px-4 text-xs text-muted sm:px-6">
        {SERIES.map((s) => <span key={s.key} className="inline-flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-sm" style={{ background: s.color }} aria-hidden />{s.label}</span>)}
        <span className="inline-flex items-center gap-1.5"><span className="w-4 border-t-[1.5px] border-dashed border-subtle" aria-hidden />Daily cap</span>
      </div>}
      {c.days.length === 0 ? <EmptyState icon={Receipt} title="No costs yet" body="LLM, data and hosting costs are tracked per day once the agent starts running." /> : (
        <div className="h-[200px] px-1 pb-3 pt-2 sm:px-3" role="img" aria-label={`Daily cost bar chart. ${c.days.map((d) => `${fmtPlainDate(d.date)} ${money(d.total)}`).join("; ")}`}>
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={data} margin={{ top: 12, right: 12, bottom: 0, left: 0 }} barCategoryGap="30%">
              <CartesianGrid vertical={false} stroke="var(--c-grid)" />
              <XAxis dataKey="label" tick={{ fill: "var(--c-tick)", fontSize: 12 }} axisLine={{ stroke: "var(--c-axis)" }} tickLine={false} />
              <YAxis width={44} tickFormatter={(v: number) => `$${v}`} tick={{ fill: "var(--c-tick)", fontSize: 12 }} axisLine={false} tickLine={false} domain={[0, Math.max(c.daily_cap, ...c.days.map((d) => d.total)) * 1.15]} ticks={[0, c.daily_cap / 2, c.daily_cap]} />
              <Tooltip cursor={{ fill: "rgb(var(--sunken))" }} isAnimationActive={false}
                content={({ active, payload }) => {
                  if (!active || !payload?.length) return null;
                  const d = payload[0].payload as (typeof data)[number];
                  return (
                    <div className="rounded-ctl border border-line bg-surface/95 px-3 py-2 text-xs shadow-pop backdrop-blur">
                      <div className="font-medium">{fmtPlainDate(d.date)}</div>
                      {SERIES.map((s) => <div key={s.key} className="mt-0.5 flex items-center gap-2 tnum"><span className="h-2 w-2 rounded-sm" style={{ background: s.color }} />{s.label}<span className="ml-auto pl-4">{money(d[s.key])}</span></div>)}
                      <div className="mt-1 flex border-t border-line pt-1 font-semibold tnum">Total<span className="ml-auto pl-4">{money(d.total)}</span></div>
                      <div className="text-muted">{d.llm_calls} LLM calls</div>
                    </div>
                  );
                }} />
              <ReferenceLine y={c.daily_cap} stroke="var(--c-ref)" strokeDasharray="6 4" strokeWidth={1.5} label={{ value: `Cap ${money(c.daily_cap)}`, position: "insideTopRight", fill: "var(--c-tick)", fontSize: 11 }} />
              {SERIES.map((s, i) => (
                <Bar key={s.key} dataKey={s.key} stackId="c" fill={s.color} maxBarSize={24} isAnimationActive={false}
                  stroke="var(--c-surface)" strokeWidth={i === 0 ? 0 : 2}
                  radius={i === SERIES.length - 1 ? [4, 4, 0, 0] : 0} />
              ))}
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}
    </Card>
  );
}
