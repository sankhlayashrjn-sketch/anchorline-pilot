import { useEffect, useId, useState, type FormEvent, type ReactNode } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, CircleSlash, KeyRound, Lock, LockOpen, Mail, Mailbox, Pause, Play, Plus, Send, ShieldCheck, Wallet, X } from "lucide-react";
import { adminKey, ApiError, SETTINGS_KEY, useSettings, useUnlock, useUpdateMail, useUpdateTrading } from "../lib/api";
import { fmtDateTime, fmtPlainDate, money } from "../lib/format";
import { usePrefs } from "../lib/prefs";
import { cn } from "../lib/utils";
import type { MailUpdate, SettingsResponse, TradingSettings, TradingUpdate } from "../types";
import { PageHeader } from "../components/PageHeader";
import { useToast } from "../components/Toast";
import { Badge, Button, Card, EmptyState, ErrorState, errorText, IconButton, Modal, Segmented, Skeleton, StatusDot, Switch } from "../components/ui";

const EMAIL = /^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$/;
const MAX_RECIPIENTS = 10;

type Confirm = { kind: "enable" } | { kind: "add"; address: string };

/* ---------- small building blocks ---------- */

function Section({ icon: Icon, title, desc, right, children, id }: { icon: typeof Mail; title: ReactNode; desc?: ReactNode; right?: ReactNode; children?: ReactNode; id: string }) {
  return (
    <Card aria-labelledby={id}>
      <div className="flex items-start gap-4 px-4 py-5 sm:px-6">
        <span className="grid h-10 w-10 shrink-0 place-items-center rounded-ctl bg-sunken text-muted ring-1 ring-inset ring-line"><Icon className="h-5 w-5" aria-hidden /></span>
        <div className="min-w-0 flex-1">
          <h2 id={id} className="text-md font-semibold tracking-tight">{title}</h2>
          {desc && <div className="mt-0.5 text-sm text-muted">{desc}</div>}
        </div>
        {right && <div className="shrink-0 pt-0.5">{right}</div>}
      </div>
      {children}
    </Card>
  );
}

function AddressList({ addresses, highlight }: { addresses: string[]; highlight?: string }) {
  return (
    <ul className="mt-3 divide-y divide-line rounded-ctl border border-line">
      {addresses.map((a) => (
        <li key={a} className="flex items-center gap-2.5 px-3 py-2.5 text-sm">
          <Mail className="h-4 w-4 shrink-0 text-subtle" aria-hidden />
          <span className="min-w-0 flex-1 break-all font-medium">{a}</span>
          {a === highlight && <Badge tone="accent">New</Badge>}
        </li>
      ))}
    </ul>
  );
}

const MailboxStatus = ({ connected }: { connected: boolean }) => connected
  ? <Badge tone="pos"><StatusDot tone="pos">Connected</StatusDot></Badge>
  : <Badge tone="neg"><StatusDot tone="neg">Not connected</StatusDot></Badge>;

/* ---------- unlock dialog ---------- */

function UnlockDialog({ open, onOpenChange, onUnlocked }: { open: boolean; onOpenChange: (o: boolean) => void; onUnlocked: (key: string) => void }) {
  const unlock = useUnlock();
  const [value, setValue] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const id = useId();
  useEffect(() => { if (!open) { setValue(""); setErr(null); unlock.reset(); } }, [open]); // eslint-disable-line react-hooks/exhaustive-deps

  const submit = (e: FormEvent) => {
    e.preventDefault();
    const k = value.trim();
    if (!k) { setErr("Enter the admin key."); return; }
    setErr(null);
    unlock.mutate(k, {
      onSuccess: () => onUnlocked(k),
      onError: (e) => setErr(e instanceof ApiError && (e.status === 401 || e.status === 403)
        ? "That key wasn't accepted. Check it and try again."
        : errorText(e)),
    });
  };

  return (
    <Modal open={open} onOpenChange={onOpenChange} className="max-w-md" title="Unlock to edit"
      desc="Enter the admin key to change settings. It's kept only in this browser tab and forgotten when you close it."
      footer={<>
        <Button type="button" onClick={() => onOpenChange(false)}>Cancel</Button>
        <Button type="submit" form={`${id}-form`} variant="primary" loading={unlock.isPending}><LockOpen className="h-4 w-4" aria-hidden />Unlock</Button>
      </>}>
      <form id={`${id}-form`} onSubmit={submit} noValidate>
        <label htmlFor={`${id}-key`} className="text-sm font-medium">Admin key</label>
        <input
          id={`${id}-key`} type="password" autoComplete="off" autoFocus spellCheck={false}
          value={value} onChange={(e) => { setValue(e.target.value); if (err) setErr(null); }}
          aria-invalid={!!err} aria-describedby={err ? `${id}-err` : undefined}
          className={cn("field mt-1.5", err && "border-neg focus-visible:border-neg")}
        />
        <p id={`${id}-err`} role={err ? "alert" : undefined} className={cn("mt-1.5 min-h-[20px] text-sm", err ? "text-neg" : "text-transparent")}>{err ?? " "}</p>
      </form>
    </Modal>
  );
}

/* ---------- confirm dialog ---------- */

function ConfirmDialog({ confirm, data, saving, onCancel, onConfirm }: { confirm: Confirm | null; data: SettingsResponse; saving: boolean; onCancel: () => void; onConfirm: () => void }) {
  const m = data.mail;
  const isAdd = confirm?.kind === "add";
  const list = isAdd ? [...m.recipients, confirm.address] : m.recipients;
  const n = list.length;
  return (
    <Modal open={!!confirm} onOpenChange={(o) => !o && !saving && onCancel()} className="max-w-lg"
      title={isAdd ? "Add this recipient?" : "Turn on email sending?"}
      desc={isAdd
        ? (m.sending_enabled
          ? `Reports and alerts will be emailed to exactly these ${n} address${n === 1 ? "" : "es"}:`
          : `Sending is off, so nothing is emailed right now. When it's turned on, reports and alerts will go to exactly these ${n} address${n === 1 ? "" : "es"}:`)
        : `Daily reports and alerts will start being emailed to exactly these ${n} address${n === 1 ? "" : "es"}:`}
      footer={<>
        <Button onClick={onCancel} disabled={saving}>Cancel</Button>
        <Button variant="primary" onClick={onConfirm} loading={saving}>
          {isAdd ? <><Plus className="h-4 w-4" aria-hidden />Add recipient</> : <><Send className="h-4 w-4" aria-hidden />Turn on sending</>}
        </Button>
      </>}
    >
      <AddressList addresses={list} highlight={isAdd ? confirm.address : undefined} />
      <p className="mt-3 text-sm text-muted">Nobody else will receive email. You can {isAdd ? "remove an address" : "turn sending off"} at any time.</p>
    </Modal>
  );
}


/* ---------- trading budget ---------- */

function BudgetSection({ t, unlocked, onSave, saving }: { t: TradingSettings; unlocked: boolean; saving: boolean; onSave: (u: TradingUpdate, ok: string) => void }) {
  const cap = t.order_cap;
  const [amount, setAmount] = useState(cap.usd ? String(cap.usd) : "100");
  const [scope, setScope] = useState<"today" | "always">(cap.date_et === null && cap.usd ? "always" : "today");
  const [confirmRemove, setConfirmRemove] = useState(false);
  const id = useId();
  const n = Number(amount);
  const err = !amount.trim() ? "Enter an amount." : !Number.isFinite(n) ? "Enter a number." : n < 10 || n > 100000 ? "Between $10 and $100,000." : null;
  const expiredForToday = !!cap.usd && !cap.active_today;
  const status = !cap.usd || expiredForToday
    ? { tone: "neutral" as const, text: "No budget", body: "Trades are sized by the normal rules (about 3–8% of the portfolio each, at most 10% per stock)." }
    : { tone: "accent" as const, text: `${money(cap.usd)} max invested`,
        body: cap.date_et
          ? <>At most <b className="text-ink">{money(cap.usd)}</b> of the whole portfolio can be in trades at once, <b className="text-ink">today only</b> ({fmtPlainDate(cap.date_et)}, US date). It switches off by itself after that.</>
          : <>At most <b className="text-ink">{money(cap.usd)}</b> of the whole portfolio can be in trades at once, <b className="text-ink">every day</b> until you remove it.</> };

  return (
    <Section id="bud-title" icon={Wallet} title="Trading budget"
      desc="The most money the agent may have invested at one time. Everything else stays in cash."
      right={<Badge tone={status.tone}>{status.text}</Badge>}>
      <div className={cn("border-t px-4 py-4 text-sm sm:px-6", cap.usd && !expiredForToday ? "border-accent/20 bg-accent-soft/40" : "border-line bg-sunken/40")} aria-live="polite">
        <p className="text-muted">{status.body}</p>
        <p className="mt-1 text-xs text-subtle">A stock whose single share costs more than what's left can't be bought. All other guardrails still apply.</p>
      </div>
      {unlocked && (
        <form noValidate className="border-t border-line px-4 py-4 sm:px-6"
          onSubmit={(e) => { e.preventDefault(); if (!err) onSave({ order_cap_usd: n, scope }, `Budget set: ${money(n)} ${scope === "today" ? "for today" : "every day"}`); }}>
          <div className="flex flex-wrap items-end gap-3">
            <div className="min-w-[140px] flex-1">
              <label htmlFor={`${id}-amt`} className="text-sm font-medium">Maximum invested</label>
              <div className="relative mt-1.5">
                <span className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-sm text-muted">$</span>
                <input id={`${id}-amt`} inputMode="decimal" value={amount} onChange={(e) => setAmount(e.target.value.replace(/[^0-9.]/g, ""))}
                  aria-invalid={!!err} className={cn("field pl-7 tnum", err && "border-neg focus-visible:border-neg")} disabled={saving} />
              </div>
            </div>
            <Segmented label="How long" size="md" value={scope} onChange={setScope}
              options={[{ value: "today", label: "Today only" }, { value: "always", label: "Every day" }]} />
            <Button type="submit" variant="primary" className="h-10" disabled={!!err || saving} loading={saving}>Save budget</Button>
          </div>
          <div className="mt-1.5 flex items-center justify-between gap-3">
            <p className={cn("text-xs", err ? "text-neg" : "text-muted")}>{err ?? "Takes effect on the next order."}</p>
            {cap.usd && !expiredForToday && <button type="button" onClick={() => setConfirmRemove(true)} className="text-xs font-medium text-neg hover:underline" disabled={saving}>Remove budget</button>}
          </div>
        </form>
      )}
      <Modal open={confirmRemove} onOpenChange={setConfirmRemove} className="max-w-md" title="Remove the trading budget?"
        desc="Trades will go back to normal sizing: about 3–8% of the portfolio each, at most 10% per stock and 80% in total."
        footer={<>
          <Button onClick={() => setConfirmRemove(false)}>Keep budget</Button>
          <Button variant="primary" onClick={() => { onSave({ order_cap_usd: null, scope: "today" }, "Budget removed"); setConfirmRemove(false); }}>Remove budget</Button>
        </>}>
        <p className="text-sm text-muted">Every other guardrail stays on.</p>
      </Modal>
    </Section>
  );
}


/* ---------- instruction senders ---------- */

const MAX_SENDERS = 5;

function SendersSection({ assessor, senders, unlocked, saving, onSave }: { assessor: string; senders: string[]; unlocked: boolean; saving: boolean; onSave: (list: string[], ok: { title: string; body?: string }, after?: () => void) => void }) {
  const [draft, setDraft] = useState("");
  const [touched, setTouched] = useState(false);
  const [pending, setPending] = useState<string | null>(null);
  const id = useId();
  const cand = draft.trim().toLowerCase();
  const err = !cand ? "Enter an email address."
    : !EMAIL.test(cand) ? "That doesn't look like a valid email address."
    : cand === assessor || senders.includes(cand) ? "That address can already send instructions."
    : senders.length >= MAX_SENDERS ? `You can add at most ${MAX_SENDERS} addresses.` : null;
  const showErr = touched && !!err;
  return (
    <Section id="ins-title" icon={ShieldCheck} title="Instruction senders"
      desc="Emails from these addresses may change the pilot's rules (for example position size or a pause). Mail from anyone else is ignored."
      right={<span className="text-xs tnum text-muted">{senders.length + 1} allowed</span>}>
      <ul className="divide-y divide-line border-t border-line" aria-label="Instruction senders">
        <li className="flex items-center gap-3 px-4 py-2.5 sm:px-6">
          <span className="grid h-8 w-8 shrink-0 place-items-center rounded-full bg-accent-soft text-xs font-semibold uppercase text-accent" aria-hidden>{assessor[0]}</span>
          <span className="min-w-0 flex-1 break-all text-sm font-medium">{assessor}</span>
          <Badge tone="accent">Assessor · always allowed</Badge>
        </li>
        {senders.map((a) => (
          <li key={a} className="flex items-center gap-3 px-4 py-2.5 sm:px-6">
            <span className="grid h-8 w-8 shrink-0 place-items-center rounded-full bg-sunken text-xs font-semibold uppercase text-muted" aria-hidden>{a[0]}</span>
            <span className="min-w-0 flex-1 break-all text-sm font-medium">{a}</span>
            {unlocked && <IconButton label={`Remove ${a}`} disabled={saving} className="hover:bg-neg-soft hover:text-neg"
              onClick={() => onSave(senders.filter((x) => x !== a), { title: "Sender removed", body: `${a} can no longer change the rules.` })}><X className="h-4 w-4" aria-hidden /></IconButton>}
          </li>
        ))}
      </ul>
      <p className="border-t border-line px-4 py-3 text-xs text-muted sm:px-6">
        Every instruction email must pass the sender checks (SPF/DKIM), and no email can ever turn on live trading, remove the stop-loss, go above the hard limits, or reveal keys.
      </p>
      {unlocked && (
        <form noValidate className="border-t border-line px-4 py-4 sm:px-6" onSubmit={(e) => { e.preventDefault(); setTouched(true); if (!err) setPending(cand); }}>
          <label htmlFor={id} className="text-sm font-medium">Add an instruction sender</label>
          <div className="mt-1.5 flex gap-2">
            <input id={id} type="email" inputMode="email" autoComplete="off" spellCheck={false} placeholder="name@example.com"
              value={draft} onChange={(e) => setDraft(e.target.value)} onBlur={() => draft && setTouched(true)} disabled={saving}
              aria-invalid={showErr} className={cn("field min-w-0 flex-1", showErr && "border-neg focus-visible:border-neg")} />
            <Button type="submit" disabled={saving || senders.length >= MAX_SENDERS} className="h-10"><Plus className="h-4 w-4" aria-hidden />Add</Button>
          </div>
          <p className={cn("mt-1.5 text-xs", showErr ? "text-neg" : "text-muted")} role={showErr ? "alert" : undefined}>
            {showErr ? err : "Only add addresses you trust: their emails can change how the agent trades."}
          </p>
        </form>
      )}
      <Modal open={!!pending} onOpenChange={(o) => !o && setPending(null)} className="max-w-lg" title="Allow this address to change the rules?"
        desc="Emails from these addresses will be able to change the pilot's conditions:"
        footer={<>
          <Button onClick={() => setPending(null)} disabled={saving}>Cancel</Button>
          <Button variant="primary" loading={saving} onClick={() => pending && onSave([...senders, pending], { title: "Sender added", body: pending }, () => { setPending(null); setDraft(""); setTouched(false); })}>
            <Plus className="h-4 w-4" aria-hidden />Allow sender
          </Button>
        </>}>
        <AddressList addresses={[assessor, ...senders, ...(pending ? [pending] : [])]} highlight={pending ?? undefined} />
        <p className="mt-3 text-sm text-muted">All safety limits still apply to every instruction.</p>
      </Modal>
    </Section>
  );
}

/* ---------- page ---------- */

export default function SettingsPage() {
  const toast = useToast();
  const qc = useQueryClient();
  const { tz } = usePrefs();
  const [key, setKey] = useState<string | null>(() => adminKey.get());
  const q = useSettings(key);
  const update = useUpdateMail(key);
  const updateTrading = useUpdateTrading(key);
  const [unlockOpen, setUnlockOpen] = useState(false);
  const [confirm, setConfirm] = useState<Confirm | null>(null);
  const [draft, setDraft] = useState("");
  const [touched, setTouched] = useState(false);
  const fieldId = useId();

  const d = q.data;
  const unlocked = !!key && !!d?.unlocked;
  const saving = update.isPending || updateTrading.isPending;

  const lock = (msg?: { title: string; body?: string; error?: boolean }) => {
    adminKey.clear();
    setKey(null);
    setConfirm(null);
    qc.removeQueries({ queryKey: [...SETTINGS_KEY, "unlocked"] });
    if (msg) toast(msg.error ? "error" : "success", msg.title, msg.body);
  };

  // A stored key the server no longer accepts: fall back to the locked view.
  useEffect(() => {
    if (!key) return;
    const rejected = (d && !d.unlocked) || (q.error instanceof ApiError && (q.error.status === 401 || q.error.status === 403));
    if (rejected) lock({ title: "Admin key not accepted", body: "Editing is locked again. Unlock to make changes.", error: true });
  }, [d, q.error, key]); // eslint-disable-line react-hooks/exhaustive-deps

  const save = (patch: MailUpdate, ok: { title: string; body?: string }, after?: () => void) => {
    update.mutate(patch, {
      onSuccess: () => { toast("success", ok.title, ok.body); after?.(); },
      onError: (e) => {
        if (e instanceof ApiError && (e.status === 401 || e.status === 403)) lock({ title: "Admin key not accepted", body: "Nothing was changed. Unlock again to edit.", error: true });
        else { toast("error", "Couldn't save", errorText(e)); setConfirm(null); }
      },
    });
  };

  // Add-recipient validation
  const candidate = draft.trim().toLowerCase();
  const recips = d?.mail.recipients ?? [];
  const draftError = !candidate ? "Enter an email address."
    : !EMAIL.test(candidate) ? "That doesn't look like a valid email address."
    : recips.includes(candidate) ? "That address is already on the list."
    : recips.length >= MAX_RECIPIENTS ? `You can have at most ${MAX_RECIPIENTS} recipients.`
    : null;
  const showDraftError = touched && !!draftError;

  const onAdd = (e: FormEvent) => {
    e.preventDefault();
    setTouched(true);
    if (draftError) return;
    setConfirm({ kind: "add", address: candidate });
  };
  const onConfirm = () => {
    if (!confirm || !d) return;
    if (confirm.kind === "enable") {
      save({ sending_enabled: true }, { title: "Email sending is on", body: `Reports and alerts go to ${recips.length} approved address${recips.length === 1 ? "" : "es"}.` }, () => setConfirm(null));
    } else {
      save({ recipients: [...recips, confirm.address] }, { title: "Recipient added", body: confirm.address }, () => { setConfirm(null); setDraft(""); setTouched(false); });
    }
  };
  const onToggle = (on: boolean) => {
    if (on) setConfirm({ kind: "enable" });
    else save({ sending_enabled: false }, { title: "Email sending is off", body: "Nothing will be emailed until it's turned back on." });
  };
  const onRemove = (addr: string) => save({ recipients: recips.filter((r) => r !== addr) }, { title: "Recipient removed", body: addr });
  const paused = d?.mail.paused ?? [];
  const active = recips.filter((r) => !paused.includes(r));
  const onPause = (addr: string, pause: boolean) => save(
    { paused: pause ? [...paused, addr] : paused.filter((p) => p !== addr) },
    pause ? { title: "Paused", body: `${addr} won't be emailed until you resume.` } : { title: "Resumed", body: `${addr} will get reports again.` });
  const saveTrading = (u: TradingUpdate, title: string) => updateTrading.mutate(u, {
    onSuccess: () => toast("success", title),
    onError: (e) => {
      if (e instanceof ApiError && (e.status === 401 || e.status === 403)) lock({ title: "Admin key not accepted", body: "Nothing was changed. Unlock again to edit.", error: true });
      else toast("error", "Couldn't save", errorText(e));
    },
  });

  return (
    <div className="mx-auto max-w-2xl space-y-6">
      <PageHeader eyebrow="Owner controls" title="Settings"
        right={d && (unlocked
          ? <><Badge tone="pos"><LockOpen className="h-3 w-3" aria-hidden />Editing unlocked</Badge><Button size="sm" onClick={() => lock({ title: "Locked", body: "The admin key was removed from this tab." })}><Lock className="h-4 w-4" aria-hidden />Lock</Button></>
          : <Button variant="primary" onClick={() => setUnlockOpen(true)}><KeyRound className="h-4 w-4" aria-hidden />Unlock to edit</Button>)} />

      {q.isPending ? (
        <div className="space-y-6" aria-busy="true" aria-label="Loading settings">
          {[0, 1, 2].map((i) => <Card key={i} className="p-6"><div className="flex gap-4"><Skeleton className="h-10 w-10" /><div className="flex-1"><Skeleton className="h-5 w-40" /><Skeleton className="mt-2 h-4 w-72 max-w-full" /></div></div></Card>)}
        </div>
      ) : q.isError && !d ? (
        <Card>
          <ErrorState error={q.error} onRetry={() => q.refetch()} title="Email settings aren't available" hint="Nothing is emailed while settings can't be loaded." />
        </Card>
      ) : d ? (
        <div className="anim-rise space-y-6">
          {!unlocked && (
            <div className="flex flex-wrap items-center gap-3 rounded-card border border-line bg-sunken/60 px-4 py-3 text-sm">
              <Lock className="h-4 w-4 shrink-0 text-muted" aria-hidden />
              <p className="min-w-0 flex-1 text-muted"><span className="font-medium text-ink">View only.</span> Unlock with the admin key to change these settings.</p>
            </div>
          )}

          <BudgetSection key={`${d.trading.order_cap.usd}-${d.trading.order_cap.date_et}`} t={d.trading} unlocked={unlocked} saving={saving} onSave={saveTrading} />

          <h2 className="px-1 pt-2 text-xs font-semibold uppercase tracking-[0.12em] text-subtle">Email</h2>

          {/* Mailbox (read-only) */}
          <Section id="mbx-title" icon={Mailbox} title="System mailbox"
            desc={<>
              <span className="break-all font-medium text-ink">{d.mail.mailbox ?? "Not configured"}</span>
              <span className="mt-2 block sm:hidden"><MailboxStatus connected={d.mail.mailbox_connected} /></span>
            </>}
            right={<span className="hidden sm:block"><MailboxStatus connected={d.mail.mailbox_connected} /></span>}>
            <div className="flex items-start gap-2.5 border-t border-line px-4 py-4 text-sm sm:px-6">
              <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-pos" aria-hidden />
              <p className="text-muted">
                The agent reads only emails from the assessor, <span className="break-all font-medium text-ink">{d.mail.assessor}</span>. Every other message is ignored and never shown here.
                <span className="mt-1 block text-xs text-subtle">Read-only — the mailbox is set up on the server.</span>
              </p>
            </div>
          </Section>

          {/* Sending switch */}
          <Section id="send-title" icon={Send} title={<label htmlFor="send-switch">Email sending</label>}
            desc="Daily reports and alerts by email."
            right={<Switch id="send-switch" label="Email sending" checked={d.mail.sending_enabled} onChange={onToggle}
              disabled={!unlocked || saving || (!d.mail.sending_enabled && recips.length === 0)} />}>
            <div className={cn("flex items-start gap-2.5 border-t px-4 py-4 text-sm sm:px-6", d.mail.sending_enabled ? "border-pos/20 bg-pos-soft/60" : "border-line bg-sunken/40")} aria-live="polite">
              {d.mail.sending_enabled
                ? <><CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-pos" aria-hidden /><p><span className="font-semibold">On.</span> <span className="text-muted">Reports and alerts are emailed only to the {active.length} active address{active.length === 1 ? "" : "es"} below{paused.length ? ` (${paused.length} paused)` : ""}.</span></p></>
                : <><CircleSlash className="mt-0.5 h-4 w-4 shrink-0 text-muted" aria-hidden /><p><span className="font-semibold">Off.</span> <span className="text-muted">Nothing is ever emailed while this is off. Reports stay on this dashboard.</span></p></>}
            </div>
            {unlocked && !d.mail.sending_enabled && recips.length === 0 && (
              <p className="border-t border-line px-4 py-3 text-xs text-muted sm:px-6">Add at least one recipient before turning sending on.</p>
            )}
          </Section>

          {/* Recipients */}
          <Section id="rcp-title" icon={Mail} title="Report recipients"
            desc="Reports and alerts go only to these addresses. Pause one to stop its emails for a while without removing it."
            right={<span className="text-xs tnum text-muted">{recips.length} / {MAX_RECIPIENTS}</span>}>
            {recips.length === 0 ? (
              <div className="border-t border-line"><EmptyState className="py-8" icon={Mail} title="No recipients yet" body={unlocked ? "Add an address below. Until then nothing can be emailed." : "Nothing can be emailed until an address is added."} /></div>
            ) : (
              <ul className="divide-y divide-line border-t border-line" aria-label="Recipients">
                {recips.map((r) => {
                  const isPaused = paused.includes(r);
                  return (
                    <li key={r} className="flex items-center gap-3 px-4 py-2.5 sm:px-6">
                      <span className={cn("grid h-8 w-8 shrink-0 place-items-center rounded-full text-xs font-semibold uppercase", isPaused ? "bg-sunken text-subtle" : "bg-accent-soft text-accent")} aria-hidden>{r[0]}</span>
                      <span className={cn("min-w-0 flex-1 break-all text-sm font-medium", isPaused && "text-muted line-through decoration-subtle/50")}>{r}</span>
                      {isPaused ? <Badge tone="warn"><Pause className="h-3 w-3" aria-hidden />Paused</Badge> : <Badge tone="pos">Active</Badge>}
                      {unlocked && (
                        <>
                          <Button size="sm" onClick={() => onPause(r, !isPaused)} disabled={saving} aria-label={`${isPaused ? "Resume" : "Pause"} emails to ${r}`}>
                            {isPaused ? <><Play className="h-3.5 w-3.5" aria-hidden />Resume</> : <><Pause className="h-3.5 w-3.5" aria-hidden />Pause</>}
                          </Button>
                          <IconButton label={`Remove ${r}`} onClick={() => onRemove(r)} disabled={saving} className="hover:bg-neg-soft hover:text-neg"><X className="h-4 w-4" aria-hidden /></IconButton>
                        </>
                      )}
                    </li>
                  );
                })}
              </ul>
            )}
            {d.mail.recipients_masked && recips.length > 0 && (
              <p className="border-t border-line px-4 py-3 text-xs text-muted sm:px-6">Addresses are partly hidden until you unlock.</p>
            )}
            {unlocked && (
              <form onSubmit={onAdd} noValidate className="border-t border-line px-4 py-4 sm:px-6">
                <label htmlFor={fieldId} className="text-sm font-medium">Add a recipient</label>
                <div className="mt-1.5 flex gap-2">
                  <input id={fieldId} type="email" inputMode="email" autoComplete="off" spellCheck={false} placeholder="name@example.com"
                    value={draft} onChange={(e) => setDraft(e.target.value)} onBlur={() => draft && setTouched(true)}
                    disabled={saving || recips.length >= MAX_RECIPIENTS}
                    aria-invalid={showDraftError} aria-describedby={`${fieldId}-help`}
                    className={cn("field min-w-0 flex-1", showDraftError && "border-neg focus-visible:border-neg")} />
                  <Button type="submit" disabled={saving || recips.length >= MAX_RECIPIENTS} className="h-10"><Plus className="h-4 w-4" aria-hidden />Add</Button>
                </div>
                <p id={`${fieldId}-help`} className={cn("mt-1.5 text-xs", showDraftError ? "text-neg" : "text-muted")} role={showDraftError ? "alert" : undefined}>
                  {showDraftError ? draftError : "You'll see exactly who will be emailed before anything is saved."}
                </p>
              </form>
            )}
          </Section>

          <SendersSection assessor={d.mail.assessor} senders={d.mail.instruction_senders ?? []} unlocked={unlocked} saving={saving}
            onSave={(list, ok, after) => save({ instruction_senders: list }, ok, after)} />

          <p className="px-1 text-xs text-muted">
            {d.updated_at ? <>Last updated {fmtDateTime(d.updated_at, tz)}</> : "Not changed yet — these are the defaults."}
          </p>

          <ConfirmDialog confirm={confirm} data={d} saving={saving} onCancel={() => setConfirm(null)} onConfirm={onConfirm} />
        </div>
      ) : null}

      <UnlockDialog open={unlockOpen} onOpenChange={setUnlockOpen}
        onUnlocked={(k) => { adminKey.set(k); setKey(k); setUnlockOpen(false); toast("success", "Editing unlocked", "Use Lock when you're done."); }} />
    </div>
  );
}
