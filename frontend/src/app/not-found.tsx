import Link from "next/link";
import { Compass } from "lucide-react";

export default function NotFound() {
  return (
    <div className="flex min-h-screen items-center justify-center bg-[#09090b] px-4 text-zinc-100">
      <div className="w-full max-w-md rounded-2xl border border-white/[0.08] bg-white/[0.02] p-6 text-center shadow-2xl shadow-black/40">
        <span className="mx-auto flex h-11 w-11 items-center justify-center rounded-2xl bg-indigo-500/15 text-indigo-300">
          <Compass className="h-5 w-5" />
        </span>
        <h1 className="mt-4 text-base font-semibold tracking-tight">Page not found</h1>
        <p className="mt-1.5 text-xs leading-relaxed text-zinc-500">
          That address is not part of the workspace. Head back to the pipeline to continue.
        </p>
        <Link
          href="/"
          className="mt-5 inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-4 py-2 text-sm font-medium text-white shadow-lg shadow-indigo-950/40 transition hover:bg-indigo-500"
        >
          Back to workspace
        </Link>
      </div>
    </div>
  );
}
