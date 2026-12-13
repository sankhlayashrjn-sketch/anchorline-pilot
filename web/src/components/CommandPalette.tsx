import { Command } from "cmdk";
import { useNavigate } from "react-router-dom";
import { ArrowRight, Hash, LayoutDashboard, Moon, Clock, Users, FileText, Tag } from "lucide-react";
import { useDashboard } from "../lib/api";
import { usePrefs } from "../lib/prefs";
import { sPct } from "../lib/format";

export function CommandPalette({ open, onOpenChange }: { open: boolean; onOpenChange: (o: boolean) => void }) {
  const nav = useNavigate();
  const { data } = useDashboard();
  const { setTheme, resolved, tz, setTz } = usePrefs();
  const trades = data?.data.trades ?? [];
  const tickers = [...new Set(trades.map((t) => t.ticker))].sort();
  const go = (to: string) => { onOpenChange(false); nav(to); };

  const item = "flex cursor-pointer items-center gap-2.5 rounded-ctl px-3 py-2 text-sm text-ink aria-selected:bg-sunken data-[selected=true]:bg-sunken";
  const group = "px-1 py-1 [&_[cmdk-group-heading]]:px-3 [&_[cmdk-group-heading]]:pb-1 [&_[cmdk-group-heading]]:pt-2 [&_[cmdk-group-heading]]:text-2xs [&_[cmdk-group-heading]]:font-semibold [&_[cmdk-group-heading]]:uppercase [&_[cmdk-group-heading]]:tracking-wide [&_[cmdk-group-heading]]:text-subtle";

  return (
    <Command.Dialog
      open={open}
      onOpenChange={onOpenChange}
      label="Command palette"
      overlayClassName="anim-overlay fixed inset-0 z-40 bg-black/40"
      contentClassName="anim-pop fixed left-1/2 top-[12vh] z-50 w-[calc(100vw-24px)] max-w-xl -translate-x-1/2 overflow-hidden rounded-card border border-line bg-surface shadow-pop"
    >
      <Command.Input
        placeholder="Jump to a view, trade or ticker…"
        className="h-12 w-full border-b border-line bg-transparent px-4 text-base text-ink placeholder:text-subtle focus:outline-none"
      />
      <Command.List className="max-h-[60vh] overflow-y-auto p-1 scrollbar-thin">
        <Command.Empty className="px-4 py-8 text-center text-sm text-muted">No matches.</Command.Empty>
        <Command.Group heading="Views" className={group}>
          <Command.Item className={item} onSelect={() => go("/")}><LayoutDashboard className="h-4 w-4 text-subtle" aria-hidden />Karthik — full picture</Command.Item>
          <Command.Item className={item} onSelect={() => go("/family/demo")}><Users className="h-4 w-4 text-subtle" aria-hidden />Family view (illustrative)</Command.Item>
          <Command.Item className={item} onSelect={() => go("/summary")}><FileText className="h-4 w-4 text-subtle" aria-hidden />Mr Anand — one-page summary</Command.Item>
        </Command.Group>
        {tickers.length > 0 && (
          <Command.Group heading="Tickers" className={group}>
            {tickers.map((tk) => {
              const latest = trades.find((t) => t.ticker === tk)!;
              return (
                <Command.Item key={tk} value={`ticker ${tk}`} className={item} onSelect={() => go(`/?trade=${latest.id}`)}>
                  <Tag className="h-4 w-4 text-subtle" aria-hidden /><span className="font-medium">{tk}</span>
                  <span className="ml-auto text-xs text-muted">{trades.filter((t) => t.ticker === tk).length} trade(s)</span>
                </Command.Item>
              );
            })}
          </Command.Group>
        )}
        {trades.length > 0 && (
          <Command.Group heading="Trades" className={group}>
            {trades.map((t) => (
              <Command.Item key={t.id} value={`trade ${t.id} ${t.ticker} ${t.status} ${t.event_type}`} className={item} onSelect={() => go(`/?trade=${t.id}`)}>
                <Hash className="h-4 w-4 text-subtle" aria-hidden />
                <span className="tnum text-muted">{t.id}</span><span className="font-medium">{t.ticker}</span>
                <span className="text-xs text-muted">{t.status}</span>
                <span className="ml-auto tnum text-xs text-muted">{sPct(t.return_pct)}</span>
              </Command.Item>
            ))}
          </Command.Group>
        )}
        <Command.Group heading="Settings" className={group}>
          <Command.Item className={item} onSelect={() => { setTheme(resolved === "dark" ? "light" : "dark"); onOpenChange(false); }}>
            <Moon className="h-4 w-4 text-subtle" aria-hidden />Switch to {resolved === "dark" ? "light" : "dark"} theme
          </Command.Item>
          <Command.Item className={item} onSelect={() => { setTz(tz === "IST" ? "ET" : "IST"); onOpenChange(false); }}>
            <Clock className="h-4 w-4 text-subtle" aria-hidden />Show times in {tz === "IST" ? "US Eastern" : "IST"}
          </Command.Item>
        </Command.Group>
      </Command.List>
      <div className="flex items-center justify-between border-t border-line px-4 py-2 text-2xs text-subtle">
        <span>↑↓ to move · Enter to open · Esc to close</span>
        <ArrowRight className="h-3.5 w-3.5" aria-hidden />
      </div>
    </Command.Dialog>
  );
}
