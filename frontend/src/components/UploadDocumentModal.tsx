"use client";

import { useEffect, useState } from "react";
import { FileUp, Loader2, Upload, X } from "lucide-react";
import { ApiError, type Lead } from "@/lib/api";

interface Props {
  leads: Lead[];
  initialLeadId?: number | null;
  onClose: () => void;
  onUpload: (leadId: number, file: File) => Promise<void>;
}

const MAX_BYTES = 10 * 1024 * 1024;

function formatSize(bytes: number): string {
  if (bytes >= 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
  return `${Math.round(bytes / 1024)} KB`;
}

export default function UploadDocumentModal({ leads, initialLeadId, onClose, onUpload }: Props) {
  const [leadId, setLeadId] = useState<string>(
    initialLeadId ? String(initialLeadId) : leads[0] ? String(leads[0].id) : "",
  );
  const [file, setFile] = useState<File | null>(null);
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
    if (!leadId || !file) return;
    if (file.size > MAX_BYTES) {
      setError(`"${file.name}" is ${formatSize(file.size)} — the limit is 10 MB.`);
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await onUpload(Number(leadId), file);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Upload failed.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center overflow-y-auto bg-black/70 p-4 backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
      aria-label="Upload document to a lead"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
    >
      <form
        onSubmit={submit}
        className="animate-scale-in my-6 w-full max-w-md space-y-4 rounded-2xl border border-white/[0.08] bg-[#0f0f15] p-6 shadow-2xl shadow-black/60"
      >
        <div className="flex items-start justify-between gap-3">
          <div>
            <h2 className="flex items-center gap-2 text-base font-semibold tracking-tight">
              <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-emerald-500/15 text-emerald-300">
                <Upload className="h-4 w-4" />
              </span>
              Upload document to a lead
            </h2>
            <p className="mt-1.5 text-xs leading-relaxed text-zinc-500">
              Pick the lead, then pick a file from your PC. PDF, TXT, MD, CSV or JSON, max 10 MB.
              Requirements are extracted automatically.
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

        {leads.length === 0 ? (
          <p className="rounded-xl border border-amber-500/30 bg-amber-500/10 px-3.5 py-2.5 text-xs text-amber-200">
            No leads yet — create a lead first, then upload its documents here.
          </p>
        ) : (
          <>
            <label className="block">
              <span className="mb-1.5 block text-[11px] font-medium text-zinc-400">Lead</span>
              <select
                value={leadId}
                onChange={(event) => setLeadId(event.target.value)}
                className="w-full rounded-lg border border-white/[0.1] bg-white/[0.03] px-3 py-2 text-sm text-zinc-100 outline-none transition focus:border-emerald-400/70"
              >
                {leads.map((lead) => (
                  <option key={lead.id} value={lead.id} className="bg-zinc-900">
                    {lead.company_name} — {lead.contact_name}
                  </option>
                ))}
              </select>
            </label>

            <label className="block">
              <span className="mb-1.5 block text-[11px] font-medium text-zinc-400">Document file</span>
              <div className="rounded-xl border border-dashed border-white/[0.12] bg-white/[0.02] p-3 transition hover:border-emerald-400/40">
                <input
                  type="file"
                  accept=".pdf,.txt,.md,.csv,.json"
                  onChange={(event) => {
                    setFile(event.target.files?.[0] ?? null);
                    setError(null);
                  }}
                  className="block w-full text-xs text-zinc-300 file:mr-3 file:cursor-pointer file:rounded-lg file:border-0 file:bg-white/[0.08] file:px-3 file:py-1.5 file:text-xs file:font-medium file:text-zinc-100 hover:file:bg-white/[0.14]"
                />
              </div>
              {file && (
                <p className="mt-1.5 flex items-center gap-1.5 text-[11px] text-zinc-500">
                  <FileUp className="h-3 w-3 text-emerald-400" />
                  Selected: <span className="text-zinc-300">{file.name}</span> ({formatSize(file.size)})
                </p>
              )}
            </label>
          </>
        )}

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
            disabled={busy || !file || !leadId || leads.length === 0}
            className="inline-flex items-center justify-center gap-2 rounded-lg bg-emerald-600 px-4 py-2 text-sm font-medium text-white shadow-lg shadow-emerald-950/40 transition hover:bg-emerald-500 disabled:opacity-50"
          >
            {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Upload className="h-4 w-4" />}
            {busy ? "Uploading…" : "Upload & process document"}
          </button>
        </div>
      </form>
    </div>
  );
}
