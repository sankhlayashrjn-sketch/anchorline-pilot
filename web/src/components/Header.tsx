import { NavLink, Link } from "react-router-dom";
import { Anchor, FileText, LayoutDashboard, Monitor, Moon, Settings, Sun, Users } from "lucide-react";
import { useEffect, useState } from "react";
import { usePrefs } from "../lib/prefs";
import { useDashboard } from "../lib/api";
import { duration, fmtDateTime } from "../lib/format";
import { cn } from "../lib/utils";
import { IconButton, Segmented, StatusDot } from "./ui";

export const NAV = [
  { to: "/", label: "Overview", hint: "Karthik · full detail", Icon: LayoutDashboard },
  { to: "/family", label: "Family", hint: "Client family view", Icon: Users },
  { to: "/summary", label: "Summary", hint: "Mr Anand · one-page summary", Icon: FileText },
  { to: "/settings", label: "Settings", hint: "Budget, families and email", Icon: Settings },
] as const;

export function useNow(ms = 1000) {
  const [now, setNow] = useState(Date.now());
  useEffect(() => { const t = setInterval(() => setNow(Date.now()), ms); return () => clearInterval(t); }, [ms]);
  return now;
}

export function MarketPill({ className }: { className?: string }) {
  const { data } = useDashboard();
  const { tz } = usePrefs();
  const now = useNow(15_000);
  const m = data?.market;
  if (!m) return null;
  const target = m.is_open ? m.next_close : m.next_open;
  const left = target ? duration(new Date(target).getTime() - now) : null;
  return (
    <span className={cn("inline-flex h-8 items-center whitespace-nowrap rounded-full border border-line bg-surface px-3 text-xs font-medium tnum shadow-card", className)}
      title={target ? `${m.is_open ? "Closes" : "Opens"} ${fmtDateTime(target, tz)}` : undefined}>
      <StatusDot tone={m.is_open ? "pos" : "neutral"} pulse={m.is_open}>
        <span>US market {m.is_open ? "open" : "closed"}{left && <span className="text-muted"> · {m.is_open ? "closes" : "opens"} in {left}</span>}</span>
      </StatusDot>
    </span>
  );
}

function ThemeButton() {
  const { theme, setTheme } = usePrefs();
  const next = theme === "light" ? "dark" : theme === "dark" ? "system" : "light";
  const Icon = theme === "light" ? Sun : theme === "dark" ? Moon : Monitor;
  return <IconButton label={`Theme: ${theme}. Switch to ${next}`} onClick={() => setTheme(next)}><Icon className="h-[18px] w-[18px]" aria-hidden /></IconButton>;
}

export function Header() {
  const { tz, setTz } = usePrefs();
  return (
    <>
      <header className="no-print sticky top-0 z-30 border-b border-line bg-page/40 backdrop-blur-2xl backdrop-saturate-150">
        <div className="mx-auto flex h-14 max-w-[1200px] items-center gap-2 px-4 sm:gap-4 sm:px-6">
          <Link to="/" className="flex items-center gap-2.5 rounded-ctl pr-2" aria-label="Anchorline Capital — overview">
            <span className="grid h-8 w-8 place-items-center rounded-[10px] bg-gradient-to-br from-accent to-[var(--c-3)] text-accent-fg shadow-glow"><Anchor className="h-4 w-4" aria-hidden /></span>
            <span className="leading-none">
              <span className="block text-sm font-semibold tracking-tight">Anchorline</span>
              <span className="mt-0.5 hidden text-2xs text-muted sm:block">News-driven pilot · paper</span>
            </span>
          </Link>

          <nav aria-label="Main" className="ml-2 hidden items-center gap-0.5 md:flex">
            {NAV.slice(0, 3).map((r) => (
              <NavLink key={r.to} to={r.to} end title={r.hint}
                className={({ isActive }) => cn(
                  "inline-flex h-9 items-center rounded-ctl px-3 text-sm font-medium transition-colors",
                  isActive ? "bg-accent/15 text-ink ring-1 ring-accent/40 shadow-[0_0_20px_-6px_rgb(var(--accent)/0.6)]" : "text-muted hover:bg-sunken hover:text-ink",
                )}>
                {r.label}
              </NavLink>
            ))}
          </nav>

          <div className="ml-auto flex items-center gap-1.5 sm:gap-2">
            <MarketPill className="hidden lg:inline-flex" />
            <Segmented label="Time zone" value={tz} onChange={setTz}
              options={[{ value: "IST", label: "IST", title: "India Standard Time" }, { value: "ET", label: "ET", title: "US Eastern Time" }]} />
            <ThemeButton />
            <NavLink to="/settings" aria-label="Settings" title="Settings"
              className={({ isActive }) => cn("hidden h-9 w-9 place-items-center rounded-ctl transition-colors md:grid", isActive ? "bg-surface text-ink shadow-card ring-1 ring-line" : "text-muted hover:bg-sunken hover:text-ink")}>
              <Settings className="h-[18px] w-[18px]" aria-hidden />
            </NavLink>
          </div>
        </div>
      </header>

      {/* Phone: bottom tab bar, thumb-reachable */}
      <nav aria-label="Main" className="no-print fixed inset-x-0 bottom-0 z-30 border-t border-line bg-page/50 pb-safe backdrop-blur-2xl backdrop-saturate-150 md:hidden">
        <ul className="mx-auto grid max-w-md grid-cols-4">
          {NAV.map(({ to, label, Icon }) => (
            <li key={to}>
              <NavLink to={to} end
                className={({ isActive }) => cn("flex h-14 flex-col items-center justify-center gap-1 text-2xs font-medium transition-colors", isActive ? "text-ink" : "text-muted hover:text-ink")}>
                {({ isActive }) => (<>
                  <Icon className={cn("h-5 w-5", isActive && "text-accent")} strokeWidth={isActive ? 2.2 : 1.8} aria-hidden />
                  {label}
                </>)}
              </NavLink>
            </li>
          ))}
        </ul>
      </nav>
    </>
  );
}
