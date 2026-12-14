import { useMutation, useQuery, useQueryClient, keepPreviousData } from "@tanstack/react-query";
import type { Dashboard, DayExplain, Family, FamilyInput, FamilyView, MailUpdate, SettingsResponse, Summary, TradingUpdate } from "../types";

/** Error carrying the HTTP status and the API's `{detail}` message, when there is one. */
export class ApiError extends Error {
  constructor(public status: number, message: string, public detail?: string) { super(message); this.name = "ApiError"; }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  let res: Response;
  try {
    res = await fetch(path, { ...init, headers: { Accept: "application/json", ...(init.body ? { "Content-Type": "application/json" } : {}), ...init.headers } });
  } catch {
    throw new ApiError(0, "Can't reach the server");
  }
  const type = res.headers.get("content-type") ?? "";
  const body = type.includes("json") ? await res.json().catch(() => null) : null;
  if (!res.ok) {
    const detail = body && typeof body.detail === "string" ? body.detail : undefined;
    throw new ApiError(res.status, detail ?? `HTTP ${res.status}`, detail);
  }
  // The SPA fallback answers unknown routes with HTML: treat that as "not available".
  if (body == null) throw new ApiError(404, "HTTP 404");
  return body as T;
}
export const fetchJson = <T,>(path: string) => request<T>(path);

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
export const useFamily = (id: string) => useApi<FamilyView>(`/api/family/${encodeURIComponent(id)}`);
export const useFamilies = () => useApi<{ families: Pick<Family, "id" | "name" | "share_pct">[] }>("/api/families");
export const useSummary = () => useApi<Summary>("/api/summary");
export const useExplain = (date: string | null) => useApi<DayExplain>(`/api/explain/${date}`, !!date);

/* ---------------- Settings ---------------- */

export const SETTINGS_KEY = ["/api/settings"] as const;

export function useSettings() {
  return useQuery({
    queryKey: SETTINGS_KEY,
    queryFn: () => request<SettingsResponse>("/api/settings"),
    retry: (n, e) => !(e instanceof ApiError && [401, 404, 405].includes(e.status)) && n < 1,
    staleTime: 10_000,
  });
}

export function useUpdateMail() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (patch: MailUpdate) =>
      request<SettingsResponse>("/api/settings/mail", { method: "PUT", body: JSON.stringify(patch) }),
    onSuccess: (data) => qc.setQueryData(SETTINGS_KEY, data),
  });
}

export function useUpdateTrading() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (patch: TradingUpdate) =>
      request<SettingsResponse>("/api/settings/trading", { method: "PUT", body: JSON.stringify(patch) }),
    onSuccess: (data) => qc.setQueryData(SETTINGS_KEY, data),
  });
}

export function useUpdateFamilies() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (families: FamilyInput[]) =>
      request<{ families: Family[] }>("/api/settings/families", { method: "PUT", body: JSON.stringify({ families }) }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: SETTINGS_KEY }); qc.invalidateQueries({ queryKey: ["/api/families"] }); },
  });
}
