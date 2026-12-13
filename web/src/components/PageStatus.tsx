import { FlaskConical, RefreshCw } from "lucide-react";
import { useEffect, useState } from "react";
import type { UseQueryResult } from "@tanstack/react-query";
import type { Loaded } from "../lib/api";
import type { Meta } from "../types";
import { fmtDateTime, relTime } from "../lib/format";
import { usePrefs } from "../lib/prefs";
import { cn } from "../lib/utils";

/** Demo banner + "last updated" line. Reserves its height so nothing shifts. */
export function PageStatus<T extends { meta: Meta }>({ q, className }: { q: UseQueryResult<Loaded<T>>; className?: string }) {
  const { tz, demo, setDemo } = usePrefs();
  const [, tick] = useState(0);
  useEffect(() => { const t = setInterval(() => tick((n) => n + 1), 5000); return () => clearInterval(t); }, []);
  const d = q.data;
  const isDemo = !!d && (d.data.meta.demo || d.source === "mock");

  return (
    <div className={cn("space-y-3", className)}>
      {isDemo && (
        <div role="status" className="no-print flex flex-wrap items-center gap-x-3 gap-y-1 rounded-card border border-warn/30 bg-warn-soft px-4 py-2.5 text-sm text-ink">
          <FlaskConical className="h-4 w-4 shrink-0 text-warn" aria-hidden />
          <span className="font-semibold">Demo data</span>
          <span className="text-muted">
            {d!.source === "mock"
              ? "Showing the bundled sample week (API not reachable or mock mode on). Numbers are illustrative."
              : "Clearly-labelled sample data from the server — not the live paper account."}
          </span>
          {d!.source === "api" && demo && (
            <button onClick={() => setDemo(false)} className="ml-auto text-sm font-medium text-accent hover:underline">Show real data</button>
          )}
        </div>
      )}
      <div className="no-print flex min-h-[24px] flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted" aria-live="polite">
        {d ? (
          <>
            <span className="inline-flex items-center gap-1.5">
              <span className={cn("h-1.5 w-1.5 rounded-full", q.isError ? "bg-neg" : "bg-pos")} aria-hidden />
              Updated {relTime(q.dataUpdatedAt)}
            </span>
            <span aria-hidden>·</span>
            <span>Data as of {fmtDateTime(d.data.meta.as_of, tz)}</span>
            {d.data.meta.pilot.day_index != null && (
              <>
                <span aria-hidden>·</span>
                <span>Pilot day {d.data.meta.pilot.day_index} of {d.data.meta.pilot.days_total}</span>
              </>
            )}
            <button
              onClick={() => q.refetch()}
              className="ml-1 inline-flex h-6 items-center gap-1 rounded-ctl px-1.5 text-muted hover:bg-sunken hover:text-ink"
              aria-label="Refresh now"
            >
              <RefreshCw className={cn("h-3.5 w-3.5", q.isFetching && "animate-spin")} aria-hidden /> Refresh
            </button>
          </>
        ) : (
          <span className="skeleton inline-block h-4 w-64" />
        )}
      </div>
    </div>
  );
}
