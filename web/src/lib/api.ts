import { useQuery, keepPreviousData } from "@tanstack/react-query";
import type { Dashboard, DayExplain, FamilyView, Summary } from "../types";
import { usePrefs } from "./prefs";

export type Source = "api" | "mock";
export interface Loaded<T> { data: T; source: Source }

/** `?mock=1` forces the bundled fixture; remembered for the browser session. */
export function isMockForced(): boolean {
  try {
    const q = new URLSearchParams(location.search).get("mock");
    if (q === "1") sessionStorage.setItem("al-mock", "1");
    if (q === "0") sessionStorage.removeItem("al-mock");
    return sessionStorage.getItem("al-mock") === "1";
  } catch { return false; }
}

async function loadMock<T>(path: string): Promise<T> {
  const m = await import("../mock");
  await new Promise((r) => setTimeout(r, 250)); // realistic, lets skeletons show
  if (path.startsWith("/api/dashboard")) return m.mockDashboard() as T;
  if (path.startsWith("/api/family")) return m.mockFamily() as T;
  if (path.startsWith("/api/summary")) return m.mockSummary() as T;
  const ex = path.match(/\/api\/explain\/(\d{4}-\d{2}-\d{2})/);
  if (ex) return m.mockExplain(ex[1]) as T;
  throw new Error(`No mock for ${path}`);
}

export async function fetchJson<T>(path: string, demo: boolean): Promise<Loaded<T>> {
  if (isMockForced()) return { data: await loadMock<T>(path), source: "mock" };
  const url = demo ? `${path}${path.includes("?") ? "&" : "?"}demo=1` : path;
  try {
    const res = await fetch(url, { headers: { Accept: "application/json" } });
    const type = res.headers.get("content-type") ?? "";
    if (!res.ok || !type.includes("json")) throw new Error(`HTTP ${res.status}`);
    return { data: (await res.json()) as T, source: "api" };
  } catch (err) {
    // Dev only: no backend → bundled fixture. In production an error is shown, never silent sample data.
    if (import.meta.env.DEV && (err instanceof TypeError || (err instanceof Error && /HTTP (404|5\d\d)|HTTP 200/.test(err.message)))) {
      return { data: await loadMock<T>(path), source: "mock" };
    }
    throw err;
  }
}

const REFRESH = 30_000;
function useApi<T>(path: string, enabled = true) {
  const { demo } = usePrefs();
  return useQuery({
    queryKey: [path, demo],
    queryFn: () => fetchJson<T>(path, demo),
    refetchInterval: REFRESH,
    placeholderData: keepPreviousData,
    enabled,
  });
}
export const useDashboard = () => useApi<Dashboard>("/api/dashboard");
export const useFamily = () => useApi<FamilyView>("/api/family/demo");
export const useSummary = () => useApi<Summary>("/api/summary");
export const useExplain = (date: string | null) => useApi<DayExplain>(`/api/explain/${date}`, !!date);
