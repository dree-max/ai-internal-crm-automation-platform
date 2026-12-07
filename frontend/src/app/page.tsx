"use client";

import { useCallback, useEffect, useState } from "react";
import {
  Activity as ActivityIcon,
  Bot,
  FileText,
  Mail,
  Plus,
  Send,
  Upload,
  Workflow,
  X,
} from "lucide-react";
import {
  Activity,
  DashboardStats,
  DocumentItem,
  FollowUp,
  Lead,
  Proposal,
  WorkflowRun,
  api,
} from "@/lib/api";

const STAGES = [
  { key: "new_lead", label: "New Lead" },
  { key: "qualified", label: "Qualified" },
  { key: "doc_review", label: "Doc Review" },
  { key: "proposal_draft", label: "Proposal Draft" },
  { key: "proposal_sent", label: "Proposal Sent" },
  { key: "won", label: "Won" },
];

export default function HomePage() {
  const [stats, setStats] = useState<DashboardStats | null>(null);
  const [leads, setLeads] = useState<Lead[]>([]);
  const [runs, setRuns] = useState<WorkflowRun[]>([]);
  const [selectedLead, setSelectedLead] = useState<Lead | null>(null);
  const [activities, setActivities] = useState<Activity[]>([]);
  const [docs, setDocs] = useState<DocumentItem[]>([]);
  const [proposals, setProposals] = useState<Proposal[]>([]);
  const [followUps, setFollowUps] = useState<FollowUp[]>([]);
  const [showNewLead, setShowNewLead] = useState(false);
  const [noteText, setNoteText] = useState("");
  const [error, setError] = useState<string | null>(null);

  const [newLeadForm, setNewLeadForm] = useState({
    company_name: "",
    contact_name: "",
    contact_email: "",
    estimated_value: "12000",
    source: "inbound",
    notes: "",
  });

  const refreshAll = useCallback(async () => {
    try {
      const [s, l, r] = await Promise.all([api.getDashboard(), api.listLeads(), api.listWorkflowRuns()]);
      setStats(s);
      setLeads(l);
      setRuns(r);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Backend API unreachable at localhost:8000");
    }
  }, []);

  const loadLeadDetails = useCallback(async (lead: Lead) => {
    setSelectedLead(lead);
    const [acts, d, p, f] = await Promise.all([
      api.listActivities(lead.id),
      api.listDocuments(lead.id),
      api.listProposals(lead.id),
      api.listFollowUps(lead.id),
    ]);
    setActivities(acts);
    setDocs(d);
    setProposals(p);
    setFollowUps(f);
  }, []);

  useEffect(() => {
    void refreshAll();
  }, [refreshAll]);

  async function handleCreateLead(e: React.FormEvent) {
    e.preventDefault();
    const created = await api.createLead({
      ...newLeadForm,
      estimated_value: Number(newLeadForm.estimated_value) || 0,
    });
    setShowNewLead(false);
    setNewLeadForm({
      company_name: "",
      contact_name: "",
      contact_email: "",
      estimated_value: "12000",
      source: "inbound",
      notes: "",
    });
    await refreshAll();
    await loadLeadDetails(created);
  }

  async function handleStageMove(leadId: number, stage: string) {
    const updated = await api.updateLead(leadId, { stage });
    await refreshAll();
    if (selectedLead?.id === leadId) {
      await loadLeadDetails(updated);
    }
  }

  async function handleFileUpload(e: React.ChangeEvent<HTMLInputElement>) {
    if (!selectedLead || !e.target.files?.[0]) return;
    await api.uploadDocument(selectedLead.id, e.target.files[0]);
    await refreshAll();
    await loadLeadDetails(selectedLead);
  }

  async function handleGenerateProposal() {
    if (!selectedLead) return;
    await api.generateProposal(selectedLead.id);
    await refreshAll();
    await loadLeadDetails(selectedLead);
  }

  async function handleSendProposal(proposalId: number) {
    if (!selectedLead) return;
    await api.sendProposal(proposalId);
    await refreshAll();
    const refreshed = await api.listLeads();
    const match = refreshed.find((l) => l.id === selectedLead.id);
    if (match) await loadLeadDetails(match);
  }

  async function handleAddNote(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedLead || !noteText.trim()) return;
    await api.addActivity(selectedLead.id, noteText.trim());
    setNoteText("");
    await loadLeadDetails(selectedLead);
  }

  return (
    <div className="min-h-screen bg-zinc-950 text-zinc-100">
      <header className="border-b border-zinc-800 px-6 py-4 flex items-center justify-between">
        <div>
          <h1 className="text-lg font-semibold tracking-tight">AI Internal CRM & Automation Platform</h1>
          <p className="text-xs text-zinc-400">
            Kanban pipeline, AI document extraction, proposal drafting & event-driven follow-ups
          </p>
        </div>
        <button
          onClick={() => setShowNewLead(true)}
          className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-3.5 py-2 text-sm font-medium text-white hover:bg-indigo-500"
        >
          <Plus className="h-4 w-4" /> New Lead
        </button>
      </header>

      {error && (
        <div className="mx-6 mt-4 rounded-lg border border-amber-500/40 bg-amber-500/10 px-4 py-2 text-sm text-amber-200">
          {error}
        </div>
      )}

      {/* Admin Metrics Bar */}
      <section className="grid grid-cols-2 md:grid-cols-6 gap-3 px-6 py-4">
        {[
          { label: "Total Leads", value: stats?.total_leads ?? 0 },
          { label: "Pipeline Value", value: `$${(stats?.pipeline_value ?? 0).toLocaleString()}` },
          { label: "Docs Processed", value: stats?.documents_processed ?? 0 },
          { label: "Proposals", value: stats?.proposals_drafted ?? 0 },
          { label: "Active Follow-Ups", value: stats?.scheduled_follow_ups ?? 0 },
          { label: "Workflow Runs", value: stats?.workflow_runs ?? 0 },
        ].map((item) => (
          <div key={item.label} className="rounded-xl border border-zinc-800 bg-zinc-900/60 p-3">
            <div className="text-xs text-zinc-400">{item.label}</div>
            <div className="mt-1 text-xl font-semibold">{item.value}</div>
          </div>
        ))}
      </section>

      {/* Kanban Pipeline Board */}
      <main className="px-6 pb-8">
        <div className="grid grid-cols-1 md:grid-cols-3 lg:grid-cols-6 gap-3">
          {STAGES.map((stage) => {
            const stageLeads = leads.filter((l) => l.stage === stage.key);
            return (
              <div key={stage.key} className="rounded-xl border border-zinc-800 bg-zinc-900/40 p-3 min-h-[340px]">
                <div className="mb-3 flex items-center justify-between">
                  <span className="text-xs font-semibold uppercase tracking-wider text-zinc-300">
                    {stage.label}
                  </span>
                  <span className="rounded-full bg-zinc-800 px-2 py-0.5 text-xs text-zinc-400">
                    {stageLeads.length}
                  </span>
                </div>
                <div className="space-y-2">
                  {stageLeads.map((lead) => (
                    <div
                      key={lead.id}
                      onClick={() => void loadLeadDetails(lead)}
                      className="cursor-pointer rounded-lg border border-zinc-800 bg-zinc-900 p-3 hover:border-indigo-500/60 transition"
                    >
                      <div className="font-medium text-sm">{lead.company_name}</div>
                      <div className="text-xs text-zinc-400">{lead.contact_name}</div>
                      <div className="mt-2 flex items-center justify-between text-xs">
                        <span className="text-emerald-400 font-medium">
                          ${Number(lead.estimated_value).toLocaleString()}
                        </span>
                        <select
                          value={lead.stage}
                          onClick={(e) => e.stopPropagation()}
                          onChange={(e) => void handleStageMove(lead.id, e.target.value)}
                          className="rounded bg-zinc-800 px-1.5 py-0.5 text-[11px] text-zinc-300"
                        >
                          {STAGES.map((s) => (
                            <option key={s.key} value={s.key}>
                              {s.label}
                            </option>
                          ))}
                        </select>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            );
          })}
        </div>

        {/* Recent Workflow Audit Log */}
        <section className="mt-6 rounded-xl border border-zinc-800 bg-zinc-900/40 p-4">
          <div className="mb-3 flex items-center gap-2 text-sm font-semibold">
            <Workflow className="h-4 w-4 text-indigo-400" />
            Recent Event-Driven Workflow Runs
          </div>
          {runs.length === 0 ? (
            <p className="text-xs text-zinc-500">
              No workflow runs yet. Upload a document or move a lead to &ldquo;Proposal Sent&rdquo; to trigger automations.
            </p>
          ) : (
            <div className="space-y-1.5 text-xs">
              {runs.slice(0, 8).map((r) => (
                <div key={r.id} className="flex items-center justify-between rounded bg-zinc-900 px-3 py-2">
                  <span>
                    <code className="text-indigo-300">{r.event_name}</code> → <strong>{r.workflow_name}</strong>
                    {r.lead_id ? ` (Lead #${r.lead_id})` : ""}
                  </span>
                  <span className="rounded bg-emerald-500/15 px-2 py-0.5 text-emerald-300">{r.status}</span>
                </div>
              ))}
            </div>
          )}
        </section>
      </main>

      {/* New Lead Modal */}
      {showNewLead && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4">
          <form
            onSubmit={(e) => void handleCreateLead(e)}
            className="w-full max-w-md rounded-xl border border-zinc-800 bg-zinc-900 p-5 space-y-3"
          >
            <div className="flex items-center justify-between">
              <h2 className="font-semibold">Create New Lead</h2>
              <button type="button" onClick={() => setShowNewLead(false)}>
                <X className="h-4 w-4 text-zinc-400" />
              </button>
            </div>
            <input
              required
              placeholder="Company name"
              value={newLeadForm.company_name}
              onChange={(e) => setNewLeadForm({ ...newLeadForm, company_name: e.target.value })}
              className="w-full rounded-lg border border-zinc-700 bg-zinc-950 px-3 py-2 text-sm"
            />
            <input
              required
              placeholder="Contact name"
              value={newLeadForm.contact_name}
              onChange={(e) => setNewLeadForm({ ...newLeadForm, contact_name: e.target.value })}
              className="w-full rounded-lg border border-zinc-700 bg-zinc-950 px-3 py-2 text-sm"
            />
            <input
              required
              type="email"
              placeholder="Contact email"
              value={newLeadForm.contact_email}
              onChange={(e) => setNewLeadForm({ ...newLeadForm, contact_email: e.target.value })}
              className="w-full rounded-lg border border-zinc-700 bg-zinc-950 px-3 py-2 text-sm"
            />
            <input
              type="number"
              placeholder="Estimated value ($)"
              value={newLeadForm.estimated_value}
              onChange={(e) => setNewLeadForm({ ...newLeadForm, estimated_value: e.target.value })}
              className="w-full rounded-lg border border-zinc-700 bg-zinc-950 px-3 py-2 text-sm"
            />
            <textarea
              placeholder="Initial notes..."
              value={newLeadForm.notes}
              onChange={(e) => setNewLeadForm({ ...newLeadForm, notes: e.target.value })}
              className="w-full rounded-lg border border-zinc-700 bg-zinc-950 px-3 py-2 text-sm"
              rows={3}
            />
            <button
              type="submit"
              className="w-full rounded-lg bg-indigo-600 py-2 text-sm font-medium text-white hover:bg-indigo-500"
            >
              Save Lead
            </button>
          </form>
        </div>
      )}

      {/* Lead Detail Drawer */}
      {selectedLead && (
        <div className="fixed inset-y-0 right-0 z-40 w-full max-w-2xl overflow-y-auto border-l border-zinc-800 bg-zinc-950 p-6 shadow-2xl">
          <div className="flex items-start justify-between border-b border-zinc-800 pb-4">
            <div>
              <h2 className="text-lg font-semibold">{selectedLead.company_name}</h2>
              <p className="text-xs text-zinc-400">
                {selectedLead.contact_name} · {selectedLead.contact_email} · $
                {Number(selectedLead.estimated_value).toLocaleString()}
              </p>
            </div>
            <button onClick={() => setSelectedLead(null)}>
              <X className="h-5 w-5 text-zinc-400" />
            </button>
          </div>

          {/* Documents & AI Extraction */}
          <div className="mt-5">
            <div className="flex items-center justify-between mb-2">
              <h3 className="flex items-center gap-2 text-sm font-semibold">
                <Bot className="h-4 w-4 text-indigo-400" /> AI Document Processing
              </h3>
              <label className="cursor-pointer inline-flex items-center gap-1.5 rounded-lg border border-zinc-700 bg-zinc-900 px-3 py-1.5 text-xs hover:bg-zinc-800">
                <Upload className="h-3.5 w-3.5" /> Upload PDF / TXT
                <input type="file" className="hidden" onChange={(e) => void handleFileUpload(e)} />
              </label>
            </div>
            <div className="space-y-2">
              {docs.map((d) => (
                <div key={d.id} className="rounded-lg border border-zinc-800 bg-zinc-900 p-3 text-xs space-y-1.5">
                  <div className="flex justify-between font-medium">
                    <span>{d.filename}</span>
                    <span className="text-emerald-400">{d.status}</span>
                  </div>
                  <p className="text-zinc-300">{d.extracted_data.summary}</p>
                  {d.missing_details.length > 0 && (
                    <div className="text-amber-300">
                      Missing details: {d.missing_details.join(" · ")}
                    </div>
                  )}
                </div>
              ))}
            </div>
          </div>

          {/* Proposals */}
          <div className="mt-6">
            <div className="flex items-center justify-between mb-2">
              <h3 className="flex items-center gap-2 text-sm font-semibold">
                <FileText className="h-4 w-4 text-indigo-400" /> Proposals
              </h3>
              <button
                onClick={() => void handleGenerateProposal()}
                className="rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-medium hover:bg-indigo-500"
              >
                Generate AI Draft
              </button>
            </div>
            <div className="space-y-3">
              {proposals.map((p) => (
                <div key={p.id} className="rounded-lg border border-zinc-800 bg-zinc-900 p-3 text-xs space-y-2">
                  <div className="flex items-center justify-between">
                    <span className="font-semibold">{p.title}</span>
                    <div className="flex items-center gap-2">
                      <span className="rounded bg-zinc-800 px-2 py-0.5">{p.status}</span>
                      {p.status !== "sent" && (
                        <button
                          onClick={() => void handleSendProposal(p.id)}
                          className="inline-flex items-center gap-1 rounded bg-emerald-600 px-2.5 py-1 text-white hover:bg-emerald-500"
                        >
                          <Send className="h-3 w-3" /> Send
                        </button>
                      )}
                    </div>
                  </div>
                  <pre className="whitespace-pre-wrap rounded bg-zinc-950 p-2.5 text-[11px] text-zinc-300 max-h-56 overflow-y-auto">
                    {p.content_markdown}
                  </pre>
                </div>
              ))}
            </div>
          </div>

          {/* Follow-Ups */}
          <div className="mt-6">
            <div className="flex items-center justify-between mb-2">
              <h3 className="flex items-center gap-2 text-sm font-semibold">
                <Mail className="h-4 w-4 text-indigo-400" /> Automated Follow-Ups
              </h3>
              {followUps.some((f) => f.status === "scheduled") && (
                <button
                  onClick={() =>
                    void api.simulateReply(selectedLead.id).then(() => loadLeadDetails(selectedLead))
                  }
                  className="rounded border border-zinc-700 px-2.5 py-1 text-xs hover:bg-zinc-800"
                >
                  Simulate Client Reply
                </button>
              )}
            </div>
            <div className="space-y-1.5 text-xs">
              {followUps.map((f) => (
                <div key={f.id} className="flex items-center justify-between rounded bg-zinc-900 px-3 py-2">
                  <span>
                    Step {f.step_number}: {f.subject}
                  </span>
                  <span className="text-zinc-400">{f.status}</span>
                </div>
              ))}
            </div>
          </div>

          {/* Activity History */}
          <div className="mt-6">
            <h3 className="flex items-center gap-2 text-sm font-semibold mb-2">
              <ActivityIcon className="h-4 w-4 text-indigo-400" /> Activity History
            </h3>
            <form onSubmit={(e) => void handleAddNote(e)} className="flex gap-2 mb-3">
              <input
                value={noteText}
                onChange={(e) => setNoteText(e.target.value)}
                placeholder="Add a note..."
                className="flex-1 rounded-lg border border-zinc-700 bg-zinc-900 px-3 py-1.5 text-xs"
              />
              <button type="submit" className="rounded-lg bg-zinc-800 px-3 py-1.5 text-xs hover:bg-zinc-700">
                Add
              </button>
            </form>
            <div className="space-y-1.5 text-xs">
              {activities.map((a) => (
                <div key={a.id} className="rounded bg-zinc-900 px-3 py-2 text-zinc-300">
                  <span className="text-zinc-500 mr-2">[{a.kind}]</span>
                  {a.summary}
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
