import * as RD from "@radix-ui/react-dialog";
import { forwardRef, type ButtonHTMLAttributes, type HTMLAttributes, type ReactNode } from "react";
import { AlertTriangle, CheckCircle2, Inbox, RefreshCw, X, XOctagon } from "lucide-react";
import { cn } from "../lib/utils";
import type { Level } from "../types";

export function Card({ className, ...p }: HTMLAttributes<HTMLElement>) {
  return <section className={cn("rounded-card border border-line bg-surface shadow-card", className)} {...p} />;
}
export function CardHeader({ title, desc, right, id, className }: { title: ReactNode; desc?: ReactNode; right?: ReactNode; id?: string; className?: string }) {
  return (
    <div className={cn("flex flex-wrap items-start justify-between gap-x-4 gap-y-2 px-4 pt-4 sm:px-6 sm:pt-5", className)}>
      <div className="min-w-0">
        <h2 id={id} className="text-md font-semibold tracking-tight">{title}</h2>
        {desc && <p className="mt-0.5 text-sm text-muted">{desc}</p>}
      </div>
      {right && <div className="flex flex-wrap items-center gap-2">{right}</div>}
    </div>
  );
}

type BtnProps = ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "secondary" | "ghost"; size?: "sm" | "md" };
export const Button = forwardRef<HTMLButtonElement, BtnProps>(function Button({ className, variant = "secondary", size = "md", ...p }, ref) {
  return (
    <button
      ref={ref}
      className={cn(
        "inline-flex select-none items-center justify-center gap-1.5 whitespace-nowrap rounded-ctl font-medium transition-colors disabled:pointer-events-none disabled:opacity-50",
        size === "sm" ? "h-8 px-2.5 text-sm" : "h-9 px-3 text-sm",
        variant === "primary" && "bg-accent text-accent-fg hover:bg-accent/90",
        variant === "secondary" && "border border-line bg-surface text-ink hover:bg-sunken",
        variant === "ghost" && "text-muted hover:bg-sunken hover:text-ink",
        className,
      )}
      {...p}
    />
  );
});

export function Badge({ className, tone = "neutral", ...p }: HTMLAttributes<HTMLSpanElement> & { tone?: "neutral" | "pos" | "neg" | "warn" | "accent" }) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 whitespace-nowrap rounded-full px-2 py-0.5 text-xs font-medium",
        tone === "neutral" && "bg-sunken text-muted",
        tone === "pos" && "bg-pos-soft text-pos",
        tone === "neg" && "bg-neg-soft text-neg",
        tone === "warn" && "bg-warn-soft text-warn",
        tone === "accent" && "bg-accent-soft text-accent",
        className,
      )}
      {...p}
    />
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

export function EmptyState({ title, body, icon: Icon = Inbox, className }: { title: string; body?: ReactNode; icon?: typeof Inbox; className?: string }) {
  return (
    <div className={cn("flex flex-col items-center justify-center gap-2 px-6 py-10 text-center", className)}>
      <span className="grid h-10 w-10 place-items-center rounded-full bg-sunken text-subtle"><Icon className="h-5 w-5" aria-hidden /></span>
      <p className="font-medium">{title}</p>
      {body && <p className="max-w-sm text-sm text-muted">{body}</p>}
    </div>
  );
}
export function ErrorState({ error, onRetry, className }: { error: unknown; onRetry: () => void; className?: string }) {
  return (
    <div role="alert" className={cn("flex flex-col items-center justify-center gap-3 px-6 py-12 text-center", className)}>
      <span className="grid h-10 w-10 place-items-center rounded-full bg-neg-soft text-neg"><AlertTriangle className="h-5 w-5" aria-hidden /></span>
      <div>
        <p className="font-medium">Couldn't load the latest data</p>
        <p className="mt-1 text-sm text-muted">{error instanceof Error ? error.message : "Unknown error"}. We'll keep trying every 30 seconds.</p>
      </div>
      <Button onClick={onRetry}><RefreshCw className="h-4 w-4" aria-hidden /> Try again</Button>
    </div>
  );
}

/** Segmented control (radio group semantics). */
export function Segmented<T extends string>({ value, onChange, options, label, className }: { value: T; onChange: (v: T) => void; options: { value: T; label: ReactNode; title?: string }[]; label: string; className?: string }) {
  return (
    <div role="radiogroup" aria-label={label} className={cn("inline-flex rounded-ctl border border-line bg-sunken p-0.5", className)}>
      {options.map((o) => (
        <button
          key={o.value}
          role="radio"
          aria-checked={value === o.value}
          title={o.title}
          onClick={() => onChange(o.value)}
          className={cn(
            "inline-flex h-7 items-center gap-1 rounded-[6px] px-2.5 text-xs font-medium transition-colors",
            value === o.value ? "bg-surface text-ink shadow-card" : "text-muted hover:text-ink",
          )}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}

export function Sheet({ open, onOpenChange, title, desc, children }: { open: boolean; onOpenChange: (o: boolean) => void; title: ReactNode; desc?: ReactNode; children: ReactNode }) {
  return (
    <RD.Root open={open} onOpenChange={onOpenChange}>
      <RD.Portal>
        <RD.Overlay className="anim-overlay fixed inset-0 z-40 bg-black/40" />
        <RD.Content className="anim-sheet fixed inset-y-0 right-0 z-50 flex w-full max-w-[560px] flex-col border-l border-line bg-surface shadow-pop focus:outline-none">
          <div className="flex items-start justify-between gap-4 border-b border-line px-4 py-4 sm:px-6">
            <div className="min-w-0">
              <RD.Title className="text-lg font-semibold tracking-tight">{title}</RD.Title>
              {desc ? <RD.Description className="mt-0.5 text-sm text-muted">{desc}</RD.Description> : <RD.Description className="sr-only">Details</RD.Description>}
            </div>
            <RD.Close asChild>
              <button className="grid h-9 w-9 shrink-0 place-items-center rounded-ctl text-muted hover:bg-sunken hover:text-ink" aria-label="Close"><X className="h-5 w-5" /></button>
            </RD.Close>
          </div>
          <div className="flex-1 overflow-y-auto px-4 py-5 sm:px-6">{children}</div>
        </RD.Content>
      </RD.Portal>
    </RD.Root>
  );
}

export function Modal({ open, onOpenChange, title, desc, children, className }: { open: boolean; onOpenChange: (o: boolean) => void; title: ReactNode; desc?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <RD.Root open={open} onOpenChange={onOpenChange}>
      <RD.Portal>
        <RD.Overlay className="anim-overlay fixed inset-0 z-40 bg-black/40" />
        <RD.Content className={cn("anim-dialog fixed left-1/2 top-1/2 z-50 flex max-h-[85vh] w-[calc(100vw-24px)] max-w-2xl -translate-x-1/2 -translate-y-1/2 flex-col rounded-card border border-line bg-surface shadow-pop focus:outline-none", className)}>
          <div className="flex items-start justify-between gap-4 border-b border-line px-4 py-4 sm:px-6">
            <div className="min-w-0">
              <RD.Title className="text-lg font-semibold tracking-tight">{title}</RD.Title>
              {desc ? <RD.Description className="mt-0.5 text-sm text-muted">{desc}</RD.Description> : <RD.Description className="sr-only">Dialog</RD.Description>}
            </div>
            <RD.Close asChild>
              <button className="grid h-9 w-9 shrink-0 place-items-center rounded-ctl text-muted hover:bg-sunken hover:text-ink" aria-label="Close"><X className="h-5 w-5" /></button>
            </RD.Close>
          </div>
          <div className="overflow-y-auto px-4 py-5 sm:px-6">{children}</div>
        </RD.Content>
      </RD.Portal>
    </RD.Root>
  );
}

export function Stat({ label, children, sub, className }: { label: string; children: ReactNode; sub?: ReactNode; className?: string }) {
  return (
    <div className={cn("min-w-0", className)}>
      <dt className="text-xs font-medium text-muted">{label}</dt>
      <dd className="mt-1 text-xl font-semibold tracking-tight">{children}</dd>
      {sub && <dd className="mt-0.5 text-sm text-muted">{sub}</dd>}
    </div>
  );
}
