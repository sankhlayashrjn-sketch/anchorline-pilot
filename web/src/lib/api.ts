import { useMutation, useQuery, useQueryClient, keepPreviousData } from "@tanstack/react-query";
import type { Dashboard, DayExplain, FamilyView, MailUpdate, SettingsResponse, Summary, TradingUpdate } from "../types";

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
export const useFamily = () => useApi<FamilyView>("/api/family/demo");
export const useSummary = () => useApi<Summary>("/api/summary");
export const useExplain = (date: string | null) => useApi<DayExplain>(`/api/explain/${date}`, !!date);

/* ---------------- Settings ---------------- */

/** The admin key lives in sessionStorage only (cleared when the tab closes). */
const KEY_STORE = "al-admin-key";
export const adminKey = {
  get: (): string | null => { try { return sessionStorage.getItem(KEY_STORE); } catch { return null; } },
  set: (k: string) => { try { sessionStorage.setItem(KEY_STORE, k); } catch { /* ignore */ } },
  clear: () => { try { sessionStorage.removeItem(KEY_STORE); } catch { /* ignore */ } },
};
const keyHeader = (key: string | null): Record<string, string> => (key ? { "X-Admin-Key": key } : {});

export const SETTINGS_KEY = ["/api/settings"] as const;

export function useSettings(key: string | null) {
  return useQuery({
    queryKey: [...SETTINGS_KEY, key ? "unlocked" : "locked"],
    queryFn: () => request<SettingsResponse>("/api/settings", { headers: keyHeader(key) }),
    retry: (n, e) => !(e instanceof ApiError && [401, 404, 405].includes(e.status)) && n < 1,
    staleTime: 10_000,
  });
}

export function useUnlock() {
  return useMutation({
    mutationFn: (key: string) => request<{ ok: true }>("/api/settings/unlock", { method: "POST", body: JSON.stringify({ key }) }),
  });
}

export function useUpdateMail(key: string | null) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (patch: MailUpdate) =>
      request<SettingsResponse>("/api/settings/mail", { method: "PUT", headers: keyHeader(key), body: JSON.stringify(patch) }),
    onSuccess: (data) => qc.setQueryData([...SETTINGS_KEY, "unlocked"], data),
  });
}

export function useUpdateTrading(key: string | null) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (patch: TradingUpdate) =>
      request<SettingsResponse>("/api/settings/trading", { method: "PUT", headers: keyHeader(key), body: JSON.stringify(patch) }),
    onSuccess: (data) => qc.setQueryData([...SETTINGS_KEY, "unlocked"], data),
  });
}
