import * as HC from "@radix-ui/react-hover-card";
import { useDashboard } from "../lib/api";
import { eventLabel, money, sMoney } from "../lib/format";
import { Delta } from "./ui";

/** Ticker with a hover card summarising every pilot trade in that symbol. */
export function TickerHover({ ticker, className }: { ticker: string; className?: string }) {
  const { data } = useDashboard();
  const trades = (data?.data.trades ?? []).filter((t) => t.ticker === ticker);
  const pnl = trades.reduce((s, t) => s + (t.pnl ?? 0), 0);
  const pos = data?.data.guardrails.positions.find((p) => p.ticker === ticker);
  return (
    <HC.Root openDelay={250} closeDelay={80}>
      <HC.Trigger asChild>
        <span className={className ?? "font-semibold underline decoration-line decoration-dotted underline-offset-4"} tabIndex={-1}>{ticker}</span>
      </HC.Trigger>
      <HC.Portal>
        <HC.Content sideOffset={6} className="anim-pop z-50 w-64 rounded-card border border-line bg-surface p-3 text-sm shadow-pop">
          <div className="flex items-center justify-between">
            <span className="text-md font-semibold">{ticker}</span>
            {pos ? <span className="text-xs text-muted">Held · {pos.days_left}d left</span> : <span className="text-xs text-muted">Not held</span>}
          </div>
          <dl className="mt-2 grid grid-cols-2 gap-y-1 text-xs">
            <dt className="text-muted">Trades</dt><dd className="text-right tnum">{trades.length}</dd>
            <dt className="text-muted">Net P/L</dt><dd className="text-right"><Delta value={pnl} text={sMoney(pnl)} /></dd>
            {pos && (<><dt className="text-muted">Market value</dt><dd className="text-right tnum">{money(pos.market_value)}</dd></>)}
            {trades[0] && (<><dt className="text-muted">Latest event</dt><dd className="text-right">{eventLabel(trades[0].event_type)}</dd></>)}
          </dl>
          {trades[0] && <p className="mt-2 line-clamp-2 text-xs text-muted">{trades[0].news_title}</p>}
        </HC.Content>
      </HC.Portal>
    </HC.Root>
  );
}
