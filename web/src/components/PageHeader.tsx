import { RefreshCw } from "lucide-react";
import type { ReactNode } from "react";
import type { UseQueryResult } from "@tanstack/react-query";
import type { Meta } from "../types";
import { daysUntil, fmtDateTime, fmtPlainDate, pilotPhase, relTime } from "../lib/format";
import { usePrefs } from "../lib/prefs";
import { cn } from "../lib/utils";
import { MarketPill, useNow } from "./Header";
import { Badge, StatusDot } from "./ui";

/** Pilot phase chip: "Starts Mon 14 Dec · in 1 day" / "Day 2 of 5" / "Pilot complete". */
export function PilotChip({ meta }: { meta: Meta }) {
  const phase = pilotPhase(meta);
  if (phase === "before") {
    const n = daysUntil(meta.as_of, meta.pilot.start);
    return <Badge tone="accent">Starts {fmtPlainDate(meta.pilot.start)}{n > 0 ? ` · in ${n} day${n === 1 ? "" : "s"}` : ""}</Badge>;
  }
  if (phase === "after") return <Badge>Pilot complete</Badge>;
  return <Badge tone="pos">Day {meta.pilot.day_index ?? "—"} of {meta.pilot.days_total}</Badge>;
}

/** Page title + freshness line. Reserves its height so nothing shifts while loading. */
export function PageHeader<T extends { meta: Meta }>({ title, eyebrow, q, right, className, market }: { title: ReactNode; eyebrow?: ReactNode; q?: UseQueryResult<T>; right?: ReactNode; className?: string; market?: boolean }) {
  const { tz } = usePrefs();
  useNow(5000);
  const d = q?.data;
  return (
    <div className={cn("flex flex-wrap items-end justify-between gap-x-6 gap-y-3", className)}>
      <div className="min-w-0">
        {eyebrow && <p className="mb-1 text-sm font-medium text-muted">{eyebrow}</p>}
        <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
        {q && (
          <div className="no-print mt-2 flex min-h-[24px] flex-wrap items-center gap-x-3 gap-y-1.5 text-xs text-muted" aria-live="polite">
            {d ? (
              <>
                <PilotChip meta={d.meta} />
                <StatusDot tone={q.isError ? "neg" : "pos"}>
                  <span title={`Data as of ${fmtDateTime(d.meta.as_of, tz)}`}>{q.isError ? "Offline · showing last data" : `Updated ${relTime(q.dataUpdatedAt)}`}</span>
                </StatusDot>
                <button onClick={() => q.refetch()} className="-ml-1 inline-flex h-7 items-center gap-1 rounded-ctl px-1.5 font-medium text-muted transition-colors hover:bg-sunken hover:text-ink" aria-label="Refresh now">
                  <RefreshCw className={cn("h-3.5 w-3.5", q.isFetching && "animate-spin")} aria-hidden /><span className="hidden sm:inline">Refresh</span>
                </button>
              </>
            ) : <span className="skeleton inline-block h-5 w-56" />}
          </div>
        )}
      </div>
      {(right || market) && (
        <div className="no-print flex flex-wrap items-center gap-2">
          {market && <MarketPill className="lg:hidden" />}
          {right}
        </div>
      )}
    </div>
  );
}
