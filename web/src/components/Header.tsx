import { NavLink, Link } from "react-router-dom";
import { Anchor, Command, Monitor, Moon, Sun } from "lucide-react";
import { useEffect, useState } from "react";
import { usePrefs } from "../lib/prefs";
import { useDashboard } from "../lib/api";
import { duration, fmtDateTime } from "../lib/format";
import { cn } from "../lib/utils";
import { Segmented } from "./ui";

const ROLES = [
  { to: "/", label: "Karthik", hint: "Full picture" },
  { to: "/family/demo", label: "Family", hint: "Client view" },
  { to: "/summary", label: "Mr Anand", hint: "One-page summary" },
];

function useNow(ms = 1000) {
  const [now, setNow] = useState(Date.now());
  useEffect(() => { const t = setInterval(() => setNow(Date.now()), ms); return () => clearInterval(t); }, [ms]);
  return now;
}

export function MarketPill() {
  const { data } = useDashboard();
  const { tz } = usePrefs();
  const now = useNow(15_000);
  const m = data?.data.market;
  if (!m) return <span className="inline-block h-7 w-40" aria-hidden />;
  const target = m.is_open ? m.next_close : m.next_open;
  const left = target ? duration(new Date(target).getTime() - now) : null;
  return (
    <span
      className="inline-flex h-7 items-center gap-2 whitespace-nowrap rounded-full border border-line bg-surface px-2.5 text-xs font-medium tnum"
      title={target ? `${m.is_open ? "Closes" : "Opens"} ${fmtDateTime(target, tz)}` : undefined}
      aria-live="off"
    >
      <span className={cn("h-2 w-2 rounded-full", m.is_open ? "bg-pos" : "bg-subtle")} aria-hidden />
      <span>US market {m.is_open ? "open" : "closed"}</span>
      {left && <span className="text-muted">· {m.is_open ? "closes" : "opens"} in {left}</span>}
    </span>
  );
}

export function Header({ onOpenPalette }: { onOpenPalette: () => void }) {
  const { theme, setTheme, tz, setTz, demo, setDemo } = usePrefs();
  const nextTheme = theme === "light" ? "dark" : theme === "dark" ? "system" : "light";
  const ThemeIcon = theme === "light" ? Sun : theme === "dark" ? Moon : Monitor;
  const isMac = typeof navigator !== "undefined" && /Mac/i.test(navigator.platform);

  return (
    <header className="no-print z-30 border-b md:sticky md:top-0 border-line bg-page/85 backdrop-blur supports-[backdrop-filter]:bg-page/75">
      <div className="mx-auto flex max-w-[1320px] flex-wrap items-center gap-x-4 gap-y-2 px-4 py-2.5 sm:px-6">
        <Link to="/" className="mr-2 flex items-center gap-2 rounded-ctl" aria-label="Anchorline Capital — home">
          <span className="grid h-8 w-8 place-items-center rounded-ctl bg-accent text-accent-fg"><Anchor className="h-4 w-4" aria-hidden /></span>
          <span className="leading-tight">
            <span className="block text-sm font-semibold">Anchorline Capital</span>
            <span className="block text-2xs text-muted">News-Driven Pilot · paper</span>
          </span>
        </Link>

        <nav aria-label="View" className="order-3 -mx-1 flex w-full gap-1 overflow-x-auto px-1 md:order-none md:w-auto">
          {ROLES.map((r) => (
            <NavLink
              key={r.to}
              to={r.to}
              end
              title={r.hint}
              className={({ isActive }) =>
                cn(
                  "inline-flex h-9 shrink-0 items-center rounded-ctl px-3 text-sm font-medium transition-colors",
                  isActive ? "bg-surface text-ink shadow-card ring-1 ring-line" : "text-muted hover:bg-sunken hover:text-ink",
                )
              }
            >
              {r.label}
            </NavLink>
          ))}
        </nav>

        <div className="ml-auto flex items-center gap-2">
          <div className="hidden lg:block"><MarketPill /></div>
          <button
            onClick={onOpenPalette}
            className="inline-flex h-9 items-center gap-2 rounded-ctl border border-line bg-surface px-2.5 text-sm text-muted hover:text-ink"
            aria-label="Open command palette"
          >
            <Command className="h-4 w-4" aria-hidden />
            <span className="hidden sm:inline">Jump to…</span>
            <kbd className="hidden rounded border border-line bg-sunken px-1.5 text-2xs font-medium sm:inline">{isMac ? "⌘" : "Ctrl"} K</kbd>
          </button>
          <button
            onClick={() => setTheme(nextTheme)}
            className="grid h-9 w-9 place-items-center rounded-ctl border border-line bg-surface text-muted hover:text-ink"
            aria-label={`Theme: ${theme}. Switch to ${nextTheme}`}
            title={`Theme: ${theme}`}
          >
            <ThemeIcon className="h-4 w-4" aria-hidden />
          </button>
        </div>

        <div className="order-4 flex w-full flex-wrap items-center gap-2 md:order-none md:ml-0 md:w-auto">
          <Segmented label="Time zone" value={tz} onChange={setTz} options={[{ value: "IST", label: "IST", title: "India Standard Time" }, { value: "ET", label: "US Eastern", title: "US Eastern Time" }]} />
          <label className="inline-flex h-8 cursor-pointer items-center gap-2 rounded-ctl px-1 text-xs font-medium text-muted">
            <span className="relative inline-flex">
              <input type="checkbox" role="switch" className="peer sr-only" checked={demo} onChange={(e) => setDemo(e.target.checked)} aria-label="Show demo data" />
              <span className="h-5 w-9 rounded-full bg-line transition-colors peer-checked:bg-accent peer-focus-visible:outline peer-focus-visible:outline-2 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-[rgb(var(--accent))]" />
              <span className="absolute left-0.5 top-0.5 h-4 w-4 rounded-full bg-surface shadow transition-transform peer-checked:translate-x-4" />
            </span>
            Demo data
          </label>
          <div className="lg:hidden"><MarketPill /></div>
        </div>
      </div>
    </header>
  );
}
