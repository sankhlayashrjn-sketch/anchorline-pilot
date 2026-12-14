import * as TT from "@radix-ui/react-tooltip";
import { Info, Power, Wallet } from "lucide-react";
import type { Gauge, Guardrails as G } from "../types";
import { fmtPlainDate, money, sMoney, sPct } from "../lib/format";
import { cn } from "../lib/utils";
import { Card, CardHeader, Delta, EmptyState, LEVEL, LevelBadge } from "../components/ui";

const FILL: Record<Gauge["level"], string> = { ok: "bg-[var(--s-ok)]", warn: "bg-[var(--s-warn)]", breach: "bg-[var(--s-breach)]" };
const TRACK: Record<Gauge["level"], string> = { ok: "bg-pos-soft", warn: "bg-warn-soft", breach: "bg-neg-soft" };

function fmt(v: number, unit: Gauge["unit"]) { return unit === "%" ? `${v.toFixed(1)}%` : `${v}`; }

function GaugeRow({ g }: { g: Gauge }) {
  const scale = Math.max(g.limit * 1.25, g.value, 1e-9);
  const w = Math.min(100, (g.value / scale) * 100);
  const lim = (g.limit / scale) * 100;
  return (
    <li className="py-3">
      <div className="flex items-center justify-between gap-3">
        <span className="inline-flex items-center gap-1.5 text-sm font-medium">
          {g.label}
          <TT.Root delayDuration={150}>
            <TT.Trigger asChild><button className="-m-1.5 grid h-7 w-7 place-items-center rounded text-subtle hover:text-ink" aria-label={`About ${g.label}`}><Info className="h-3.5 w-3.5" /></button></TT.Trigger>
            <TT.Portal><TT.Content sideOffset={6} className="anim-pop z-50 max-w-xs rounded-ctl border border-line bg-surface px-3 py-2 text-xs leading-relaxed shadow-pop">{g.help}</TT.Content></TT.Portal>
          </TT.Root>
        </span>
        <span className="flex items-center gap-2">
          <span className="tnum text-sm"><span className="font-semibold">{fmt(g.value, g.unit)}</span><span className="text-muted"> / {g.direction === "min" ? "min " : ""}{fmt(g.limit, g.unit)}</span></span>
          <LevelBadge level={g.level} />
        </span>
      </div>
      <div className={cn("relative mt-2 h-2 rounded-full", TRACK[g.level])} role="meter" aria-label={`${g.label}: ${fmt(g.value, g.unit)} against ${g.direction === "min" ? "minimum" : "limit"} ${fmt(g.limit, g.unit)}, ${LEVEL[g.level].text}`}
        aria-valuemin={0} aria-valuemax={scale} aria-valuenow={g.value}>
        <div className={cn("h-full rounded-full transition-[width] duration-500", FILL[g.level])} style={{ width: `${w}%` }} />
        <div className="absolute -top-1 h-4 w-0.5 rounded bg-ink/70" style={{ left: `calc(${lim}% - 1px)` }} aria-hidden title="Limit" />
      </div>
    </li>
  );
}

export function GuardrailPanel({ g, onTrade }: { g: G; onTrade: (id: number) => void }) {
  return (
    <Card aria-labelledby="guard-title">
      <CardHeader id="guard-title" title="Guardrails" desc="Hard limits the agent cannot override"
        right={g.trading_enabled
          ? <LevelBadge level={g.entries_halted_today ? "warn" : "ok"} text={g.entries_halted_today ? "Entries paused today" : "Trading enabled"} />
          : <LevelBadge level="breach" text="Trading halted" />} />
      {!g.trading_enabled && (
        <p className="mx-4 mt-3 flex items-start gap-2 rounded-ctl bg-neg-soft px-3 py-2 text-sm text-neg sm:mx-6"><Power className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />{g.kill_reason ?? "Kill switch engaged."}</p>
      )}
      <ul className="divide-y divide-line px-4 sm:px-6">{g.gauges.map((x) => <GaugeRow key={x.key} g={x} />)}</ul>

      <div className="border-t border-line px-4 pb-5 pt-4 sm:px-6">
        <h3 className="text-sm font-semibold">Holding deadlines</h3>
        <p className="text-xs text-muted">Every position must be sold within its trading-day limit</p>
        {g.positions.length === 0 ? (
          <EmptyState className="py-8" icon={Wallet} title="No open positions" body="Everything is in cash right now." />
        ) : (
          <ul className="mt-3 space-y-2">
            {g.positions.map((p) => {
              const total = p.days_held + p.days_left;
              const level = p.days_left <= 0 ? "breach" : p.days_left === 1 ? "warn" : "ok";
              return (
                <li key={p.ticker}>
                  <button onClick={() => p.trade_id && onTrade(p.trade_id)} disabled={!p.trade_id}
                    className="grid w-full grid-cols-[auto_1fr_auto] items-center gap-3 rounded-ctl border border-line px-3 py-2.5 text-left hover:bg-sunken/60">
                    <span className="w-14"><span className="font-semibold">{p.ticker}</span><span className="block text-2xs text-muted tnum">{p.weight_pct.toFixed(1)}%</span></span>
                    <span className="min-w-0">
                      <span className="flex gap-1" aria-hidden>
                        {Array.from({ length: Math.max(total, 1) }, (_, i) => (
                          <span key={i} className={cn("h-1.5 flex-1 rounded-full", i < p.days_held ? (level === "ok" ? "bg-accent" : level === "warn" ? "bg-[var(--s-warn)]" : "bg-[var(--s-breach)]") : "bg-line")} />
                        ))}
                      </span>
                      <span className="mt-1 block text-xs text-muted">
                        {p.days_held > 0 ? `Day ${p.days_held} · ` : "Bought today · "}{p.days_left <= 0 ? "sell by today's close" : `${p.days_left} more trading day${p.days_left === 1 ? "" : "s"}`} · by {fmtPlainDate(p.deadline)}
                      </span>
                    </span>
                    <span className="text-right text-xs">
                      <Delta value={p.unrealized_pl} text={sMoney(p.unrealized_pl)} />
                      <span className="block text-muted tnum">{money(p.market_value)} · {sPct(p.unrealized_plpc)}</span>
                    </span>
                  </button>
                </li>
              );
            })}
          </ul>
        )}
      </div>
    </Card>
  );
}
