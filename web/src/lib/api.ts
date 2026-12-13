import { useQuery, keepPreviousData } from "@tanstack/react-query";
import type { Dashboard, DayExplain, FamilyView, Summary } from "../types";

export async function fetchJson<T>(path: string): Promise<T> {
  const res = await fetch(path, { headers: { Accept: "application/json" } });
  const type = res.headers.get("content-type") ?? "";
  if (!res.ok || !type.includes("json")) throw new Error(`HTTP ${res.status}`);
  return (await res.json()) as T;
}

const REFRESH = 30_000;
function useApi<T>(path: string, enabled = true) {
  return useQuery({
    queryKey: [path],
    queryFn: () => fetchJson<T>(path),
    refetchInterval: REFRESH,
    placeholderData: keepPreviousData,
    enabled,
  });
}
export const useDashboard = () => useApi<Dashboard>("/api/dashboard");
export const useFamily = () => useApi<FamilyView>("/api/family/demo");
export const useSummary = () => useApi<Summary>("/api/summary");
export const useExplain = (date: string | null) => useApi<DayExplain>(`/api/explain/${date}`, !!date);
