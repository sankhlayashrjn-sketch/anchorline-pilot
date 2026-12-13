import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import type { TZ } from "./format";

type Theme = "light" | "dark" | "system";
interface Prefs {
  theme: Theme; resolved: "light" | "dark"; setTheme: (t: Theme) => void;
  tz: TZ; setTz: (t: TZ) => void;
  demo: boolean; setDemo: (d: boolean) => void;
}
const Ctx = createContext<Prefs | null>(null);
const read = <T extends string>(k: string, d: T): T => { try { return (localStorage.getItem(k) as T) || d; } catch { return d; } };
const write = (k: string, v: string) => { try { localStorage.setItem(k, v); } catch { /* ignore */ } };

export function PrefsProvider({ children }: { children: ReactNode }) {
  const [theme, setThemeS] = useState<Theme>(() => read<Theme>("al-theme", "system"));
  const [sysDark, setSysDark] = useState(() => typeof matchMedia !== "undefined" && matchMedia("(prefers-color-scheme: dark)").matches);
  const [tz, setTzS] = useState<TZ>(() => read<TZ>("al-tz", "IST"));
  const [demo, setDemoS] = useState<boolean>(() => {
    const q = new URLSearchParams(location.search).get("demo");
    if (q !== null) return q === "1";
    return read<string>("al-demo", "0") === "1";
  });

  useEffect(() => {
    const mq = matchMedia("(prefers-color-scheme: dark)");
    const h = (e: MediaQueryListEvent) => setSysDark(e.matches);
    mq.addEventListener("change", h);
    return () => mq.removeEventListener("change", h);
  }, []);
  const resolved = theme === "system" ? (sysDark ? "dark" : "light") : theme;
  useEffect(() => { document.documentElement.classList.toggle("dark", resolved === "dark"); }, [resolved]);

  const setTheme = useCallback((t: Theme) => { setThemeS(t); write("al-theme", t); }, []);
  const setTz = useCallback((t: TZ) => { setTzS(t); write("al-tz", t); }, []);
  const setDemo = useCallback((d: boolean) => { setDemoS(d); write("al-demo", d ? "1" : "0"); }, []);
  const v = useMemo(() => ({ theme, resolved, setTheme, tz, setTz, demo, setDemo }), [theme, resolved, setTheme, tz, setTz, demo, setDemo]) as Prefs;
  return <Ctx.Provider value={v}>{children}</Ctx.Provider>;
}
export function usePrefs() {
  const c = useContext(Ctx);
  if (!c) throw new Error("usePrefs outside provider");
  return c;
}
