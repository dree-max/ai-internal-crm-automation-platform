"use client";

import { createContext, useCallback, useContext, useMemo, useRef, useState } from "react";
import { AlertTriangle, CheckCircle2, Info, X } from "lucide-react";

export type ToastTone = "success" | "error" | "info";

interface ToastItem {
  id: number;
  tone: ToastTone;
  title: string;
  description?: string;
}

interface ToastApi {
  push: (tone: ToastTone, title: string, description?: string) => void;
  success: (title: string, description?: string) => void;
  error: (title: string, description?: string) => void;
  info: (title: string, description?: string) => void;
  dismiss: (id: number) => void;
}

const ToastContext = createContext<ToastApi | null>(null);

const TONE_STYLES: Record<ToastTone, { wrap: string; icon: string; Icon: typeof Info }> = {
  success: {
    wrap: "border-emerald-500/30 bg-[#0d1712] text-emerald-100",
    icon: "text-emerald-300",
    Icon: CheckCircle2,
  },
  error: {
    wrap: "border-rose-500/30 bg-[#170f12] text-rose-100",
    icon: "text-rose-300",
    Icon: AlertTriangle,
  },
  info: {
    wrap: "border-indigo-500/30 bg-[#0f1018] text-indigo-100",
    icon: "text-indigo-300",
    Icon: Info,
  },
};

const MAX_VISIBLE = 4;
const DURATION_MS: Record<ToastTone, number> = { success: 4_500, info: 5_500, error: 9_000 };

export function ToastProvider({ children }: { children: React.ReactNode }) {
  const [items, setItems] = useState<ToastItem[]>([]);
  const nextId = useRef(1);
  const timers = useRef(new Map<number, ReturnType<typeof setTimeout>>());

  const dismiss = useCallback((id: number) => {
    const timer = timers.current.get(id);
    if (timer) {
      clearTimeout(timer);
      timers.current.delete(id);
    }
    setItems((current) => current.filter((item) => item.id !== id));
  }, []);

  const push = useCallback(
    (tone: ToastTone, title: string, description?: string) => {
      const id = nextId.current++;
      setItems((current) => {
        const next = [...current, { id, tone, title, description }];
        // Keep the stack short so it never covers the workspace.
        const dropped = next.slice(0, Math.max(0, next.length - MAX_VISIBLE));
        dropped.forEach((item) => {
          const timer = timers.current.get(item.id);
          if (timer) {
            clearTimeout(timer);
            timers.current.delete(item.id);
          }
        });
        return next.slice(-MAX_VISIBLE);
      });
      timers.current.set(
        id,
        setTimeout(() => dismiss(id), DURATION_MS[tone]),
      );
    },
    [dismiss],
  );

  const api = useMemo<ToastApi>(
    () => ({
      push,
      dismiss,
      success: (title, description) => push("success", title, description),
      error: (title, description) => push("error", title, description),
      info: (title, description) => push("info", title, description),
    }),
    [push, dismiss],
  );

  return (
    <ToastContext.Provider value={api}>
      {children}
      <div
        aria-live="polite"
        aria-atomic="false"
        data-testid="toast-region"
        className="pointer-events-none fixed inset-x-0 bottom-0 z-[100] flex flex-col items-center gap-2 p-4 sm:items-end"
      >
        {items.map((item) => {
          const style = TONE_STYLES[item.tone];
          return (
            <div
              key={item.id}
              role={item.tone === "error" ? "alert" : "status"}
              className={`animate-toast-in pointer-events-auto flex w-full max-w-sm items-start gap-2.5 rounded-xl border px-3.5 py-3 shadow-2xl shadow-black/50 backdrop-blur-md ${style.wrap}`}
            >
              <style.Icon className={`mt-0.5 h-4 w-4 shrink-0 ${style.icon}`} aria-hidden="true" />
              <div className="min-w-0 flex-1">
                <p className="text-xs font-medium leading-snug">{item.title}</p>
                {item.description && (
                  <p className="mt-0.5 text-[11px] leading-relaxed opacity-75">{item.description}</p>
                )}
              </div>
              <button
                type="button"
                onClick={() => dismiss(item.id)}
                aria-label="Dismiss notification"
                className="-mr-1 rounded-md p-1 opacity-60 transition hover:bg-white/10 hover:opacity-100"
              >
                <X className="h-3 w-3" />
              </button>
            </div>
          );
        })}
      </div>
    </ToastContext.Provider>
  );
}

const noopToast: ToastApi = {
  push: () => undefined,
  success: () => undefined,
  error: () => undefined,
  info: () => undefined,
  dismiss: () => undefined,
};

/** Safe outside the provider (renders nothing) so components stay testable. */
export function useToast(): ToastApi {
  return useContext(ToastContext) ?? noopToast;
}
