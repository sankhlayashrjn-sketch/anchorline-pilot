// Neon scheduled timer: wakes the Anchorline pilot by calling its /api/tick endpoint.
// The key is read from the pilot's own database (kv "timer_token") over Neon's SQL-over-HTTP endpoint;
// it is never stored in this file. Only answers Neon trigger calls (Neon strips client-set X-Neon-* headers).
const APP_URL = process.env.APP_URL || "https://anchorline-pilot-kappa.vercel.app";

async function timerKey() {
  const dbUrl = process.env.DATABASE_URL;
  const host = new URL(dbUrl).hostname;
  for (const h of [host.replace(/^[^.]+\./, "api."), host]) {
    try {
      const r = await fetch(`https://${h}/sql`, {
        method: "POST",
        headers: { "Neon-Connection-String": dbUrl, "Content-Type": "application/json" },
        body: JSON.stringify({ query: "select value->>'token' as t from kv where key = 'timer_token'", params: [] }),
        signal: AbortSignal.timeout(15_000),
      });
      if (r.ok) return (await r.json()).rows?.[0]?.t ?? null;
    } catch {}
  }
  return null;
}

export default {
  async fetch(req) {
    if (req.method !== "POST" || !req.headers.get("x-neon-trigger-invocation-id")) {
      return Response.json({ error: "not a trigger call" }, { status: 401 });
    }
    const started = Date.now();
    try {
      const key = await timerKey();
      if (!key) {
        console.log("no timer key in database");
        return Response.json({ ok: false, error: "no timer key" }, { status: 500 });
      }
      const res = await fetch(`${APP_URL}/api/tick`, {
        headers: { "X-Tick-Token": key }, signal: AbortSignal.timeout(295_000),
      });
      const body = (await res.text()).slice(0, 300);
      console.log(`tick ${res.status} in ${Date.now() - started}ms: ${body}`);
      return Response.json({ ok: res.ok, status: res.status });
    } catch (e) {
      console.log(`tick failed after ${Date.now() - started}ms: ${e}`);
      return Response.json({ ok: false, error: String(e) }, { status: 502 });
    }
  },
};
