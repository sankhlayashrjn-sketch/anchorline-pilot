import { useState } from "react";
import { Mail, ShieldAlert, ShieldCheck } from "lucide-react";
import type { InboxItem, RuleVersion, Rules } from "../types";
import { eventLabel, fmtDateTime, label } from "../lib/format";
import { usePrefs } from "../lib/prefs";
import { cn } from "../lib/utils";
import { Badge, Card, CardHeader, EmptyState, Segmented } from "../components/ui";

const fmtVal = (v: RuleVersion["params"][string]) =>
  Array.isArray(v) ? v.map((x) => eventLabel(x)).join(", ") : typeof v === "boolean" ? (v ? "Yes" : "No") : String(v);
const UNIT: Record<string, string> = { _pct: "%", _days: " days" };
const withUnit = (k: string, v: RuleVersion["params"][string]) => {
  const s = fmtVal(v);
  const u = Object.entries(UNIT).find(([suf]) => k.endsWith(suf));
  return typeof v === "number" && u ? `${s}${u[1]}` : s;
};

export function RulesPanel({ rules }: { rules: Rules }) {
  const { tz } = usePrefs();
  const [tab, setTab] = useState<"params" | "history">("params");
  const a = rules.active;
  const prev = rules.history.find((h) => h.version === a.version - 1);
  return (
    <Card aria-labelledby="rules-title">
      <CardHeader id="rules-title" title={<span className="flex items-center gap-2">Active rules <Badge tone="accent">v{a.version}</Badge></span>}
        desc={a.email_subject ? <>Changed by email: <span className="text-ink">“{a.email_subject}”</span></> : a.summary}
        right={<Segmented label="Rules view" value={tab} onChange={setTab} options={[{ value: "params", label: "Parameters" }, { value: "history", label: `History (${rules.history.length})` }]} />} />
      {tab === "params" ? (
        <div className="relative overflow-x-auto px-4 pb-4 pt-3 sm:px-6">
          <table className="w-full text-sm">
            <caption className="sr-only">Current rule parameters</caption>
            <tbody>
              {Object.entries(a.params).map(([k, v]) => {
                const changed = prev && JSON.stringify(prev.params[k]) !== JSON.stringify(v);
                return (
                  <tr key={k} className="border-b border-line last:border-0">
                    <th scope="row" className="whitespace-nowrap py-2 pr-4 text-left align-top font-normal text-muted">{label(k.replace(/_pct$|_days$/, ""))}</th>
                    <td className="py-2 text-right tnum">
                      {changed && <span className="mr-2 text-xs text-subtle line-through">{withUnit(k, prev!.params[k])}</span>}
                      <span className={cn(changed && "font-semibold")}>{withUnit(k, v)}</span>
                      {changed && <Badge tone="accent" className="ml-2">changed</Badge>}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      ) : (
        <ol className="space-y-0 px-4 pb-4 pt-3 sm:px-6">
          {rules.history.map((r) => (
            <li key={r.version} className="relative border-l border-line pb-4 pl-5 last:pb-0">
              <span className={cn("absolute -left-[5px] top-1.5 h-2.5 w-2.5 rounded-full ring-2 ring-surface", r.version === a.version ? "bg-accent" : "bg-line")} aria-hidden />
              <div className="flex flex-wrap items-center gap-2 text-sm"><span className="font-semibold">v{r.version}</span>{r.version === a.version && <Badge tone="accent">active</Badge>}<span className="text-xs text-muted">{fmtDateTime(r.created_at, tz)} · {r.source}</span></div>
              <p className="mt-0.5 text-sm">{r.summary}</p>
              {r.email_subject && <p className="mt-1 inline-flex items-center gap-1.5 text-xs text-muted"><Mail className="h-3.5 w-3.5" aria-hidden />“{r.email_subject}”</p>}
            </li>
          ))}
        </ol>
      )}
    </Card>
  );
}

const ACTION: Record<InboxItem["action"], { tone: "pos" | "neg" | "warn" | "neutral" | "accent"; text: string }> = {
  applied: { tone: "pos", text: "Applied" },
  refused: { tone: "neg", text: "Refused" },
  clarification_requested: { tone: "warn", text: "Asked to clarify" },
  logged: { tone: "neutral", text: "Logged" },
  replied: { tone: "accent", text: "Replied" },
};

export function InboxLog({ items }: { items: InboxItem[] }) {
  const { tz } = usePrefs();
  const [f, setF] = useState<"all" | InboxItem["action"]>("all");
  const shown = items.filter((i) => f === "all" || i.action === f);
  return (
    <Card aria-labelledby="inbox-title">
      <CardHeader id="inbox-title" title="Inbox log" desc="Every email the agent received and what it did. Only verified assessor emails can change rules." />
      {items.length === 0 ? <EmptyState icon={Mail} title="No emails yet" body="When the assessor emails a rule change, it shows here with what the agent did about it." /> : <>
      <div className="flex flex-wrap gap-1.5 px-4 pt-4 sm:px-6" role="group" aria-label="Filter by action">
        {(["all", "applied", "refused", "clarification_requested", "replied", "logged"] as const).map((k) => {
          const n = k === "all" ? items.length : items.filter((i) => i.action === k).length;
          return (
            <button key={k} onClick={() => setF(k)} aria-pressed={f === k}
              className={cn("h-8 rounded-full border px-3 text-xs font-medium transition-colors", f === k ? "border-ink bg-ink text-page" : "border-line text-muted hover:text-ink")}>
              {k === "all" ? "All" : ACTION[k].text} <span className="tnum opacity-70">{n}</span>
            </button>
          );
        })}
      </div>
      {shown.length === 0 ? <EmptyState title="Nothing here" body="No emails with this outcome yet." /> : (
        <ul className="mt-3 divide-y divide-line border-t border-line">
          {shown.map((m) => (
            <li key={m.id} className="px-4 py-3 sm:px-6">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div className="min-w-0">
                  <p className="text-sm font-medium">{m.subject}</p>
                  <p className="mt-0.5 flex flex-wrap items-center gap-1.5 text-xs text-muted">
                    {m.verified ? <ShieldCheck className="h-3.5 w-3.5 text-pos" aria-label="Verified sender" /> : <ShieldAlert className="h-3.5 w-3.5 text-neg" aria-label="Unverified sender" />}
                    <span className="break-all">{m.from}</span>
                    <span aria-hidden>·</span>
                    <span>{fmtDateTime(m.received_at, tz)}</span>
                  </p>
                </div>
                <div className="flex shrink-0 items-center gap-1.5">
                  <Badge>{label(m.classification)}</Badge>
                  <Badge tone={ACTION[m.action].tone}>{ACTION[m.action].text}</Badge>
                </div>
              </div>
              <p className="mt-1.5 text-sm text-muted">{m.detail}</p>
            </li>
          ))}
        </ul>
      )}
      </>}
    </Card>
  );
}
