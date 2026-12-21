"use client";

import { useEffect } from "react";
import { AlertTriangle, RefreshCw } from "lucide-react";

export default function GlobalError({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  useEffect(() => {
    // Surface the digest for correlation with backend logs; never render
    // stack traces or raw error messages to the user.
    console.error("Unhandled UI error", error.digest ?? "");
  }, [error]);

  return (
    <div className="flex min-h-screen items-center justify-center bg-[#09090b] px-4 text-zinc-100">
      <div className="w-full max-w-md rounded-2xl border border-white/[0.08] bg-white/[0.02] p-6 text-center shadow-2xl shadow-black/40">
        <span className="mx-auto flex h-11 w-11 items-center justify-center rounded-2xl bg-rose-500/15 text-rose-300">
          <AlertTriangle className="h-5 w-5" />
        </span>
        <h1 className="mt-4 text-base font-semibold tracking-tight">Something went wrong</h1>
        <p className="mt-1.5 text-xs leading-relaxed text-zinc-500">
          The workspace hit an unexpected error. Nothing was deleted — try again, and if it keeps
          happening share the support code below with your admin.
        </p>
        {error.digest && (
          <p className="mt-3 rounded-lg border border-white/[0.06] bg-black/30 px-2 py-1.5 text-[10px] text-zinc-500">
            Support code: <span className="font-mono text-zinc-300">{error.digest}</span>
          </p>
        )}
        <button
          onClick={reset}
          className="mt-5 inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-4 py-2 text-sm font-medium text-white shadow-lg shadow-indigo-950/40 transition hover:bg-indigo-500"
        >
          <RefreshCw className="h-4 w-4" /> Try again
        </button>
      </div>
    </div>
  );
}
