export type TZ = "IST" | "ET";
export const TZ_ID: Record<TZ, string> = { IST: "Asia/Kolkata", ET: "America/New_York" };

const usd = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", minimumFractionDigits: 2, maximumFractionDigits: 2 });
const usd0 = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 0 });

/** $12,345.67 */
export const money = (n: number | null | undefined) => (n == null ? "—" : usd.format(n));
export const money0 = (n: number) => usd0.format(n);
/** Signed money: +$12.34 / −$12.34 (true minus sign) */
export const sMoney = (n: number | null | undefined) =>
  n == null ? "—" : `${n > 0 ? "+" : n < 0 ? "−" : ""}${usd.format(Math.abs(n))}`;
/** Signed percent: +1.23% / −0.40% */
export const sPct = (n: number | null | undefined, dp = 2) =>
  n == null ? "—" : `${n > 0 ? "+" : n < 0 ? "−" : ""}${Math.abs(n).toFixed(dp)}%`;
export const pct = (n: number | null | undefined, dp = 1) => (n == null ? "—" : `${n.toFixed(dp)}%`);
export const price = (n: number | null | undefined) => (n == null ? "—" : n.toFixed(2));
export const num = (n: number) => new Intl.NumberFormat("en-US").format(n);
export const conf = (n: number) => n.toFixed(2);
export const compactUsd = (n: number) => {
  const a = Math.abs(n);
  if (a >= 1000) return `$${(n / 1000).toFixed(a >= 10000 ? 1 : 2)}K`;
  return `$${n.toFixed(0)}`;
};

export function fmtTime(iso: string | null | undefined, tz: TZ, opts: Intl.DateTimeFormatOptions = {}) {
  if (!iso) return "—";
  return new Intl.DateTimeFormat("en-GB", { timeZone: TZ_ID[tz], hour: "2-digit", minute: "2-digit", hour12: false, ...opts }).format(new Date(iso));
}
export function fmtDateTime(iso: string | null | undefined, tz: TZ) {
  if (!iso) return "—";
  const d = new Date(iso);
  const date = new Intl.DateTimeFormat("en-GB", { timeZone: TZ_ID[tz], weekday: "short", day: "numeric", month: "short" }).format(d);
  return `${date}, ${fmtTime(iso, tz)} ${tz}`;
}
export function fmtDay(iso: string, tz: TZ) {
  return new Intl.DateTimeFormat("en-GB", { timeZone: TZ_ID[tz], weekday: "short", day: "numeric", month: "short" }).format(new Date(iso));
}
/** YYYY-MM-DD (a plain date) → "Thu 17 Dec" */
export function fmtPlainDate(d: string | null | undefined) {
  if (!d) return "—";
  return new Intl.DateTimeFormat("en-GB", { timeZone: "UTC", weekday: "short", day: "numeric", month: "short" }).format(new Date(`${d}T12:00:00Z`));
}
/** Calendar date of an instant in a zone, YYYY-MM-DD */
export function isoDateIn(iso: string, tzId: string) {
  return new Intl.DateTimeFormat("en-CA", { timeZone: tzId }).format(new Date(iso));
}
export function relTime(ms: number, now = Date.now()) {
  const s = Math.max(0, Math.round((now - ms) / 1000));
  if (s < 10) return "just now";
  if (s < 60) return `${s}s ago`;
  const m = Math.round(s / 60);
  if (m < 60) return `${m} min ago`;
  const h = Math.round(m / 60);
  return `${h} h ago`;
}
export function duration(ms: number) {
  const m = Math.max(0, Math.round(ms / 60000));
  const d = Math.floor(m / 1440), h = Math.floor((m % 1440) / 60), mm = m % 60;
  if (d) return `${d}d ${h}h`;
  if (h) return `${h}h ${mm}m`;
  return `${mm}m`;
}
export const label = (s: string) => s.replace(/_/g, " ").replace(/^\w/, (c) => c.toUpperCase());
export const EVENT_LABEL: Record<string, string> = {
  earnings: "Earnings", guidance: "Guidance", filing_8k: "8-K filing", deal: "Deal", regulatory: "Regulatory",
  contract: "Contract", management: "Management", other: "Other",
};
export const eventLabel = (e: string) => EVENT_LABEL[e] ?? label(e);

/** Where the pilot is relative to its dates (compared on the US Eastern calendar). */
export function pilotPhase(meta: { as_of: string; pilot: { start: string; end: string } }): "before" | "live" | "after" {
  const today = isoDateIn(meta.as_of, TZ_ID.ET);
  if (today < meta.pilot.start) return "before";
  if (today > meta.pilot.end) return "after";
  return "live";
}
/** Whole calendar days from the as-of date until a plain date. */
export function daysUntil(asOf: string, plain: string) {
  const a = new Date(`${isoDateIn(asOf, TZ_ID.ET)}T00:00:00Z`).getTime();
  const b = new Date(`${plain}T00:00:00Z`).getTime();
  return Math.round((b - a) / 86_400_000);
}
