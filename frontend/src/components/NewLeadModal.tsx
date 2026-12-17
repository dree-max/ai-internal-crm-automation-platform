"use client";

import { useEffect, useState } from "react";
import { Loader2, UserPlus, X } from "lucide-react";
import { ApiError, type Lead } from "@/lib/api";

interface Props {
  onClose: () => void;
  onCreate: (payload: Partial<Lead>) => Promise<void>;
}

const inputClass =
  "w-full rounded-lg border border-white/[0.1] bg-white/[0.03] px-3 py-2 text-sm text-zinc-100 outline-none transition placeholder:text-zinc-600 focus:border-indigo-400/70 focus:bg-white/[0.05]";

const labelClass = "mb-1.5 block text-[11px] font-medium text-zinc-400";

export default function NewLeadModal({ onClose, onCreate }: Props) {
  const [form, setForm] = useState({
    company_name: "",
    contact_name: "",
    contact_email: "",
    estimated_value: "12000",
    source: "inbound",
    notes: "",
  });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") onClose();
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [onClose]);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await onCreate({
        ...form,
        estimated_value: Number(form.estimated_value) || 0,
      });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not create the lead.");
    } finally {
      setBusy(false);
    }
  }

  function setField(key: keyof typeof form, value: string) {
    setForm((current) => ({ ...current, [key]: value }));
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center overflow-y-auto bg-black/70 p-4 backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
      aria-label="Create new lead"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
    >
      <form
        onSubmit={submit}
        className="animate-scale-in my-6 w-full max-w-lg space-y-4 rounded-2xl border border-white/[0.08] bg-[#0f0f15] p-6 shadow-2xl shadow-black/60"
      >
        <div className="flex items-start justify-between gap-3">
          <div>
            <h2 className="flex items-center gap-2 text-base font-semibold tracking-tight">
              <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-indigo-500/15 text-indigo-300">
                <UserPlus className="h-4 w-4" />
              </span>
              Create new lead
            </h2>
            <p className="mt-1.5 text-xs text-zinc-500">
              Add a company to your pipeline — you can upload documents right after.
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1.5 text-zinc-500 transition hover:bg-white/[0.06] hover:text-zinc-200"
            aria-label="Close"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="grid gap-3 sm:grid-cols-2">
          <label className="block sm:col-span-2">
            <span className={labelClass}>Company name</span>
            <input
              required
              autoFocus
              type="text"
              placeholder="Acme Corp"
              value={form.company_name}
              onChange={(event) => setField("company_name", event.target.value)}
              className={inputClass}
            />
          </label>

          <label className="block">
            <span className={labelClass}>Contact name</span>
            <input
              required
              type="text"
              placeholder="Jane Doe"
              value={form.contact_name}
              onChange={(event) => setField("contact_name", event.target.value)}
              className={inputClass}
            />
          </label>

          <label className="block">
            <span className={labelClass}>Contact email</span>
            <input
              required
              type="email"
              placeholder="jane@acme.com"
              value={form.contact_email}
              onChange={(event) => setField("contact_email", event.target.value)}
              className={inputClass}
            />
          </label>

          <label className="block">
            <span className={labelClass}>Estimated value ($)</span>
            <input
              type="number"
              min={0}
              placeholder="12000"
              value={form.estimated_value}
              onChange={(event) => setField("estimated_value", event.target.value)}
              className={inputClass}
            />
          </label>

          <label className="block">
            <span className={labelClass}>Source</span>
            <input
              type="text"
              placeholder="inbound, referral…"
              value={form.source}
              onChange={(event) => setField("source", event.target.value)}
              className={inputClass}
            />
          </label>
        </div>

        <label className="block">
          <span className={labelClass}>Initial notes</span>
          <textarea
            placeholder="What does the client need?"
            rows={3}
            value={form.notes}
            onChange={(event) => setField("notes", event.target.value)}
            className={`${inputClass} resize-none`}
          />
        </label>

        {error && (
          <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-200">
            {error}
          </div>
        )}

        <div className="flex items-center justify-end gap-2 pt-1">
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg border border-white/[0.08] px-3.5 py-2 text-sm text-zinc-300 transition hover:bg-white/[0.06]"
          >
            Cancel
          </button>
          <button
            type="submit"
            disabled={busy}
            className="inline-flex items-center justify-center gap-2 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white shadow-lg shadow-indigo-950/40 transition hover:bg-indigo-500 disabled:opacity-60"
          >
            {busy && <Loader2 className="h-4 w-4 animate-spin" />}
            Save lead
          </button>
        </div>
      </form>
    </div>
  );
}
