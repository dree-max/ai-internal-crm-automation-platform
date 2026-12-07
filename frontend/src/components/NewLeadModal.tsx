"use client";

import { useState } from "react";
import { Loader2, X } from "lucide-react";
import { ApiError, type Lead } from "@/lib/api";

interface Props {
  onClose: () => void;
  onCreate: (payload: Partial<Lead>) => Promise<void>;
}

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

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4">
      <form
        onSubmit={submit}
        className="w-full max-w-md space-y-3 rounded-xl border border-zinc-800 bg-zinc-900 p-5"
      >
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-semibold">Create new lead</h2>
          <button type="button" onClick={onClose} className="text-zinc-400 hover:text-zinc-200">
            <X className="h-4 w-4" />
          </button>
        </div>

        {[
          { key: "company_name", placeholder: "Company name", type: "text", required: true },
          { key: "contact_name", placeholder: "Contact name", type: "text", required: true },
          { key: "contact_email", placeholder: "Contact email", type: "email", required: true },
          { key: "estimated_value", placeholder: "Estimated value ($)", type: "number", required: false },
          { key: "source", placeholder: "Source (inbound, referral…)", type: "text", required: false },
        ].map((field) => (
          <input
            key={field.key}
            required={field.required}
            type={field.type}
            placeholder={field.placeholder}
            value={form[field.key as keyof typeof form]}
            onChange={(event) => setForm({ ...form, [field.key]: event.target.value })}
            className="w-full rounded-lg border border-zinc-700 bg-zinc-950 px-3 py-2 text-sm outline-none focus:border-indigo-500"
          />
        ))}

        <textarea
          placeholder="Initial notes…"
          rows={3}
          value={form.notes}
          onChange={(event) => setForm({ ...form, notes: event.target.value })}
          className="w-full rounded-lg border border-zinc-700 bg-zinc-950 px-3 py-2 text-sm outline-none focus:border-indigo-500"
        />

        {error && (
          <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-xs text-rose-200">
            {error}
          </div>
        )}

        <button
          type="submit"
          disabled={busy}
          className="flex w-full items-center justify-center gap-2 rounded-lg bg-indigo-600 py-2 text-sm font-medium text-white hover:bg-indigo-500 disabled:opacity-60"
        >
          {busy && <Loader2 className="h-4 w-4 animate-spin" />}
          Save lead
        </button>
      </form>
    </div>
  );
}
