import { useMemo, useRef } from "react";
import { useSearchParams } from "react-router-dom";
import * as TT from "@radix-ui/react-tooltip";
import { useDashboard } from "../lib/api";
import { PageHeader } from "../components/PageHeader";
import { Card, ErrorState, LEVEL, Skeleton, Tabs, tabPanelProps } from "../components/ui";
import { cn } from "../lib/utils";
import { Hero, riskState } from "../features/Hero";
import { TradeTable } from "../features/TradeTable";
import { TradeDrawer } from "../features/TradeDrawer";
import { GuardrailPanel } from "../features/Guardrails";
import { CostPanel } from "../features/Costs";
import { TrustBoard } from "../features/Trust";
import { InboxLog, RulesPanel } from "../features/Rules";
import { ActivityTimeline } from "../features/Activity";
import { AlertBanner } from "../features/AlertBanner";

const TABS = ["risk", "activity", "rules", "sources", "costs"] as const;
type Tab = (typeof TABS)[number];

function DashboardSkeleton() {
  return (
    <div className="space-y-6" aria-busy="true" aria-label="Loading dashboard">
      <Card className="p-6"><Skeleton className="h-4 w-28" /><Skeleton className="mt-3 h-12 w-72" /><Skeleton className="mt-3 h-4 w-64" /><Skeleton className="mt-8 h-[240px] w-full" /></Card>
      <Card className="p-6"><Skeleton className="h-5 w-32" />{[0, 1, 2, 3].map((i) => <Skeleton key={i} className="mt-4 h-9 w-full" />)}</Card>
    </div>
  );
}

const Count = ({ n }: { n: number }) => n > 0 ? <span className="rounded-full bg-sunken px-1.5 text-2xs tnum text-muted ring-1 ring-inset ring-line">{n}</span> : null;

export default function KarthikPage() {
  const q = useDashboard();
  const [sp, setSp] = useSearchParams();
  const detailsRef = useRef<HTMLDivElement>(null);
  const tradeId = Number(sp.get("trade")) || null;
  const tabParam = sp.get("tab") as Tab | null;
  const tab: Tab = tabParam && TABS.includes(tabParam) ? tabParam : "risk";
  const d = q.data;
  const trade = useMemo(() => d?.trades.find((t) => t.id === tradeId) ?? null, [d, tradeId]);

  const openTrade = (id: number) => { const n = new URLSearchParams(sp); n.set("trade", String(id)); setSp(n); };
  const closeTrade = () => { const n = new URLSearchParams(sp); n.delete("trade"); setSp(n, { replace: true }); };
  const setTab = (t: Tab) => { const n = new URLSearchParams(sp); if (t === "risk") n.delete("tab"); else n.set("tab", t); setSp(n, { replace: true }); };
  const goRisk = () => { setTab("risk"); detailsRef.current?.scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "start" }); };

  const risk = d ? riskState(d) : null;

  return (
    <TT.Provider>
      <div className="space-y-6">
        <PageHeader q={q} market eyebrow="Karthik · investment analyst" title="Overview" />
        {q.isPending ? <DashboardSkeleton /> : q.isError && !d ? (
          <Card><ErrorState error={q.error} onRetry={() => q.refetch()} /></Card>
        ) : d ? (
          <div className="anim-rise space-y-6">
            <AlertBanner alerts={d.alerts} guardrails={d.guardrails} />
            <Hero d={d} onTrade={openTrade} onRisk={goRisk} />
            <TradeTable trades={d.trades} onOpen={openTrade} />

            <section ref={detailsRef} aria-label="Details" className="scroll-mt-20 space-y-5">
              <Tabs idPrefix="ov" label="Details" value={tab} onChange={setTab} tabs={[
                { value: "risk", label: "Risk", badge: risk && risk.level !== "ok" ? <><span className={cn("h-2 w-2 rounded-full", risk.level === "warn" ? "bg-warn" : "bg-neg")} aria-hidden /><span className="sr-only">({LEVEL[risk.level].text})</span></> : null },
                { value: "activity", label: "Activity", badge: <Count n={d.activity.length} /> },
                { value: "rules", label: "Rules & inbox", badge: <span className="text-2xs font-semibold text-subtle tnum">v{d.rules.active.version}</span> },
                { value: "sources", label: "Source trust" },
                { value: "costs", label: "Costs" },
              ]} />
              <div {...tabPanelProps("ov", tab)} key={tab} className="anim-rise min-h-[60vh] focus-visible:outline-none">
                {tab === "risk" && <GuardrailPanel g={d.guardrails} onTrade={openTrade} />}
                {tab === "activity" && <ActivityTimeline items={d.activity} />}
                {tab === "rules" && (
                  <div className="grid items-start gap-6 lg:grid-cols-2">
                    <RulesPanel rules={d.rules} />
                    <InboxLog items={d.inbox} />
                  </div>
                )}
                {tab === "sources" && <TrustBoard sources={d.trust} />}
                {tab === "costs" && <CostPanel c={d.costs} completed={d.hero.completed_trades} />}
              </div>
            </section>
            <TradeDrawer trade={trade} open={!!trade} onOpenChange={(o) => !o && closeTrade()} />
          </div>
        ) : null}
      </div>
    </TT.Provider>
  );
}
