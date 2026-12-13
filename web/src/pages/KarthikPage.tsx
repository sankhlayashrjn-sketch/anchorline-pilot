import { useMemo } from "react";
import { useSearchParams } from "react-router-dom";
import { motion } from "framer-motion";
import * as TT from "@radix-ui/react-tooltip";
import { useDashboard } from "../lib/api";
import { PageStatus } from "../components/PageStatus";
import { Card, ErrorState, Skeleton } from "../components/ui";
import { Hero } from "../features/Hero";
import { TradeTable } from "../features/TradeTable";
import { TradeDrawer } from "../features/TradeDrawer";
import { GuardrailPanel } from "../features/Guardrails";
import { CostPanel } from "../features/Costs";
import { TrustBoard } from "../features/Trust";
import { InboxLog, RulesPanel } from "../features/Rules";
import { ActivityTimeline } from "../features/Activity";
import { AlertBanner } from "../features/AlertBanner";

function DashboardSkeleton() {
  return (
    <div className="space-y-6" aria-busy="true" aria-label="Loading dashboard">
      <Card className="p-6"><Skeleton className="h-4 w-32" /><Skeleton className="mt-3 h-12 w-72" /><Skeleton className="mt-3 h-4 w-80" /><Skeleton className="mt-6 h-[280px] w-full" /></Card>
      <Card className="p-6"><Skeleton className="h-5 w-40" />{[0, 1, 2, 3, 4, 5].map((i) => <Skeleton key={i} className="mt-4 h-8 w-full" />)}</Card>
      <div className="grid gap-6 lg:grid-cols-2"><Card className="h-[420px] p-6"><Skeleton className="h-full" /></Card><Card className="h-[420px] p-6"><Skeleton className="h-full" /></Card></div>
    </div>
  );
}

export default function KarthikPage() {
  const q = useDashboard();
  const [sp, setSp] = useSearchParams();
  const tradeId = Number(sp.get("trade")) || null;
  const d = q.data?.data;
  const trade = useMemo(() => d?.trades.find((t) => t.id === tradeId) ?? null, [d, tradeId]);

  const openTrade = (id: number) => { const n = new URLSearchParams(sp); n.set("trade", String(id)); setSp(n); };
  const closeTrade = () => { const n = new URLSearchParams(sp); n.delete("trade"); setSp(n, { replace: true }); };

  return (
    <TT.Provider>
      <div className="space-y-6">
        <PageStatus q={q} />
        {q.isPending ? <DashboardSkeleton /> : q.isError && !d ? (
          <Card><ErrorState error={q.error} onRetry={() => q.refetch()} /></Card>
        ) : d ? (
          <motion.div initial={{ y: 6 }} animate={{ y: 0 }} transition={{ duration: 0.25 }} className="space-y-6">
            <AlertBanner alerts={d.alerts} guardrails={d.guardrails} />
            <Hero d={d} onTrade={openTrade} />
            <TradeTable trades={d.trades} onOpen={openTrade} />
            <div className="grid items-start gap-6 lg:grid-cols-2">
              <GuardrailPanel g={d.guardrails} onTrade={openTrade} />
              <div className="space-y-6">
                <CostPanel c={d.costs} completed={d.hero.completed_trades} />
                <TrustBoard sources={d.trust} />
              </div>
            </div>
            <div className="grid items-start gap-6 lg:grid-cols-2">
              <RulesPanel rules={d.rules} />
              <InboxLog items={d.inbox} />
            </div>
            <ActivityTimeline items={d.activity} />
            <TradeDrawer trade={trade} open={!!trade} onOpenChange={(o) => !o && closeTrade()} />
          </motion.div>
        ) : null}
      </div>
    </TT.Provider>
  );
}
