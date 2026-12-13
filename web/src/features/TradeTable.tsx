import { useMemo, useState } from "react";
import { ArrowDown, ArrowUp, ArrowUpDown, Download, Search } from "lucide-react";
import type { Trade } from "../types";
import { eventLabel, label, price, sMoney, sPct } from "../lib/format";
import { cn } from "../lib/utils";
import { Badge, Button, Card, CardHeader, Delta, EmptyState } from "../components/ui";

type Key = "id" | "ticker" | "qty" | "entry_price" | "exit_price" | "pnl" | "return_pct" | "hold_days" | "status";
const COLS: { key: Key; label: string; num?: boolean }[] = [
  { key: "ticker", label: "Ticker" },
  { key: "qty", label: "Qty", num: true },
  { key: "entry_price", label: "Entry", num: true },
  { key: "exit_price", label: "Exit", num: true },
  { key: "pnl", label: "P/L", num: true },
  { key: "return_pct", label: "Return", num: true },
  { key: "hold_days", label: "Hold", num: true },
  { key: "status", label: "Status" },
];

export const STATUS_TONE: Record<Trade["status"], "neutral" | "pos" | "neg" | "warn" | "accent"> = {
  open: "accent", closed: "neutral", pending: "warn", closing: "warn", cancelled: "neutral",
};
export function StatusBadge({ t }: { t: Trade }) {
  const extra = t.status === "closed" && t.exit_reason ? ` · ${label(t.exit_reason).toLowerCase()}` : "";
  return <Badge tone={t.status === "closed" && t.exit_reason === "stop_loss" ? "neg" : STATUS_TONE[t.status]}>{label(t.status)}{extra}</Badge>;
}

function toCsv(rows: Trade[]) {
  const head = ["id", "ticker", "side", "status", "qty", "entry_price", "entry_at", "exit_price", "exit_at", "exit_reason", "pnl", "return_pct", "hold_days", "event_type", "source", "combined_confidence", "news_title", "news_url"];
  const esc = (v: unknown) => { const s = v == null ? "" : String(v); return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s; };
  return [head.join(","), ...rows.map((r) => head.map((h) => esc(r[h as keyof Trade])).join(","))].join("\n");
}

export function TradeTable({ trades, onOpen }: { trades: Trade[]; onOpen: (id: number) => void }) {
  const [q, setQ] = useState("");
  const [status, setStatus] = useState<string>("all");
  const [event, setEvent] = useState<string>("all");
  const [sort, setSort] = useState<{ key: Key; dir: 1 | -1 }>({ key: "id", dir: -1 });

  const events = useMemo(() => [...new Set(trades.map((t) => t.event_type))].sort(), [trades]);
  const rows = useMemo(() => {
    const needle = q.trim().toLowerCase();
    const f = trades.filter((t) =>
      (status === "all" || t.status === status) &&
      (event === "all" || t.event_type === event) &&
      (!needle || `${t.ticker} ${t.news_title} ${t.source_label} ${t.id}`.toLowerCase().includes(needle)));
    return [...f].sort((a, b) => {
      const av = a[sort.key], bv = b[sort.key];
      if (av == null && bv == null) return 0;
      if (av == null) return 1;
      if (bv == null) return -1;
      return (av < bv ? -1 : av > bv ? 1 : 0) * sort.dir;
    });
  }, [trades, q, status, event, sort]);

  const exportCsv = () => {
    const blob = new Blob([toCsv(rows)], { type: "text/csv;charset=utf-8" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `anchorline-trades-${new Date().toISOString().slice(0, 10)}.csv`;
    a.click();
    URL.revokeObjectURL(a.href);
  };
  const toggle = (key: Key) => setSort((s) => (s.key === key ? { key, dir: (s.dir * -1) as 1 | -1 } : { key, dir: key === "ticker" || key === "status" ? 1 : -1 }));
  const sel = "h-9 rounded-ctl border border-line bg-surface px-2.5 text-sm text-ink";

  return (
    <Card aria-labelledby="trades-title">
      <CardHeader id="trades-title" title="Trades" desc={`${trades.length} orders this pilot · click a row for the full reasoning`}
        right={<Button size="sm" onClick={exportCsv} disabled={!rows.length}><Download className="h-4 w-4" aria-hidden />Export CSV</Button>} />
      <div className="flex flex-wrap items-center gap-2 px-4 pb-3 pt-4 sm:px-6">
        <label className="relative min-w-[180px] flex-1 sm:max-w-xs">
          <span className="sr-only">Search trades</span>
          <Search className="pointer-events-none absolute left-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-subtle" aria-hidden />
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search ticker or headline"
            className="h-9 w-full rounded-ctl border border-line bg-surface pl-8 pr-3 text-sm placeholder:text-subtle" />
        </label>
        <label className="sr-only" htmlFor="f-status">Status</label>
        <select id="f-status" className={sel} value={status} onChange={(e) => setStatus(e.target.value)}>
          <option value="all">All statuses</option>
          {["open", "closed", "pending", "closing", "cancelled"].map((s) => <option key={s} value={s}>{label(s)}</option>)}
        </select>
        <label className="sr-only" htmlFor="f-event">Event type</label>
        <select id="f-event" className={sel} value={event} onChange={(e) => setEvent(e.target.value)}>
          <option value="all">All events</option>
          {events.map((s) => <option key={s} value={s}>{eventLabel(s)}</option>)}
        </select>
        <span className="ml-auto text-xs text-muted" aria-live="polite">{rows.length} shown</span>
      </div>

      {trades.length === 0 ? (
        <EmptyState title="No trades yet — the pilot starts Mon 14 Dec" body="Trades appear here as soon as the agent places its first order." />
      ) : rows.length === 0 ? (
        <EmptyState title="No trades match these filters" body="Try clearing the search or choosing a different status." />
      ) : (
        <div className="relative overflow-x-auto border-t border-line scrollbar-thin">
          <table className="w-full min-w-[760px] text-sm">
            <caption className="sr-only">Pilot trades. Sortable columns. Activate a row to open trade details.</caption>
            <thead className="bg-sunken/60 text-xs text-muted">
              <tr>
                {COLS.map((c) => {
                  const active = sort.key === c.key;
                  const Icon = active ? (sort.dir === 1 ? ArrowUp : ArrowDown) : ArrowUpDown;
                  return (
                    <th key={c.key} scope="col" aria-sort={active ? (sort.dir === 1 ? "ascending" : "descending") : "none"}
                      className={cn("whitespace-nowrap px-3 py-2 font-medium first:pl-4 last:pr-4 sm:first:pl-6 sm:last:pr-6", c.num ? "text-right" : "text-left")}>
                      <button onClick={() => toggle(c.key)} className={cn("inline-flex items-center gap-1 rounded hover:text-ink", c.num && "flex-row-reverse", active && "text-ink")}>
                        {c.label}<Icon className={cn("h-3.5 w-3.5", !active && "opacity-40")} aria-hidden />
                      </button>
                    </th>
                  );
                })}
              </tr>
            </thead>
            <tbody>
              {rows.map((t) => (
                <tr key={t.id} tabIndex={0} onClick={() => onOpen(t.id)}
                  onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); onOpen(t.id); } }}
                  aria-label={`${t.ticker} trade ${t.id}, ${t.status}, P/L ${sMoney(t.pnl)}. Open details`}
                  className="cursor-pointer border-t border-line transition-colors hover:bg-sunken/60 focus-visible:bg-sunken focus-visible:outline-none">
                  <td className="whitespace-nowrap py-2.5 pl-4 pr-3 sm:pl-6">
                    <div className="flex items-center gap-2">
                      <span>{t.ticker}</span>
                      <span className="text-xs text-subtle">{eventLabel(t.event_type)}</span>
                    </div>
                  </td>
                  <td className="px-3 text-right tnum">{t.qty}</td>
                  <td className="px-3 text-right tnum">{price(t.entry_price)}</td>
                  <td className="px-3 text-right tnum">{price(t.exit_price)}</td>
                  <td className="px-3 text-right"><Delta value={t.pnl} text={sMoney(t.pnl)} /></td>
                  <td className="px-3 text-right"><Delta value={t.return_pct} text={sPct(t.return_pct)} /></td>
                  <td className="px-3 text-right tnum text-muted">{t.hold_days}d</td>
                  <td className="whitespace-nowrap py-2.5 pl-3 pr-4 sm:pr-6"><StatusBadge t={t} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  );
}
