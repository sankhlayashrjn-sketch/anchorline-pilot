import { CheckCircle2, ExternalLink, XCircle } from "lucide-react";
import type { ReactNode } from "react";
import type { Trade } from "../types";
import { conf, eventLabel, fmtDateTime, fmtPlainDate, label, money, pct, price, sMoney, sPct } from "../lib/format";
import { usePrefs } from "../lib/prefs";
import { Badge, Delta, Sheet } from "../components/ui";
import { StatusBadge } from "./TradeTable";

function Row({ k, children }: { k: string; children: ReactNode }) {
  return (
    <div className="flex items-baseline justify-between gap-4 py-1.5">
      <dt className="text-sm text-muted">{k}</dt>
      <dd className="min-w-0 text-right text-sm">{children}</dd>
    </div>
  );
}
function Meter({ value, label: l }: { value: number; label: string }) {
  return (
    <div>
      <div className="flex items-baseline justify-between text-sm"><span className="text-muted">{l}</span><span className="tnum font-semibold">{conf(value)}</span></div>
      <div className="mt-1.5 h-1.5 rounded-full bg-accent-soft" role="meter" aria-label={l} aria-valuemin={0} aria-valuemax={1} aria-valuenow={value}>
        <div className="h-full rounded-full bg-accent" style={{ width: `${Math.round(value * 100)}%` }} />
      </div>
    </div>
  );
}
const Section = ({ title, children }: { title: string; children: ReactNode }) => (
  <section className="border-t border-line pt-4 first:border-0 first:pt-0">
    <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-subtle">{title}</h3>
    {children}
  </section>
);

function outcome(t: Trade) {
  if (t.status === "closed") {
    const r = t.exit_reason;
    const why = r === "stop_loss" ? "The protective stop-loss sold it automatically to cap the loss."
      : r === "take_profit" ? "Sold once the expected move had played out."
      : r === "time_exit" ? "Sold at its holding deadline, as the rules require."
      : r === "rule_change" ? "Sold because a rule change made the position non-compliant."
      : r === "rule_change_close" ? "Sold because the investment head asked by email to sell this position."
      : r === "rule_change_close_all" ? "Sold because the investment head asked by email to close all positions."
      : r === "pilot_end" ? "Sold at the end of the pilot." : r ? `Exit reason: ${label(r)}.` : "";
    return why;
  }
  if (t.status === "open") return `Still held. It must be sold by ${fmtPlainDate(t.deadline)}; the stop-loss protects the downside meanwhile.`;
  if (t.status === "cancelled") return "The order was cancelled before it filled, so no money was at risk.";
  if (t.status === "pending") return "The order is working and has not filled yet.";
  return "Exit order submitted, waiting for fill.";
}

export function TradeDrawer({ trade, open, onOpenChange }: { trade: Trade | null; open: boolean; onOpenChange: (o: boolean) => void }) {
  const { tz } = usePrefs();
  const t = trade;
  return (
    <Sheet open={open} onOpenChange={onOpenChange}
      title={t ? <span className="flex items-center gap-2">{t.ticker}<span className="text-sm font-normal text-muted">#{t.id} · long</span></span> : "Trade"}
      desc={t ? "Why this trade" : undefined}>
      {t && (
        <div className="space-y-5">
          <div className="flex flex-wrap items-center gap-2">
            <StatusBadge t={t} />
            <Badge>{eventLabel(t.event_type)}</Badge>
            <Badge>{t.source_label}</Badge>
          </div>

          <div className="grid grid-cols-2 gap-4 rounded-card bg-sunken/70 p-4">
            <div>
              <div className="text-xs text-muted">{t.status === "open" ? "Unrealised P/L" : "Realised P/L"}</div>
              <div className="mt-1 text-xl font-semibold"><Delta size="md" value={t.pnl} text={sMoney(t.pnl)} /></div>
            </div>
            <div>
              <div className="text-xs text-muted">Return</div>
              <div className="mt-1 text-xl font-semibold"><Delta size="md" value={t.return_pct} text={sPct(t.return_pct)} /></div>
            </div>
          </div>

          <Section title="The reasoning">
            <p className="text-base leading-relaxed">{t.reason}</p>
            <a href={t.news_url} target="_blank" rel="noopener noreferrer"
              className="mt-3 flex items-start gap-2 rounded-ctl border border-line p-3 text-sm hover:bg-sunken">
              <ExternalLink className="mt-0.5 h-4 w-4 shrink-0 text-accent" aria-hidden />
              <span className="min-w-0">
                <span className="block font-medium text-ink">{t.news_title}</span>
                <span className="block text-xs text-muted">{t.source_label} · published {fmtDateTime(t.news_published_at, tz)} · opens in a new tab</span>
              </span>
            </a>
          </Section>

          <Section title="Confidence">
            <div className="space-y-3">
              <Meter value={t.llm_confidence} label="LLM confidence" />
              <Meter value={t.trust_at_entry} label="Source trust at entry" />
              <Meter value={t.combined_confidence} label="Combined confidence" />
            </div>
          </Section>

          <Section title="Execution">
            <dl className="divide-y divide-line/70">
              <Row k="Quantity"><span className="tnum">{t.qty} shares</span></Row>
              <Row k="Entry"><span className="tnum">{price(t.entry_price)}</span> <span className="text-muted">· {fmtDateTime(t.entry_at, tz)}</span></Row>
              <Row k="Exit"><span className="tnum">{price(t.exit_price)}</span> {t.exit_at && <span className="text-muted">· {fmtDateTime(t.exit_at, tz)}</span>}</Row>
              <Row k="Stop price"><span className="tnum">{price(t.stop_price)}</span></Row>
              <Row k="Position size at entry"><span className="tnum">{pct(t.position_pct_at_entry)}</span>{t.entry_price && <span className="text-muted"> · {money(t.entry_price * t.qty)}</span>}</Row>
              <Row k="Held / deadline"><span className="tnum">{t.status === "pending" ? "Order placed" : t.status === "closed" ? `Held ${t.hold_days} trading day${t.hold_days === 1 ? "" : "s"}` : `Day ${t.hold_days} (bought day = day 1)`}</span> <span className="text-muted">· sell by {fmtPlainDate(t.deadline)}</span></Row>
              <Row k="Entry order"><code className="break-all text-xs">{t.entry_order_id ?? "—"}</code></Row>
              <Row k="Client order ID"><code className="break-all text-xs">{t.entry_client_order_id ?? "—"}</code></Row>
              <Row k="Stop order"><code className="break-all text-xs">{t.stop_order_id ?? "—"}</code></Row>
              <Row k="Exit order"><code className="break-all text-xs">{t.exit_order_id ?? "—"}</code></Row>
            </dl>
          </Section>

          <Section title={`Guardrail checks at entry (${t.checks.filter((c) => c.passed).length}/${t.checks.length} passed)`}>
            <ul className="space-y-2">
              {t.checks.map((c) => (
                <li key={c.name} className="flex items-start gap-2.5">
                  {c.passed ? <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-pos" aria-label="Passed" /> : <XCircle className="mt-0.5 h-4 w-4 shrink-0 text-neg" aria-label="Failed" />}
                  <span className="text-sm"><span className="font-medium">{c.name}</span><span className="block text-xs text-muted">{c.detail}</span></span>
                </li>
              ))}
              {t.checks.length === 0 && <li className="text-sm text-muted">No checks recorded.</li>}
            </ul>
          </Section>

          <Section title="Outcome">
            <p className="text-sm">{outcome(t)}</p>
          </Section>
        </div>
      )}
    </Sheet>
  );
}
