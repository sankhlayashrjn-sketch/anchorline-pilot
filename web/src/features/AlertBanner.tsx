import { AlertOctagon, AlertTriangle, Info, X } from "lucide-react";
import { useState } from "react";
import type { Alert, Guardrails } from "../types";
import { fmtDateTime } from "../lib/format";
import { usePrefs } from "../lib/prefs";
import { cn } from "../lib/utils";

const STYLE = {
  critical: { Icon: AlertOctagon, cls: "border-neg/40 bg-neg-soft", icon: "text-neg", word: "Critical" },
  warn: { Icon: AlertTriangle, cls: "border-warn/40 bg-warn-soft", icon: "text-warn", word: "Warning" },
  info: { Icon: Info, cls: "border-line bg-surface", icon: "text-accent", word: "Info" },
} as const;

export function AlertBanner({ alerts, guardrails }: { alerts: Alert[]; guardrails: Guardrails }) {
  const { tz } = usePrefs();
  const [dismissed, setDismissed] = useState<string[]>([]);
  const list: Alert[] = [...alerts];
  if (!guardrails.trading_enabled) list.unshift({ id: "__kill", level: "critical", title: "Trading halted — kill switch engaged", detail: guardrails.kill_reason ?? "The agent will not open or manage positions until re-enabled.", at: "" });
  const order = { critical: 0, warn: 1, info: 2 };
  const shown = list.filter((a) => !dismissed.includes(a.id)).sort((a, b) => order[a.level] - order[b.level]);
  if (!shown.length) return null;
  return (
    <div className="space-y-2" role="region" aria-label="Alerts">
      {shown.map((a) => {
        const s = STYLE[a.level];
        return (
          <div key={a.id} role={a.level === "critical" ? "alert" : "status"} className={cn("flex items-start gap-3 rounded-card border px-4 py-3 shadow-card", s.cls)}>
            <s.Icon className={cn("mt-0.5 h-4 w-4 shrink-0", s.icon)} aria-hidden />
            <div className="min-w-0 flex-1 text-sm">
              <span className="sr-only">{s.word}: </span>
              <span className="font-semibold">{a.title}</span> <span className="text-muted">— {a.detail}</span>
              {a.at && <span className="ml-1 whitespace-nowrap text-xs text-subtle">{fmtDateTime(a.at, tz)}</span>}
            </div>
            {a.level !== "critical" && (
              <button onClick={() => setDismissed((d) => [...d, a.id])} className="grid h-7 w-7 shrink-0 place-items-center rounded-ctl text-muted hover:bg-sunken hover:text-ink" aria-label={`Dismiss alert: ${a.title}`}><X className="h-4 w-4" /></button>
            )}
          </div>
        );
      })}
    </div>
  );
}
