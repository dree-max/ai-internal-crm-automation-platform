"use client";

import { useState } from "react";
import { Loader2, Upload, X } from "lucide-react";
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
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4">
      <form
        onSubmit={submit}
        className="w-full max-w-md space-y-3 rounded-xl border border-zinc-800 bg-zinc-900 p-5"
      >
        <div className="flex items-center justify-between">
          <h2 className="flex items-center gap-2 text-sm font-semibold">
            <Upload className="h-4 w-4 text-emerald-400" /> Upload document to a lead
          </h2>
          <button type="button" onClick={onClose} className="text-zinc-400 hover:text-zinc-200">
            <X className="h-4 w-4" />
          </button>
        </div>

        <p className="text-xs leading-relaxed text-zinc-400">
          Pick the lead, then pick a file from your PC — for example from{" "}
          <span className="text-zinc-200">C:\Users\dylan\Downloads</span>. PDF, TXT, MD, CSV or JSON,
          max 10 MB. Requirements are extracted automatically.
        </p>

        {leads.length === 0 ? (
          <p className="rounded-lg border border-amber-500/40 bg-amber-500/10 px-3 py-2 text-xs text-amber-200">
            No leads yet — create a lead first, then upload its documents here.
          </p>
        ) : (
          <>
            <div className="space-y-1.5">
              <label className="text-[11px] font-medium text-zinc-400">Lead</label>
              <select
                value={leadId}
                onChange={(event) => setLeadId(event.target.value)}
                className="w-full rounded-lg border border-zinc-700 bg-zinc-950 px-3 py-2 text-sm outline-none focus:border-indigo-500"
              >
                {leads.map((lead) => (
                  <option key={lead.id} value={lead.id}>
                    {lead.company_name} — {lead.contact_name}
                  </option>
                ))}
              </select>
            </div>

            <div className="space-y-1.5">
              <label className="text-[11px] font-medium text-zinc-400">Document file</label>
              <input
                type="file"
                accept=".pdf,.txt,.md,.csv,.json"
                onChange={(event) => {
                  setFile(event.target.files?.[0] ?? null);
                  setError(null);
                }}
                className="block w-full rounded-lg border border-zinc-700 bg-zinc-950 px-3 py-2 text-xs text-zinc-300 outline-none file:mr-3 file:rounded-md file:border-0 file:bg-zinc-800 file:px-3 file:py-1.5 file:text-xs file:text-zinc-100 hover:file:bg-zinc-700"
              />
              {file && (
                <p className="text-[11px] text-zinc-500">
                  Selected: <span className="text-zinc-300">{file.name}</span> ({formatSize(file.size)})
                </p>
              )}
            </div>
          </>
        )}

        {error && (
          <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-xs text-rose-200">
            {error}
          </div>
        )}

        <button
          type="submit"
          disabled={busy || !file || !leadId || leads.length === 0}
          className="flex w-full items-center justify-center gap-2 rounded-lg bg-emerald-600 py-2 text-sm font-medium text-white hover:bg-emerald-500 disabled:opacity-60"
        >
          {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Upload className="h-4 w-4" />}
          {busy ? "Uploading…" : "Upload & process document"}
        </button>
      </form>
    </div>
  );
}
