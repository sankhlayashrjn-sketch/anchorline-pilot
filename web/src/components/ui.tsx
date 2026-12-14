import * as RD from "@radix-ui/react-dialog";
import { forwardRef, useRef, type ButtonHTMLAttributes, type HTMLAttributes, type KeyboardEvent, type ReactNode } from "react";
import { AlertTriangle, CheckCircle2, CloudOff, Inbox, Loader2, RefreshCw, X, XOctagon } from "lucide-react";
import { cn } from "../lib/utils";
import { ApiError } from "../lib/api";
import type { Level } from "../types";

/* ---------------- Surfaces ---------------- */

export function Card({ className, ...p }: HTMLAttributes<HTMLElement>) {
  return <section className={cn("glass glass-hover rounded-card", className)} {...p} />;
}
export function CardHeader({ title, desc, right, id, className }: { title: ReactNode; desc?: ReactNode; right?: ReactNode; id?: string; className?: string }) {
  return (
    <div className={cn("flex flex-wrap items-start justify-between gap-x-4 gap-y-3 px-4 pt-4 sm:px-6 sm:pt-5", className)}>
      <div className="min-w-0">
        <h2 id={id} className="text-md font-semibold tracking-tight">{title}</h2>
        {desc && <p className="mt-0.5 text-sm text-muted">{desc}</p>}
      </div>
      {right && <div className="flex flex-wrap items-center gap-2">{right}</div>}
    </div>
  );
}

/* ---------------- Controls ---------------- */

type BtnProps = ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "secondary" | "ghost" | "danger"; size?: "sm" | "md" | "lg"; loading?: boolean };
export const Button = forwardRef<HTMLButtonElement, BtnProps>(function Button({ className, variant = "secondary", size = "md", loading, disabled, children, ...p }, ref) {
  return (
    <button
      ref={ref}
      disabled={disabled || loading}
      aria-busy={loading || undefined}
      className={cn(
        "inline-flex select-none items-center justify-center gap-1.5 whitespace-nowrap rounded-ctl font-medium transition-[background-color,border-color,color,box-shadow] duration-150 disabled:pointer-events-none disabled:opacity-50",
        size === "sm" && "h-8 px-2.5 text-sm",
        size === "md" && "h-9 px-3.5 text-sm",
        size === "lg" && "h-11 px-4 text-base",
        variant === "primary" && "bg-gradient-to-b from-accent to-accent/80 text-accent-fg shadow-glow hover:brightness-110",
        variant === "secondary" && "border border-line bg-surface text-ink shadow-card hover:border-subtle/40 hover:bg-sunken/60",
        variant === "ghost" && "text-muted hover:bg-sunken hover:text-ink",
        variant === "danger" && "bg-neg text-white shadow-card hover:bg-neg/90 dark:text-page",
        className,
      )}
      {...p}
    >
      {loading && <Loader2 className="h-4 w-4 animate-spin" aria-hidden />}
      {children}
    </button>
  );
});

export const IconButton = forwardRef<HTMLButtonElement, ButtonHTMLAttributes<HTMLButtonElement> & { label: string }>(function IconButton({ className, label, ...p }, ref) {
  return (
    <button ref={ref} aria-label={label} title={label}
      className={cn("grid h-9 w-9 shrink-0 place-items-center rounded-ctl text-muted transition-colors hover:bg-sunken hover:text-ink disabled:opacity-50", className)} {...p} />
  );
});

/** Accessible on/off switch. */
export function Switch({ checked, onChange, label, disabled, id }: { checked: boolean; onChange: (v: boolean) => void; label: string; disabled?: boolean; id?: string }) {
  return (
    <button
      id={id} type="button" role="switch" aria-checked={checked} aria-label={label} disabled={disabled}
      onClick={() => onChange(!checked)}
      className={cn(
        "relative inline-flex h-7 w-12 shrink-0 items-center rounded-full border transition-colors duration-200 disabled:cursor-not-allowed disabled:opacity-50",
        checked ? "border-accent bg-accent" : "border-line bg-sunken",
      )}
    >
      <span className={cn("inline-block h-5 w-5 rounded-full bg-white shadow-raised transition-transform duration-200 ease-out", checked ? "translate-x-[22px]" : "translate-x-[3px]")} />
    </button>
  );
}

/** Segmented control (radio group semantics, arrow-key navigation). */
export function Segmented<T extends string>({ value, onChange, options, label, className, size = "sm" }: { value: T; onChange: (v: T) => void; options: { value: T; label: ReactNode; title?: string }[]; label: string; className?: string; size?: "sm" | "md" }) {
  const onKey = (e: KeyboardEvent) => {
    if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
    e.preventDefault();
    const i = options.findIndex((o) => o.value === value);
    const n = options[(i + (e.key === "ArrowRight" ? 1 : options.length - 1)) % options.length];
    onChange(n.value);
  };
  return (
    <div role="radiogroup" aria-label={label} onKeyDown={onKey} className={cn("inline-flex rounded-ctl border border-line bg-sunken p-0.5", className)}>
      {options.map((o) => (
        <button
          key={o.value} type="button" role="radio" aria-checked={value === o.value} tabIndex={value === o.value ? 0 : -1} title={o.title}
          onClick={() => onChange(o.value)}
          className={cn(
            "inline-flex items-center gap-1 rounded-[6px] px-2.5 font-medium transition-colors",
            size === "sm" ? "h-7 text-xs" : "h-8 text-sm",
            value === o.value ? "bg-surface text-ink shadow-card" : "text-muted hover:text-ink",
          )}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}

/** Underlined tabs (WAI-ARIA tabs pattern). Panels are rendered by the caller with `tabPanelProps`. */
export function Tabs<T extends string>({ value, onChange, tabs, label, idPrefix }: { value: T; onChange: (v: T) => void; tabs: { value: T; label: ReactNode; badge?: ReactNode }[]; label: string; idPrefix: string }) {
  const refs = useRef<(HTMLButtonElement | null)[]>([]);
  const onKey = (e: KeyboardEvent, i: number) => {
    let n = -1;
    if (e.key === "ArrowRight") n = (i + 1) % tabs.length;
    if (e.key === "ArrowLeft") n = (i - 1 + tabs.length) % tabs.length;
    if (e.key === "Home") n = 0;
    if (e.key === "End") n = tabs.length - 1;
    if (n < 0) return;
    e.preventDefault();
    onChange(tabs[n].value);
    refs.current[n]?.focus();
  };
  return (
    <div role="tablist" aria-label={label} className="scrollbar-none -mx-4 flex gap-1 overflow-x-auto border-b border-line px-4 sm:mx-0 sm:px-0">
      {tabs.map((t, i) => {
        const on = t.value === value;
        return (
          <button
            key={t.value} ref={(el) => (refs.current[i] = el)} role="tab" type="button" id={`${idPrefix}-tab-${t.value}`}
            aria-selected={on} aria-controls={`${idPrefix}-panel-${t.value}`} tabIndex={on ? 0 : -1}
            onClick={() => onChange(t.value)} onKeyDown={(e) => onKey(e, i)}
            className={cn(
              "relative inline-flex h-11 shrink-0 items-center gap-2 rounded-t-ctl px-3 text-sm font-medium transition-colors",
              on ? "text-ink" : "text-muted hover:text-ink",
            )}
          >
            {t.label}
            {t.badge}
            <span className={cn("absolute inset-x-2 -bottom-px h-0.5 rounded-full transition-colors", on ? "bg-ink" : "bg-transparent")} aria-hidden />
          </button>
        );
      })}
    </div>
  );
}
export const tabPanelProps = (idPrefix: string, value: string) => ({
  role: "tabpanel" as const, id: `${idPrefix}-panel-${value}`, "aria-labelledby": `${idPrefix}-tab-${value}`, tabIndex: 0,
});

/* ---------------- Status ---------------- */

type Tone = "neutral" | "pos" | "neg" | "warn" | "accent";
export function Badge({ className, tone = "neutral", ...p }: HTMLAttributes<HTMLSpanElement> & { tone?: Tone }) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 whitespace-nowrap rounded-full px-2 py-0.5 text-xs font-medium ring-1 ring-inset",
        tone === "neutral" && "bg-sunken text-muted ring-line",
        tone === "pos" && "bg-pos-soft text-pos ring-pos/15",
        tone === "neg" && "bg-neg-soft text-neg ring-neg/15",
        tone === "warn" && "bg-warn-soft text-warn ring-warn/20",
        tone === "accent" && "bg-accent-soft text-accent ring-accent/15",
        className,
      )}
      {...p}
    />
  );
}

/** Small coloured status dot + text. */
export function StatusDot({ tone, children, pulse, className }: { tone: Tone; children: ReactNode; pulse?: boolean; className?: string }) {
  const bg = { neutral: "bg-subtle", pos: "bg-pos", neg: "bg-neg", warn: "bg-warn", accent: "bg-accent" }[tone];
  return (
    <span className={cn("inline-flex items-center gap-2", className)}>
      <span className="relative flex h-2 w-2" aria-hidden>
        {pulse && <span className={cn("absolute inline-flex h-full w-full animate-ping rounded-full opacity-50 motion-reduce:hidden", bg)} />}
        <span className={cn("relative inline-flex h-2 w-2 rounded-full", bg)} />
      </span>
      {children}
    </span>
  );
}

export const LEVEL: Record<Level, { tone: "pos" | "warn" | "neg"; text: string; Icon: typeof CheckCircle2 }> = {
  ok: { tone: "pos", text: "OK", Icon: CheckCircle2 },
  warn: { tone: "warn", text: "Watch", Icon: AlertTriangle },
  breach: { tone: "neg", text: "Breach", Icon: XOctagon },
};
export function LevelBadge({ level, text, className }: { level: Level; text?: string; className?: string }) {
  const L = LEVEL[level];
  return (
    <Badge tone={L.tone} className={className}>
      <L.Icon className="h-3.5 w-3.5" aria-hidden /> {text ?? L.text}
    </Badge>
  );
}

/** Thin progress bar with an accessible name. */
export function ProgressBar({ value, max, label, className, tone = "accent" }: { value: number; max: number; label: string; className?: string; tone?: "accent" | "pos" }) {
  const p = Math.max(0, Math.min(1, max ? value / max : 0));
  return (
    <div className={cn("h-1.5 overflow-hidden rounded-full bg-sunken ring-1 ring-inset ring-line/60", className)} role="progressbar" aria-label={label} aria-valuemin={0} aria-valuemax={max} aria-valuenow={value}>
      <div className={cn("h-full rounded-full transition-[width] duration-700 ease-out", tone === "accent" ? "bg-accent" : "bg-pos")} style={{ width: `${p * 100}%` }} />
    </div>
  );
}

export function Skeleton({ className, ...p }: HTMLAttributes<HTMLDivElement>) {
  return <div aria-hidden className={cn("skeleton", className)} {...p} />;
}

/** Signed money/percent with icon + sign + colour (colour is never the only signal). */
export function Delta({ value, text, className, size = "sm" }: { value: number | null | undefined; text: string; className?: string; size?: "sm" | "md" }) {
  if (value == null) return <span className={cn("text-subtle", className)}>—</span>;
  const up = value > 0, down = value < 0;
  return (
    <span className={cn("inline-flex items-baseline gap-1 whitespace-nowrap tnum font-medium", up && "text-pos", down && "text-neg", !up && !down && "text-muted", className)}>
      <span aria-hidden className={size === "md" ? "text-[0.8em]" : "text-[0.75em]"}>{up ? "▲" : down ? "▼" : "•"}</span>
      <span className="sr-only">{up ? "up" : down ? "down" : "unchanged"}</span>
      <span>{text}</span>
    </span>
  );
}

/* ---------------- Empty / error ---------------- */

export function EmptyState({ title, body, icon: Icon = Inbox, className, action }: { title: string; body?: ReactNode; icon?: typeof Inbox; className?: string; action?: ReactNode }) {
  return (
    <div className={cn("flex flex-col items-center justify-center gap-1.5 px-6 py-12 text-center", className)}>
      <span className="mb-2 grid h-11 w-11 place-items-center rounded-full bg-sunken text-subtle ring-1 ring-inset ring-line"><Icon className="h-5 w-5" aria-hidden /></span>
      <p className="text-sm font-semibold">{title}</p>
      {body && <p className="max-w-sm text-sm text-muted">{body}</p>}
      {action && <div className="mt-3">{action}</div>}
    </div>
  );
}

export function errorText(error: unknown) {
  if (error instanceof ApiError) {
    if (error.status === 0) return "The server can't be reached right now.";
    if (error.status === 404) return "This part of the service isn't available yet.";
    return error.detail ?? `The server answered with an error (${error.status}).`;
  }
  return error instanceof Error ? error.message : "Unknown error";
}

export function ErrorState({ error, onRetry, className, title = "Couldn't load the latest data", hint = "We'll keep trying every 30 seconds." }: { error: unknown; onRetry: () => void; className?: string; title?: string; hint?: string | null }) {
  const offline = error instanceof ApiError && (error.status === 0 || error.status === 404);
  const Icon = offline ? CloudOff : AlertTriangle;
  return (
    <div role="alert" className={cn("flex flex-col items-center justify-center gap-3 px-6 py-14 text-center", className)}>
      <span className={cn("grid h-11 w-11 place-items-center rounded-full ring-1 ring-inset", offline ? "bg-sunken text-muted ring-line" : "bg-neg-soft text-neg ring-neg/15")}><Icon className="h-5 w-5" aria-hidden /></span>
      <div>
        <p className="text-sm font-semibold">{title}</p>
        <p className="mt-1 max-w-sm text-sm text-muted">{errorText(error)}{hint ? ` ${hint}` : ""}</p>
      </div>
      <Button onClick={onRetry}><RefreshCw className="h-4 w-4" aria-hidden /> Try again</Button>
    </div>
  );
}

/* ---------------- Overlays ---------------- */

const CloseX = () => (
  <RD.Close asChild>
    <button className="-mr-1 grid h-9 w-9 shrink-0 place-items-center rounded-ctl text-muted transition-colors hover:bg-sunken hover:text-ink" aria-label="Close"><X className="h-5 w-5" /></button>
  </RD.Close>
);

export function Sheet({ open, onOpenChange, title, desc, children }: { open: boolean; onOpenChange: (o: boolean) => void; title: ReactNode; desc?: ReactNode; children: ReactNode }) {
  return (
    <RD.Root open={open} onOpenChange={onOpenChange}>
      <RD.Portal>
        <RD.Overlay className="anim-overlay fixed inset-0 z-40 bg-black/40 backdrop-blur-[2px]" />
        <RD.Content className="anim-sheet fixed inset-x-0 bottom-0 top-10 z-50 flex flex-col rounded-t-2xl border-t border-line bg-surface shadow-pop focus:outline-none sm:inset-y-0 sm:left-auto sm:right-0 sm:top-0 sm:w-full sm:max-w-[560px] sm:rounded-none sm:border-l sm:border-t-0">
          <div className="flex items-start justify-between gap-4 border-b border-line px-4 py-4 sm:px-6">
            <div className="min-w-0">
              <RD.Title className="text-lg font-semibold tracking-tight">{title}</RD.Title>
              {desc ? <RD.Description className="mt-0.5 text-sm text-muted">{desc}</RD.Description> : <RD.Description className="sr-only">Details</RD.Description>}
            </div>
            <CloseX />
          </div>
          <div className="flex-1 overflow-y-auto overscroll-contain px-4 py-5 pb-safe sm:px-6">{children}</div>
        </RD.Content>
      </RD.Portal>
    </RD.Root>
  );
}

export function Modal({ open, onOpenChange, title, desc, children, footer, className }: { open: boolean; onOpenChange: (o: boolean) => void; title: ReactNode; desc?: ReactNode; children: ReactNode; footer?: ReactNode; className?: string }) {
  return (
    <RD.Root open={open} onOpenChange={onOpenChange}>
      <RD.Portal>
        <RD.Overlay className="anim-overlay fixed inset-0 z-40 bg-black/40 backdrop-blur-[2px]" />
        <RD.Content className={cn("anim-dialog fixed left-1/2 top-1/2 z-50 flex max-h-[85vh] w-[calc(100vw-24px)] max-w-2xl -translate-x-1/2 -translate-y-1/2 flex-col rounded-2xl border border-line bg-surface shadow-pop focus:outline-none", className)}>
          <div className="flex items-start justify-between gap-4 px-5 pb-2 pt-5 sm:px-6">
            <div className="min-w-0">
              <RD.Title className="text-lg font-semibold tracking-tight">{title}</RD.Title>
              {desc ? <RD.Description className="mt-1 text-sm text-muted">{desc}</RD.Description> : <RD.Description className="sr-only">Dialog</RD.Description>}
            </div>
            <CloseX />
          </div>
          <div className="overflow-y-auto px-5 py-3 sm:px-6">{children}</div>
          {footer && <div className="mt-2 flex flex-col-reverse gap-2 border-t border-line bg-sunken/40 px-5 py-4 sm:flex-row sm:justify-end sm:px-6">{footer}</div>}
          {!footer && <div className="h-3" />}
        </RD.Content>
      </RD.Portal>
    </RD.Root>
  );
}

/* ---------------- Numbers ---------------- */

export function Stat({ label, children, sub, className }: { label: ReactNode; children: ReactNode; sub?: ReactNode; className?: string }) {
  return (
    <div className={cn("min-w-0", className)}>
      <dt className="label">{label}</dt>
      <dd className="mt-1.5 tnum text-xl font-semibold tracking-tight">{children}</dd>
      {sub && <dd className="mt-0.5 text-xs text-muted">{sub}</dd>}
    </div>
  );
}
