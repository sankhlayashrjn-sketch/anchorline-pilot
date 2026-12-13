import { RefreshCw } from "lucide-react";
import { useEffect, useState } from "react";
import type { UseQueryResult } from "@tanstack/react-query";
import type { Meta } from "../types";
import { fmtDateTime, relTime } from "../lib/format";
import { usePrefs } from "../lib/prefs";
import { cn } from "../lib/utils";

/** "Last updated" line. Reserves its height so nothing shifts. */
export function PageStatus<T extends { meta: Meta }>({ q, className }: { q: UseQueryResult<T>; className?: string }) {
  const { tz } = usePrefs();
  const [, tick] = useState(0);
  useEffect(() => { const t = setInterval(() => tick((n) => n + 1), 5000); return () => clearInterval(t); }, []);
  const d = q.data;

  return (
    <div className={cn("space-y-3", className)}>
      <div className="no-print flex min-h-[24px] flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted" aria-live="polite">
        {d ? (
          <>
            <span className="inline-flex items-center gap-1.5">
              <span className={cn("h-1.5 w-1.5 rounded-full", q.isError ? "bg-neg" : "bg-pos")} aria-hidden />
              Updated {relTime(q.dataUpdatedAt)}
            </span>
            <span aria-hidden>·</span>
            <span>Data as of {fmtDateTime(d.meta.as_of, tz)}</span>
            {d.meta.pilot.day_index != null && (
              <>
                <span aria-hidden>·</span>
                <span>Pilot day {d.meta.pilot.day_index} of {d.meta.pilot.days_total}</span>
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
