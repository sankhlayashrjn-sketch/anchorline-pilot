import { useMemo } from "react";
import { Area, ComposedChart, CartesianGrid, ReferenceDot, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { EquityPoint, TradeMarker } from "../types";
import { compactUsd, fmtDateTime, fmtDay, isoDateIn, money, price, sMoney, TZ_ID } from "../lib/format";
import { usePrefs } from "../lib/prefs";

interface Props {
  points: EquityPoint[];
  baseline: number;
  markers?: TradeMarker[];
  onMarker?: (tradeId: number) => void;
  height?: number;
  baselineLabel?: string;
  idPrefix?: string;
}

/** Equity curve on a trading-time axis (no overnight gaps) with baseline reference + trade markers. */
export function EquityChart({ points, baseline, markers = [], onMarker, height = 280, baselineLabel = "Start", idPrefix = "eq" }: Props) {
  const { tz } = usePrefs();
  const data = useMemo(() => points.map((p, i) => ({ i, t: p.t, equity: p.equity })), [points]);

  const ticks = useMemo(() => {
    const out: number[] = [];
    let last = "";
    data.forEach((d) => { const k = isoDateIn(d.t, TZ_ID.ET); if (k !== last) { out.push(d.i); last = k; } });
    return out;
  }, [data]);

  const placed = useMemo(() => {
    if (!data.length) return [];
    const times = data.map((d) => new Date(d.t).getTime());
    const seen: Record<string, number> = {};
    return markers.map((m) => {
      const t = new Date(m.t).getTime();
      let best = 0, bd = Infinity;
      times.forEach((x, i) => { const dd = Math.abs(x - t); if (dd < bd) { bd = dd; best = i; } });
      const key = `${best}-${m.side}`;
      const stack = (seen[key] = (seen[key] ?? -1) + 1);
      return { ...m, i: best, y: data[best].equity, stack };
    });
  }, [markers, data]);

  const [min, max] = useMemo(() => {
    const vals = data.map((d) => d.equity).concat(baseline);
    const lo = Math.min(...vals), hi = Math.max(...vals);
    const pad = Math.max((hi - lo) * 0.12, baseline * 0.002);
    return [Math.floor((lo - pad) / 100) * 100, Math.ceil((hi + pad) / 100) * 100];
  }, [data, baseline]);

  const last = data[data.length - 1];
  const summary = last ? `Equity moved from ${money(data[0].equity)} to ${money(last.equity)} against a ${money(baseline)} baseline.` : "No data";

  return (
    <div style={{ height }} className="w-full" role="img" aria-label={`Equity curve. ${summary} ${markers.length} trade markers.`}>
      <ResponsiveContainer width="100%" height="100%">
        <ComposedChart data={data} margin={{ top: 16, right: 12, bottom: 0, left: 0 }}>
          <defs>
            <linearGradient id={`${idPrefix}-wash`} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="var(--c-1)" stopOpacity={0.38} />
              <stop offset="100%" stopColor="var(--c-1)" stopOpacity={0} />
            </linearGradient>
          </defs>
          <CartesianGrid vertical={false} stroke="var(--c-grid)" strokeWidth={1} />
          <XAxis
            dataKey="i" type="number" domain={[0, Math.max(0, data.length - 1)]} ticks={ticks}
            tickFormatter={(i: number) => (data[i] ? fmtDay(data[i].t, "ET").replace(/ \w+$/, "") : "")}
            tick={{ fill: "var(--c-tick)", fontSize: 12 }} axisLine={{ stroke: "var(--c-axis)" }} tickLine={false} interval={0} minTickGap={8}
          />
          <YAxis
            domain={[min, max]} width={56} tickCount={5}
            tickFormatter={(v: number) => compactUsd(v)} tick={{ fill: "var(--c-tick)", fontSize: 12 }}
            axisLine={false} tickLine={false} className="tnum"
          />
          <Tooltip
            cursor={{ stroke: "var(--c-ref)", strokeWidth: 1 }}
            isAnimationActive={false}
            content={({ active, payload }) => {
              if (!active || !payload?.length) return null;
              const p = payload[0].payload as (typeof data)[number];
              const here = placed.filter((m) => m.i === p.i);
              return (
                <div className="rounded-ctl border border-line bg-surface/95 px-3 py-2 text-xs shadow-pop backdrop-blur">
                  <div className="text-muted">{fmtDateTime(p.t, tz)}</div>
                  <div className="mt-0.5 tnum text-sm font-semibold">{money(p.equity)}</div>
                  <div className="tnum text-muted">{sMoney(p.equity - baseline)} vs {baselineLabel.toLowerCase()}</div>
                  {here.map((m) => (
                    <div key={`${m.trade_id}-${m.side}`} className="mt-1 tnum">{m.side === "buy" ? "▲ Buy" : "▼ Sell"} {m.ticker} @ {price(m.price)}</div>
                  ))}
                </div>
              );
            }}
          />
          <ReferenceLine
            y={baseline} stroke="var(--c-ref)" strokeWidth={1.5} strokeDasharray="6 4" ifOverflow="extendDomain"
            label={{ value: `${baselineLabel} ${money(baseline).replace(".00", "")}`, position: "insideBottomRight", fill: "var(--c-tick)", fontSize: 11, dy: 14 }}
          />
          <Area type="monotone" dataKey="equity" stroke="var(--c-1)" strokeWidth={2.5} style={{ filter: "drop-shadow(0 0 6px var(--c-1))" }} fill={`url(#${idPrefix}-wash)`} isAnimationActive={false}
            activeDot={{ r: 4, fill: "var(--c-1)", stroke: "var(--c-surface)", strokeWidth: 2 }} strokeLinecap="round" strokeLinejoin="round" />
          {placed.map((m) => (
            <ReferenceDot
              key={`${m.trade_id}-${m.side}`} x={m.i} y={m.y} ifOverflow="visible"
              shape={(props: { cx?: number; cy?: number }) => {
                const cx = (props.cx ?? 0) + m.stack * 9;
                const up = m.side === "buy";
                const cy = (props.cy ?? 0) + (up ? -11 : 11);
                const s = 6;
                const d = up ? `M${cx} ${cy - s} L${cx + s} ${cy + s * 0.8} L${cx - s} ${cy + s * 0.8} Z` : `M${cx} ${cy + s} L${cx + s} ${cy - s * 0.8} L${cx - s} ${cy - s * 0.8} Z`;
                const lbl = `${up ? "Buy" : "Sell"} ${m.ticker} at ${price(m.price)}, trade ${m.trade_id}. Open details.`;
                return (
                  <g
                    role="button" tabIndex={0} aria-label={lbl} style={{ cursor: "pointer", outline: "none" }}
                    onClick={() => onMarker?.(m.trade_id)}
                    onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); onMarker?.(m.trade_id); } }}
                    className="[&:focus-visible>path]:stroke-[rgb(var(--accent))]"
                  >
                    <title>{lbl}</title>
                    <circle cx={cx} cy={cy} r={11} fill="transparent" />
                    <path d={d} fill={up ? "var(--c-3)" : "var(--c-2)"} stroke="var(--c-surface)" strokeWidth={2} strokeLinejoin="round" />
                  </g>
                );
              }}
            />
          ))}
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  );
}

export function MarkerLegend() {
  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted">
      <span className="inline-flex items-center gap-1.5"><span className="h-0.5 w-4 rounded bg-[var(--c-1)]" aria-hidden />Portfolio value</span>
      <span className="inline-flex items-center gap-1.5"><svg width="12" height="12" aria-hidden><path d="M6 1 L11 10 L1 10 Z" fill="var(--c-3)" /></svg>Buy</span>
      <span className="inline-flex items-center gap-1.5"><svg width="12" height="12" aria-hidden><path d="M6 11 L11 2 L1 2 Z" fill="var(--c-2)" /></svg>Sell</span>
      <span className="inline-flex items-center gap-1.5"><span className="w-4 border-t-[1.5px] border-dashed border-subtle" aria-hidden />$100,000 start</span>
    </div>
  );
}

/** Calm placeholder shown before there is a line to draw: a dashed baseline and one sentence. */
export function EmptyChart({ height = 280, title, body }: { height?: number; title: string; body?: string }) {
  return (
    <div style={{ height }} className="relative mx-3 overflow-hidden rounded-ctl sm:mx-3">
      <svg className="absolute inset-0 h-full w-full" preserveAspectRatio="none" aria-hidden>
        {[0.2, 0.4, 0.6, 0.8].map((y) => <line key={y} x1="0" x2="100%" y1={`${y * 100}%`} y2={`${y * 100}%`} stroke="var(--c-grid)" strokeWidth="1" />)}
        <line x1="0" x2="100%" y1="60%" y2="60%" stroke="var(--c-ref)" strokeWidth="1.5" strokeDasharray="6 4" opacity="0.6" />
      </svg>
      <div className="absolute inset-0 grid place-items-center px-6">
        <div className="max-w-xs rounded-card border border-line bg-surface/90 px-5 py-4 text-center shadow-raised backdrop-blur">
          <p className="text-sm font-semibold">{title}</p>
          {body && <p className="mt-1 text-sm text-muted">{body}</p>}
        </div>
      </div>
    </div>
  );
}
