import { createContext, useCallback, useContext, useMemo, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { AnimatePresence, motion } from "framer-motion";
import { AlertTriangle, CheckCircle2, X } from "lucide-react";
import { cn } from "../lib/utils";

type Kind = "success" | "error";
interface Toast { id: number; kind: Kind; title: string; body?: string }
interface Ctx { toast: (kind: Kind, title: string, body?: string) => void }

const ToastCtx = createContext<Ctx | null>(null);

/** Minimal toast stack: polite live region for success, assertive for errors. */
export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<Toast[]>([]);
  const n = useRef(0);
  const dismiss = useCallback((id: number) => setItems((l) => l.filter((t) => t.id !== id)), []);
  const toast = useCallback((kind: Kind, title: string, body?: string) => {
    const id = ++n.current;
    setItems((l) => [...l.slice(-2), { id, kind, title, body }]);
    setTimeout(() => dismiss(id), kind === "error" ? 8000 : 4500);
  }, [dismiss]);
  const v = useMemo(() => ({ toast }), [toast]);

  return (
    <ToastCtx.Provider value={v}>
      {children}
      {createPortal(
        <div className="no-print pointer-events-none fixed inset-x-0 bottom-20 z-[60] flex flex-col items-center gap-2 px-4 md:bottom-6 md:items-end md:px-6">
          <div className="sr-only" aria-live="polite">{items.filter((t) => t.kind === "success").map((t) => t.title).join(". ")}</div>
          <div className="sr-only" aria-live="assertive">{items.filter((t) => t.kind === "error").map((t) => `${t.title}. ${t.body ?? ""}`).join(" ")}</div>
          <AnimatePresence initial={false}>
            {items.map((t) => (
              <motion.div
                key={t.id} layout
                initial={{ opacity: 0, y: 12, scale: 0.98 }} animate={{ opacity: 1, y: 0, scale: 1 }} exit={{ opacity: 0, y: 8, transition: { duration: 0.15 } }}
                transition={{ duration: 0.22, ease: [0.2, 0.8, 0.2, 1] }}
                className="pointer-events-auto flex w-full max-w-sm items-start gap-3 rounded-card border border-line bg-surface px-4 py-3 shadow-pop"
              >
                {t.kind === "success"
                  ? <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-pos" aria-hidden />
                  : <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-neg" aria-hidden />}
                <div className="min-w-0 flex-1">
                  <p className="text-sm font-semibold">{t.title}</p>
                  {t.body && <p className={cn("mt-0.5 text-sm text-muted")}>{t.body}</p>}
                </div>
                <button onClick={() => dismiss(t.id)} className="-mr-1 -mt-0.5 grid h-7 w-7 shrink-0 place-items-center rounded-ctl text-muted hover:bg-sunken hover:text-ink" aria-label="Dismiss notification">
                  <X className="h-4 w-4" />
                </button>
              </motion.div>
            ))}
          </AnimatePresence>
        </div>,
        document.body,
      )}
    </ToastCtx.Provider>
  );
}

export function useToast() {
  const c = useContext(ToastCtx);
  if (!c) throw new Error("useToast outside provider");
  return c.toast;
}
