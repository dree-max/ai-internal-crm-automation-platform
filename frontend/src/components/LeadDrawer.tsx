"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  Activity as ActivityIcon,
  AlertTriangle,
  BadgeCheck,
  Bot,
  CheckCircle2,
  Clock,
  Download,
  FileText,
  Loader2,
  Mail,
  Receipt,
  RefreshCw,
  Send,
  Sparkles,
  Trash2,
  Upload,
  X,
} from "lucide-react";
import {
  ApiError,
  api,
  type Activity,
  type DocumentItem,
  type FollowUp,
  type Invoice,
  type Lead,
  type Proposal,
  type User,
} from "@/lib/api";
import { fmtCurrency, fmtDateTime as fmt, initials } from "@/lib/format";
import { STAGES } from "@/lib/stages";

interface Props {
  lead: Lead;
  user: User;
  onClose: () => void;
  onLeadChanged: () => void;
  onSessionError: (error: unknown) => void;
}

type TabKey = "documents" | "proposals" | "followups" | "invoices" | "activity";

function defaultTabFor(stage: string): TabKey {
  if (stage === "won") return "invoices";
  if (["proposal_draft", "proposal_sent", "won"].includes(stage)) return "proposals";
  return "documents";
}

function Badge({
  tone,
  children,
}: {
  tone: "green" | "amber" | "red" | "zinc" | "indigo";
  children: React.ReactNode;
}) {
  const tones: Record<string, string> = {
    green: "bg-emerald-500/15 text-emerald-300 ring-1 ring-inset ring-emerald-400/20",
    amber: "bg-amber-500/15 text-amber-300 ring-1 ring-inset ring-amber-400/20",
    red: "bg-rose-500/15 text-rose-300 ring-1 ring-inset ring-rose-400/20",
    indigo: "bg-indigo-500/15 text-indigo-300 ring-1 ring-inset ring-indigo-400/20",
    zinc: "bg-white/[0.06] text-zinc-300 ring-1 ring-inset ring-white/10",
  };
  return (
    <span className={`inline-flex items-center rounded-full px-2 py-0.5 text-[10px] font-medium ${tones[tone]}`}>
      {children}
    </span>
  );
}

export default function LeadDrawer({ lead, user, onClose, onLeadChanged, onSessionError }: Props) {
  const [activities, setActivities] = useState<Activity[]>([]);
  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [proposals, setProposals] = useState<Proposal[]>([]);
  const [followUps, setFollowUps] = useState<FollowUp[]>([]);
  const [invoices, setInvoices] = useState<Invoice[]>([]);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busyAction, setBusyAction] = useState<string | null>(null);
  const [note, setNote] = useState("");
  const [instructions, setInstructions] = useState("");
  const [selectedProposalId, setSelectedProposalId] = useState<number | null>(null);
  const [draftContent, setDraftContent] = useState("");
  const [draftTitle, setDraftTitle] = useState("");
  const [activeTab, setActiveTab] = useState<TabKey>(() => defaultTabFor(lead.stage));
  const lastLeadIdRef = useRef<number | null>(null);

  const isAdmin = user.role === "admin";
  const isDocumentStage = ["new_lead", "qualified", "doc_review"].includes(lead.stage);
  const isProposalStage = ["proposal_draft", "proposal_sent", "won"].includes(lead.stage);

  const handleError = useCallback(
    (err: unknown) => {
      if (err instanceof ApiError && err.status === 401) {
        onSessionError(err);
        return;
      }
      setError(err instanceof ApiError ? err.message : "Action failed.");
    },
    [onSessionError],
  );

  const refresh = useCallback(async () => {
    try {
      const [acts, docs, props, fus, invs] = await Promise.all([
        api.listActivities(lead.id),
        api.listDocuments(lead.id),
        api.listProposals(lead.id),
        api.listFollowUps(lead.id),
        api.listInvoices(lead.id),
      ]);
      setActivities(acts);
      setDocuments(docs);
      setProposals(props);
      setFollowUps(fus);
      setInvoices(invs);
      setError(null);
    } catch (err) {
      handleError(err);
    } finally {
      setLoading(false);
    }
  }, [lead.id, handleError]);

  // Only reset per-lead UI state when a different lead is opened; keeping this
  // separate from refresh() means a parent re-render (which may recreate the
  // refresh callback) never clears the proposal the user is currently editing.
  useEffect(() => {
    setLoading(true);
    setSelectedProposalId(null);
  }, [lead.id]);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  // Stage-aware landing: when a different lead is opened, jump to the tab that
  // matches its pipeline stage (documents -> proposals -> invoices).
  useEffect(() => {
    if (lastLeadIdRef.current === lead.id) return;
    lastLeadIdRef.current = lead.id;
    setActiveTab(defaultTabFor(lead.stage));
  }, [lead.id, lead.stage]);

  // A "won" lead with no invoices yet should land on its proposals instead.
  useEffect(() => {
    if (!loading && activeTab === "invoices" && invoices.length === 0) {
      setActiveTab("proposals");
    }
  }, [loading, activeTab, invoices.length]);

  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") onClose();
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [onClose]);

  const selectedProposal = useMemo(
    () => proposals.find((proposal) => proposal.id === selectedProposalId) ?? null,
    [proposals, selectedProposalId],
  );

  function openProposal(proposal: Proposal) {
    setSelectedProposalId(proposal.id);
    setDraftContent(proposal.content_markdown);
    setDraftTitle(proposal.title);
  }

  async function run(key: string, action: () => Promise<void>) {
    setBusyAction(key);
    setError(null);
    try {
      await action();
    } catch (err) {
      handleError(err);
    } finally {
      setBusyAction(null);
    }
  }

  const dirty = selectedProposal
    ? draftContent !== selectedProposal.content_markdown || draftTitle !== selectedProposal.title
    : false;

  const tabs: Array<{ key: TabKey; label: string; icon: typeof Bot; count: number; show: boolean }> = [
    { key: "documents", label: "Documents", icon: Bot, count: documents.length, show: true },
    { key: "proposals", label: "Proposals", icon: FileText, count: proposals.length, show: true },
    { key: "followups", label: "Follow-ups", icon: Mail, count: followUps.length, show: true },
    { key: "invoices", label: "Invoices", icon: Receipt, count: invoices.length, show: invoices.length > 0 },
    { key: "activity", label: "Activity", icon: ActivityIcon, count: activities.length, show: true },
  ];

  return (
    <>
      <div
        className="fixed inset-0 z-30 animate-fade-in bg-black/60 backdrop-blur-sm"
        onClick={onClose}
        aria-hidden="true"
      />

      <aside
        aria-label={`Lead record: ${lead.company_name}`}
        className="fixed inset-y-0 right-0 z-40 flex w-full max-w-2xl animate-slide-in-right flex-col border-l border-white/[0.08] bg-[#0c0c11] shadow-2xl shadow-black/60"
      >
        <header className="border-b border-white/[0.06] px-5 pt-4">
          <div className="flex items-start justify-between gap-3">
            <div className="min-w-0">
              <div className="flex items-center gap-2.5">
                <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-indigo-500/15 text-[11px] font-semibold text-indigo-300">
                  {initials(lead.company_name)}
                </span>
                <h2 className="truncate text-base font-semibold tracking-tight">{lead.company_name}</h2>
              </div>
              <p className="mt-1.5 truncate text-xs text-zinc-400">
                {lead.contact_name} · {lead.contact_email} ·{" "}
                <span className="font-medium tabular-nums text-emerald-400">
                  {fmtCurrency(lead.estimated_value)}
                </span>
              </p>
              <div className="mt-2.5 flex flex-wrap items-center gap-2">
                <select
                  aria-label="Lead stage"
                  value={lead.stage}
                  onChange={(event) => {
                    const nextStage = event.target.value;
                    void run("stage", async () => {
                      await api.updateLead(lead.id, { stage: nextStage });
                      await refresh();
                      if (nextStage === "won") setActiveTab("invoices");
                      onLeadChanged();
                    });
                  }}
                  className="cursor-pointer rounded-lg border border-white/[0.1] bg-white/[0.04] px-2.5 py-1 text-[11px] text-zinc-200 transition hover:border-white/20"
                >
                  {STAGES.map((stage) => (
                    <option key={stage.key} value={stage.key} className="bg-zinc-900">
                      {stage.label}
                    </option>
                  ))}
                </select>
                <span className="text-[11px] text-zinc-500">Owner: {lead.owner}</span>
                {isDocumentStage && activeTab === "documents" && <Badge tone="indigo">Current stage</Badge>}
                {isProposalStage && activeTab === "proposals" && <Badge tone="indigo">Current stage</Badge>}
              </div>
            </div>
            <div className="flex shrink-0 items-center gap-1">
              <button
                onClick={() => void refresh()}
                className="rounded-lg p-1.5 text-zinc-400 transition hover:bg-white/[0.06] hover:text-zinc-100"
                title="Refresh"
                aria-label="Refresh lead record"
              >
                <RefreshCw className="h-4 w-4" />
              </button>
              <button
                onClick={onClose}
                className="rounded-lg p-1.5 text-zinc-400 transition hover:bg-white/[0.06] hover:text-zinc-100"
                title="Close (Esc)"
                aria-label="Close (Esc)"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
          </div>

          <nav className="-mb-px mt-4 flex gap-0.5 overflow-x-auto" aria-label="Lead sections">
            {tabs
              .filter((tab) => tab.show)
              .map((tab) => {
                const Icon = tab.icon;
                const active = activeTab === tab.key;
                return (
                  <button
                    key={tab.key}
                    onClick={() => setActiveTab(tab.key)}
                    className={`inline-flex shrink-0 items-center gap-1.5 border-b-2 px-3 py-2 text-xs font-medium transition ${
                      active
                        ? "border-indigo-400 text-white"
                        : "border-transparent text-zinc-500 hover:text-zinc-300"
                    }`}
                  >
                    <Icon className="h-3.5 w-3.5" />
                    {tab.label}
                    <span
                      className={`rounded-full px-1.5 py-px text-[10px] tabular-nums ${
                        active ? "bg-indigo-500/20 text-indigo-200" : "bg-white/[0.06] text-zinc-500"
                      }`}
                    >
                      {tab.count}
                    </span>
                  </button>
                );
              })}
          </nav>
        </header>

        <div className="flex-1 overflow-y-auto px-5 py-4">
          {error && (
            <div className="mb-4 flex items-start gap-2 rounded-xl border border-rose-500/30 bg-rose-500/10 px-3.5 py-2.5 text-xs text-rose-200">
              <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          {loading ? (
            <div className="flex items-center gap-2 py-8 text-xs text-zinc-500">
              <Loader2 className="h-3.5 w-3.5 animate-spin" /> Loading lead record…
            </div>
          ) : (
            <div key={activeTab} className="animate-fade-in">
              {/* ---------------------------------------------------- documents */}
              {activeTab === "documents" && (
                <section>
                  <div className="mb-3 flex flex-wrap items-start justify-between gap-3">
                    <div>
                      <h3 className="flex items-center gap-2 text-sm font-semibold">
                        <Bot className="h-4 w-4 text-indigo-400" /> AI document processing
                      </h3>
                      <p className="mt-1 text-[11px] leading-relaxed text-zinc-500">
                        Attach a brief or RFP from your PC — PDF, TXT, MD, CSV or JSON (max 10 MB).
                        Extraction runs automatically.
                      </p>
                    </div>
                    <label className="inline-flex shrink-0 cursor-pointer items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white shadow-lg shadow-indigo-950/40 transition hover:bg-indigo-500">
                      {busyAction === "upload" ? (
                        <Loader2 className="h-3.5 w-3.5 animate-spin" />
                      ) : (
                        <Upload className="h-3.5 w-3.5" />
                      )}
                      Upload PDF / TXT
                      <input
                        type="file"
                        className="hidden"
                        accept=".pdf,.txt,.md,.csv,.json"
                        onChange={(event) => {
                          const file = event.target.files?.[0];
                          event.target.value = "";
                          if (!file) return;
                          void run("upload", async () => {
                            await api.uploadDocument(lead.id, file);
                            await refresh();
                          });
                        }}
                      />
                    </label>
                  </div>

                  <div className="space-y-2.5">
                    {documents.length === 0 && (
                      <p className="rounded-xl border border-dashed border-white/[0.1] px-3 py-7 text-center text-[11px] text-zinc-500">
                        Upload a brief, RFP or discovery notes to extract requirements.
                      </p>
                    )}

                    {documents.map((document) => (
                      <div
                        key={document.id}
                        className="rounded-xl border border-white/[0.07] bg-white/[0.025] p-3.5 text-xs"
                      >
                        <div className="flex items-start justify-between gap-2">
                          <div className="min-w-0">
                            <div className="truncate text-[13px] font-medium">{document.filename}</div>
                            <div className="mt-0.5 text-[10px] text-zinc-500">
                              {document.page_count || "?"} page(s) · {fmt(document.created_at)}
                            </div>
                          </div>
                          <div className="flex shrink-0 items-center gap-1.5">
                            <Badge
                              tone={
                                document.status === "processed"
                                  ? "green"
                                  : document.status === "failed"
                                    ? "red"
                                    : "amber"
                              }
                            >
                              <span>{document.status.charAt(0).toUpperCase() + document.status.slice(1)}</span>
                            </Badge>
                            <button
                              title="Re-run extraction"
                              onClick={() =>
                                void run(`reprocess-${document.id}`, async () => {
                                  await api.reprocessDocument(document.id);
                                  await refresh();
                                })
                              }
                              className="rounded p-1 text-zinc-500 transition hover:bg-white/[0.06] hover:text-indigo-300"
                            >
                              <RefreshCw className="h-3.5 w-3.5" />
                            </button>
                            <button
                              title="Delete document"
                              onClick={() =>
                                void run(`delete-doc-${document.id}`, async () => {
                                  await api.deleteDocument(document.id);
                                  await refresh();
                                })
                              }
                              className="rounded p-1 text-zinc-500 transition hover:bg-white/[0.06] hover:text-rose-300"
                            >
                              <Trash2 className="h-3.5 w-3.5" />
                            </button>
                          </div>
                        </div>

                        {document.error_message && (
                          <p className="mt-2 rounded-lg bg-rose-500/10 px-2.5 py-1.5 text-[11px] text-rose-200">
                            {document.error_message}
                          </p>
                        )}

                        {document.status === "processed" && (
                          <div className="mt-2.5 space-y-1.5 rounded-lg bg-white/[0.025] px-3 py-2.5 text-[11px] leading-relaxed text-zinc-300">
                            <p>{document.extracted_data.summary}</p>
                            {!!document.extracted_data.client_goals?.length && (
                              <p>
                                <span className="text-zinc-500">Goals:</span>{" "}
                                {document.extracted_data.client_goals.join(" · ")}
                              </p>
                            )}
                            {!!document.extracted_data.deliverables?.length && (
                              <p>
                                <span className="text-zinc-500">Deliverables:</span>{" "}
                                {document.extracted_data.deliverables.join(" · ")}
                              </p>
                            )}
                            {!!document.missing_details.length && (
                              <p className="text-amber-300">
                                Missing: {document.missing_details.join(" · ")}
                              </p>
                            )}
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                </section>
              )}

              {/* ---------------------------------------------------- proposals */}
              {activeTab === "proposals" && (
                <section>
                  <div className="mb-3">
                    <h3 className="flex items-center gap-2 text-sm font-semibold">
                      <FileText className="h-4 w-4 text-indigo-400" /> Proposals
                    </h3>
                  </div>

                  <div className="mb-3 flex gap-2">
                    <input
                      value={instructions}
                      onChange={(event) => setInstructions(event.target.value)}
                      placeholder="Optional drafting instructions…"
                      className="min-w-0 flex-1 rounded-lg border border-white/[0.09] bg-white/[0.03] px-3 py-2 text-xs outline-none transition placeholder:text-zinc-600 focus:border-indigo-400/70"
                    />
                    <button
                      onClick={() =>
                        void run("generate", async () => {
                          const created = await api.generateProposal(lead.id, instructions);
                          setInstructions("");
                          await refresh();
                          openProposal(created);
                          onLeadChanged();
                        })
                      }
                      disabled={busyAction === "generate"}
                      className="inline-flex shrink-0 items-center gap-1.5 rounded-lg bg-indigo-600 px-3.5 py-2 text-xs font-medium text-white shadow-lg shadow-indigo-950/40 transition hover:bg-indigo-500 disabled:opacity-60"
                    >
                      {busyAction === "generate" ? (
                        <Loader2 className="h-3.5 w-3.5 animate-spin" />
                      ) : (
                        <Sparkles className="h-3.5 w-3.5" />
                      )}
                      Generate draft
                    </button>
                  </div>

                  <div className="space-y-2.5">
                    {proposals.length === 0 && (
                      <p className="rounded-xl border border-dashed border-white/[0.1] px-3 py-7 text-center text-[11px] text-zinc-500">
                        No proposals yet. Upload a document first for a richer draft.
                      </p>
                    )}

                    {proposals.map((proposal) => (
                      <div
                        key={proposal.id}
                        className={`rounded-xl border p-3.5 text-xs transition ${
                          selectedProposalId === proposal.id
                            ? "border-indigo-400/40 bg-indigo-500/[0.04]"
                            : "border-white/[0.07] bg-white/[0.025]"
                        }`}
                      >
                        <div className="flex items-start justify-between gap-2">
                          <div className="min-w-0">
                            <div className="truncate text-[13px] font-semibold">{proposal.title}</div>
                            <div className="mt-1.5 flex flex-wrap items-center gap-1.5 text-[10px] text-zinc-500">
                              <Badge
                                tone={
                                  proposal.status === "accepted"
                                    ? "green"
                                    : proposal.status === "sent"
                                      ? "indigo"
                                      : proposal.status === "approved"
                                        ? "green"
                                        : "zinc"
                                }
                              >
                                <span>{proposal.status.charAt(0).toUpperCase() + proposal.status.slice(1)}</span>
                              </Badge>
                              <Badge tone={proposal.ai_generated ? "indigo" : "zinc"}>
                                {proposal.ai_generated ? `AI · ${proposal.model_name}` : "Template"}
                              </Badge>
                              <span>v{proposal.version}</span>
                              {proposal.sent_at && <span>sent {fmt(proposal.sent_at)}</span>}
                            </div>
                          </div>
                          <div className="flex shrink-0 flex-col items-end gap-1">
                            <button
                              onClick={() => openProposal(proposal)}
                              className="rounded-lg border border-white/[0.1] px-2.5 py-1 text-[10px] text-zinc-200 transition hover:bg-white/[0.07]"
                            >
                              {selectedProposalId === proposal.id ? "Editing" : "Review / edit"}
                            </button>
                            {proposal.status === "draft" && (
                              <button
                                onClick={() =>
                                  void run(`approve-${proposal.id}`, async () => {
                                    await api.approveProposal(proposal.id);
                                    await refresh();
                                  })
                                }
                                className="inline-flex items-center gap-1 rounded-lg bg-emerald-600/90 px-2.5 py-1 text-[10px] font-medium text-white transition hover:bg-emerald-500"
                              >
                                <BadgeCheck className="h-3 w-3" /> Approve
                              </button>
                            )}
                            {proposal.status === "approved" && (
                              <button
                                disabled={busyAction === `send-${proposal.id}`}
                                onClick={() =>
                                  void run(`send-${proposal.id}`, async () => {
                                    await api.sendProposal(proposal.id);
                                    await refresh();
                                    onLeadChanged();
                                  })
                                }
                                className="inline-flex items-center gap-1 rounded-lg bg-indigo-600 px-2.5 py-1 text-[10px] font-medium text-white transition hover:bg-indigo-500 disabled:opacity-60"
                              >
                                {busyAction === `send-${proposal.id}` ? (
                                  <Loader2 className="h-3 w-3 animate-spin" />
                                ) : (
                                  <Send className="h-3 w-3" />
                                )}
                                Send
                              </button>
                            )}
                          </div>
                        </div>

                        {selectedProposalId === proposal.id && (
                          <div className="mt-3 space-y-2">
                            <input
                              aria-label="Proposal title"
                              value={draftTitle}
                              onChange={(event) => setDraftTitle(event.target.value)}
                              disabled={proposal.status === "sent" || proposal.status === "accepted"}
                              className="w-full rounded-lg border border-white/[0.1] bg-zinc-950/70 px-2.5 py-1.5 text-xs font-medium outline-none transition focus:border-indigo-400/70 disabled:opacity-60"
                            />
                            <textarea
                              aria-label="Proposal content"
                              value={draftContent}
                              onChange={(event) => setDraftContent(event.target.value)}
                              rows={18}
                              disabled={proposal.status === "sent" || proposal.status === "accepted"}
                              className="w-full rounded-lg border border-white/[0.1] bg-zinc-950/70 p-3 font-mono text-[11px] leading-relaxed outline-none transition focus:border-indigo-400/70 disabled:opacity-60"
                            />
                            <div className="flex items-center justify-between gap-2">
                              <span className="text-[10px] text-zinc-500">
                                {proposal.status === "sent" || proposal.status === "accepted"
                                  ? "Sent proposals are locked."
                                  : "Editing an approved proposal resets it to draft."}
                              </span>
                              <button
                                disabled={!dirty || busyAction === `save-${proposal.id}`}
                                onClick={() =>
                                  void run(`save-${proposal.id}`, async () => {
                                    const updated = await api.updateProposal(proposal.id, {
                                      title: draftTitle,
                                      content_markdown: draftContent,
                                    });
                                    await refresh();
                                    setSelectedProposalId(updated.id);
                                    setDraftContent(updated.content_markdown);
                                    setDraftTitle(updated.title);
                                  })
                                }
                                className="shrink-0 rounded-lg bg-zinc-700 px-3 py-1.5 text-[10px] font-medium transition hover:bg-zinc-600 disabled:opacity-40"
                              >
                                {busyAction === `save-${proposal.id}` ? "Saving…" : "Save changes"}
                              </button>
                            </div>
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                </section>
              )}

              {/* ---------------------------------------------------- follow-ups */}
              {activeTab === "followups" && (
                <section>
                  <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                    <h3 className="flex items-center gap-2 text-sm font-semibold">
                      <Mail className="h-4 w-4 text-indigo-400" /> Follow-up sequence
                    </h3>
                    <div className="flex items-center gap-1.5">
                      {isAdmin && (
                        <button
                          onClick={() =>
                            void run("dispatch", async () => {
                              await api.dispatchFollowUps();
                              await refresh();
                              onLeadChanged();
                            })
                          }
                          disabled={busyAction === "dispatch"}
                          className="inline-flex items-center gap-1 rounded-lg border border-white/[0.1] px-2.5 py-1.5 text-[10px] text-zinc-200 transition hover:bg-white/[0.07] disabled:opacity-60"
                        >
                          {busyAction === "dispatch" && <Loader2 className="h-3 w-3 animate-spin" />}
                          Send due now
                        </button>
                      )}
                      {followUps.some((followUp) => followUp.status === "scheduled") && (
                        <button
                          onClick={() =>
                            void run("reply", async () => {
                              await api.simulateReply(lead.id);
                              await refresh();
                            })
                          }
                          className="rounded-lg border border-white/[0.1] px-2.5 py-1.5 text-[10px] text-zinc-200 transition hover:bg-white/[0.07]"
                        >
                          Simulate client reply
                        </button>
                      )}
                    </div>
                  </div>

                  <div className="space-y-2">
                    {followUps.length === 0 && (
                      <p className="rounded-xl border border-dashed border-white/[0.1] px-3 py-7 text-center text-[11px] text-zinc-500">
                        Sequences are created automatically when a proposal is sent.
                      </p>
                    )}
                    {followUps.map((followUp) => (
                      <div
                        key={followUp.id}
                        className="flex items-center justify-between gap-3 rounded-xl border border-white/[0.06] bg-white/[0.025] px-3.5 py-2.5 text-[11px]"
                      >
                        <div className="min-w-0">
                          <div className="truncate text-[12px]">
                            <span className="text-zinc-500">Step {followUp.step_number}</span> ·{" "}
                            {followUp.subject}
                          </div>
                          <div className="mt-0.5 text-[10px] text-zinc-500">
                            <Clock className="mr-1 inline h-2.5 w-2.5" />
                            {followUp.status === "sent"
                              ? `sent ${fmt(followUp.sent_at)}`
                              : `due ${fmt(followUp.scheduled_for)}`}
                            {followUp.attempts > 0 && ` · ${followUp.attempts} attempt(s)`}
                            {followUp.last_error && ` · ${followUp.last_error}`}
                          </div>
                        </div>
                        <Badge
                          tone={
                            followUp.status === "sent"
                              ? "green"
                              : followUp.status === "failed"
                                ? "red"
                                : followUp.status === "cancelled_replied"
                                  ? "zinc"
                                  : "amber"
                          }
                        >
                          {(() => {
                            const label = followUp.status.replace("_", " ");
                            return <span>{label.charAt(0).toUpperCase() + label.slice(1)}</span>;
                          })()}
                        </Badge>
                      </div>
                    ))}
                  </div>
                </section>
              )}

              {/* ---------------------------------------------------- invoices */}
              {activeTab === "invoices" && (
                <section>
                  <h3 className="mb-3 flex items-center gap-2 text-sm font-semibold">
                    <Receipt className="h-4 w-4 text-indigo-400" /> Invoices
                    {lead.stage === "won" && <Badge tone="green">Current stage</Badge>}
                  </h3>
                  <div className="space-y-2">
                    {invoices.length === 0 && (
                      <p className="rounded-xl border border-dashed border-white/[0.1] px-3 py-7 text-center text-[11px] text-zinc-500">
                        No invoices have been issued for this lead yet.
                      </p>
                    )}
                    {invoices.map((invoice) => (
                      <div
                        key={invoice.id}
                        className="flex items-center justify-between gap-3 rounded-xl border border-white/[0.06] bg-white/[0.025] px-3.5 py-2.5 text-[11px]"
                      >
                        <span>
                          <span className="font-medium">{invoice.number}</span> ·{" "}
                          <span className="tabular-nums text-emerald-400">
                            {fmtCurrency(invoice.amount)}
                          </span>
                        </span>
                        <span className="flex items-center gap-2">
                          <span className="text-zinc-500">due {fmt(invoice.due_at)}</span>
                          <Badge tone={invoice.status === "paid" ? "green" : "zinc"}>
                            <span>{invoice.status.charAt(0).toUpperCase() + invoice.status.slice(1)}</span>
                          </Badge>
                        </span>
                      </div>
                    ))}
                  </div>
                </section>
              )}

              {/* ---------------------------------------------------- activity */}
              {activeTab === "activity" && (
                <section>
                  <h3 className="mb-3 flex items-center gap-2 text-sm font-semibold">
                    <ActivityIcon className="h-4 w-4 text-indigo-400" /> Activity history
                  </h3>
                  <form
                    onSubmit={(event) => {
                      event.preventDefault();
                      if (!note.trim()) return;
                      void run("note", async () => {
                        await api.addActivity(lead.id, note.trim());
                        setNote("");
                        await refresh();
                      });
                    }}
                    className="mb-4 flex gap-2"
                  >
                    <input
                      value={note}
                      onChange={(event) => setNote(event.target.value)}
                      placeholder="Add a note…"
                      className="min-w-0 flex-1 rounded-lg border border-white/[0.09] bg-white/[0.03] px-3 py-2 text-xs outline-none transition placeholder:text-zinc-600 focus:border-indigo-400/70"
                    />
                    <button
                      type="submit"
                      disabled={busyAction === "note"}
                      className="shrink-0 rounded-lg bg-white/[0.08] px-3.5 py-2 text-xs font-medium transition hover:bg-white/[0.14] disabled:opacity-60"
                    >
                      Add
                    </button>
                  </form>

                  <div className="space-y-2">
                    {activities.length === 0 && (
                      <p className="rounded-xl border border-dashed border-white/[0.1] px-3 py-7 text-center text-[11px] text-zinc-500">
                        No activity recorded yet. Add a note above to start the history.
                      </p>
                    )}
                    {activities.map((activity) => (
                      <div
                        key={activity.id}
                        className="rounded-xl border border-white/[0.06] bg-white/[0.025] px-3.5 py-2.5 text-[11px] text-zinc-300"
                      >
                        <div className="flex items-center gap-1.5 text-[10px] text-zinc-500">
                          <CheckCircle2 className="h-2.5 w-2.5" /> [{activity.kind}] {activity.actor} ·{" "}
                          {fmt(activity.created_at)}
                        </div>
                        <div className="mt-1 leading-relaxed">{activity.summary}</div>
                      </div>
                    ))}
                  </div>
                </section>
              )}
            </div>
          )}

          <div className="mt-5 flex items-center gap-2 pb-2 text-[10px] text-zinc-600">
            <Download className="h-3 w-3" />
            Data lives in your own database; exports and integrations are additive workflows.
          </div>
        </div>
      </aside>
    </>
  );
}
