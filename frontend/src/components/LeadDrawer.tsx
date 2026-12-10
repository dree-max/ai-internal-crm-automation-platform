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
import { STAGES } from "@/lib/stages";

interface Props {
  lead: Lead;
  user: User;
  onClose: () => void;
  onLeadChanged: () => void;
  onSessionError: (error: unknown) => void;
}

const dateFmt = new Intl.DateTimeFormat("en-GB", { dateStyle: "medium", timeStyle: "short" });

function fmt(value: string | null | undefined): string {
  if (!value) return "—";
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? "—" : dateFmt.format(parsed);
}

function Badge({ tone, children }: { tone: "green" | "amber" | "red" | "zinc" | "indigo"; children: React.ReactNode }) {
  const tones: Record<string, string> = {
    green: "bg-emerald-500/15 text-emerald-300",
    amber: "bg-amber-500/15 text-amber-300",
    red: "bg-rose-500/15 text-rose-300",
    indigo: "bg-indigo-500/15 text-indigo-300",
    zinc: "bg-zinc-700/60 text-zinc-300",
  };
  return <span className={`rounded px-1.5 py-0.5 text-[10px] font-medium ${tones[tone]}`}>{children}</span>;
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
  const proposalsSectionRef = useRef<HTMLElement | null>(null);
  const invoicesSectionRef = useRef<HTMLElement | null>(null);
  const landedForRef = useRef<string | null>(null);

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

  useEffect(() => {
    setLoading(true);
    setSelectedProposalId(null);
    void refresh();
  }, [lead.id, refresh]);

  const selectedProposal = useMemo(
    () => proposals.find((proposal) => proposal.id === selectedProposalId) ?? null,
    [proposals, selectedProposalId],
  );

  function openProposal(proposal: Proposal) {
    setSelectedProposalId(proposal.id);
    setDraftContent(proposal.content_markdown);
    setDraftTitle(proposal.title);
  }

  // Stage-aware landing: open the section that matches the lead's pipeline stage
  // instead of always starting at document processing.
  useEffect(() => {
    if (loading) return;
    const landingKey = `${lead.id}:${lead.stage}`;
    if (landedForRef.current === landingKey) return;

    if (lead.stage === "won" && invoices.length > 0) {
      landedForRef.current = landingKey;
      // No cleanup on purpose: returning one would cancel the scroll when the
      // auto-open re-render immediately re-runs this effect.
      setTimeout(() => invoicesSectionRef.current?.scrollIntoView({ block: "start" }), 120);
      return;
    }

    if (!isProposalStage || proposals.length === 0) return;
    landedForRef.current = landingKey;
    if (selectedProposalId === null) {
      openProposal(proposals.reduce((a, b) => (b.id > a.id ? b : a)));
    }
    setTimeout(() => proposalsSectionRef.current?.scrollIntoView({ block: "start" }), 120);
  }, [loading, lead.id, lead.stage, invoices.length, isProposalStage, proposals, selectedProposalId]);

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

  return (
    <div className="fixed inset-y-0 right-0 z-40 flex w-full max-w-2xl flex-col border-l border-zinc-800 bg-zinc-950 shadow-2xl">
      <header className="flex items-start justify-between border-b border-zinc-800 px-5 py-4">
        <div className="min-w-0">
          <h2 className="truncate text-base font-semibold">{lead.company_name}</h2>
          <p className="mt-0.5 truncate text-xs text-zinc-400">
            {lead.contact_name} · {lead.contact_email} · ${Number(lead.estimated_value).toLocaleString()}
          </p>
          <div className="mt-2 flex items-center gap-2">
            <select
              value={lead.stage}
              onChange={(event) =>
                run("stage", async () => {
                  await api.updateLead(lead.id, { stage: event.target.value });
                  onLeadChanged();
                })
              }
              className="rounded border border-zinc-700 bg-zinc-900 px-2 py-1 text-[11px] text-zinc-200"
            >
              {STAGES.map((stage) => (
                <option key={stage.key} value={stage.key}>
                  {stage.label}
                </option>
              ))}
            </select>
            <span className="text-[11px] text-zinc-500">Owner: {lead.owner}</span>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <button onClick={() => void refresh()} className="text-zinc-400 hover:text-zinc-200" title="Refresh">
            <RefreshCw className="h-4 w-4" />
          </button>
          <button onClick={onClose} className="text-zinc-400 hover:text-zinc-200">
            <X className="h-5 w-5" />
          </button>
        </div>
      </header>

      <div className="flex-1 space-y-6 overflow-y-auto px-5 py-4">
        {error && (
          <div className="flex items-start gap-2 rounded-lg border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-xs text-rose-200">
            <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        {loading && (
          <div className="flex items-center gap-2 text-xs text-zinc-500">
            <Loader2 className="h-3.5 w-3.5 animate-spin" /> Loading lead record…
          </div>
        )}

        {/* ---------------------------------------------------------- documents */}
        <section>
          <div className="mb-2 flex items-center justify-between">
            <h3 className="flex items-center gap-2 text-sm font-semibold">
              <Bot className="h-4 w-4 text-indigo-400" /> AI document processing
              {isDocumentStage && <Badge tone="indigo">Current stage</Badge>}
            </h3>
            <label className="inline-flex cursor-pointer items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white shadow hover:bg-indigo-500">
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
          <p className="mb-2 text-[11px] text-zinc-500">
            Attach a brief or RFP from your PC — PDF, TXT, MD, CSV or JSON (max 10 MB). Extraction runs
            automatically.
          </p>

          <div className="space-y-2">
            {documents.length === 0 && (
              <p className="rounded-lg border border-dashed border-zinc-800 px-3 py-4 text-center text-[11px] text-zinc-600">
                Upload a brief, RFP or discovery notes to extract requirements.
              </p>
            )}

            {documents.map((document) => (
              <div key={document.id} className="rounded-lg border border-zinc-800 bg-zinc-900 p-3 text-xs">
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <div className="truncate font-medium">{document.filename}</div>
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
                      {document.status}
                    </Badge>
                    <button
                      title="Re-run extraction"
                      onClick={() =>
                        void run(`reprocess-${document.id}`, async () => {
                          await api.reprocessDocument(document.id);
                          await refresh();
                        })
                      }
                      className="text-zinc-500 hover:text-indigo-300"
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
                      className="text-zinc-500 hover:text-rose-300"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </div>

                {document.error_message && (
                  <p className="mt-2 rounded bg-rose-500/10 px-2 py-1 text-[11px] text-rose-200">
                    {document.error_message}
                  </p>
                )}

                {document.status === "processed" && (
                  <div className="mt-2 space-y-1.5 text-[11px] text-zinc-300">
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
                      <p className="text-amber-300">Missing: {document.missing_details.join(" · ")}</p>
                    )}
                  </div>
                )}
              </div>
            ))}
          </div>
        </section>

        {/* ---------------------------------------------------------- proposals */}
        <section ref={proposalsSectionRef}>
          <div className="mb-2 flex items-center justify-between">
            <h3 className="flex items-center gap-2 text-sm font-semibold">
              <FileText className="h-4 w-4 text-indigo-400" /> Proposals
              {isProposalStage && <Badge tone="indigo">Current stage</Badge>}
            </h3>
          </div>

          <div className="mb-2 flex gap-2">
            <input
              value={instructions}
              onChange={(event) => setInstructions(event.target.value)}
              placeholder="Optional drafting instructions…"
              className="flex-1 rounded-lg border border-zinc-700 bg-zinc-900 px-3 py-1.5 text-xs outline-none focus:border-indigo-500"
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
              className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-medium hover:bg-indigo-500 disabled:opacity-60"
            >
              {busyAction === "generate" ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <Sparkles className="h-3.5 w-3.5" />
              )}
              Generate draft
            </button>
          </div>

          <div className="space-y-2">
            {proposals.length === 0 && (
              <p className="rounded-lg border border-dashed border-zinc-800 px-3 py-4 text-center text-[11px] text-zinc-600">
                No proposals yet. Upload a document first for a richer draft.
              </p>
            )}

            {proposals.map((proposal) => (
              <div key={proposal.id} className="rounded-lg border border-zinc-800 bg-zinc-900 p-3 text-xs">
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <div className="truncate font-semibold">{proposal.title}</div>
                    <div className="mt-1 flex flex-wrap items-center gap-1.5 text-[10px] text-zinc-500">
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
                        {proposal.status}
                      </Badge>
                      <Badge tone={proposal.ai_generated ? "indigo" : "zinc"}>
                        {proposal.ai_generated ? `AI · ${proposal.model_name}` : "template"}
                      </Badge>
                      <span>v{proposal.version}</span>
                      {proposal.sent_at && <span>sent {fmt(proposal.sent_at)}</span>}
                    </div>
                  </div>
                  <div className="flex shrink-0 flex-col items-end gap-1">
                    <button
                      onClick={() => openProposal(proposal)}
                      className="rounded border border-zinc-700 px-2 py-1 text-[10px] hover:bg-zinc-800"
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
                        className="inline-flex items-center gap-1 rounded bg-emerald-600/90 px-2 py-1 text-[10px] text-white hover:bg-emerald-500"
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
                        className="inline-flex items-center gap-1 rounded bg-indigo-600 px-2 py-1 text-[10px] text-white hover:bg-indigo-500 disabled:opacity-60"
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
                      value={draftTitle}
                      onChange={(event) => setDraftTitle(event.target.value)}
                      disabled={proposal.status === "sent" || proposal.status === "accepted"}
                      className="w-full rounded border border-zinc-700 bg-zinc-950 px-2 py-1.5 text-xs outline-none focus:border-indigo-500 disabled:opacity-60"
                    />
                    <textarea
                      value={draftContent}
                      onChange={(event) => setDraftContent(event.target.value)}
                      rows={18}
                      disabled={proposal.status === "sent" || proposal.status === "accepted"}
                      className="w-full rounded border border-zinc-700 bg-zinc-950 p-2 font-mono text-[11px] leading-relaxed outline-none focus:border-indigo-500 disabled:opacity-60"
                    />
                    <div className="flex items-center justify-between">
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
                        className="rounded bg-zinc-700 px-2.5 py-1 text-[10px] hover:bg-zinc-600 disabled:opacity-40"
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

        {/* ---------------------------------------------------------- follow-ups */}
        <section>
          <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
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
                  className="inline-flex items-center gap-1 rounded border border-zinc-700 px-2 py-1 text-[10px] hover:bg-zinc-800 disabled:opacity-60"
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
                  className="rounded border border-zinc-700 px-2 py-1 text-[10px] hover:bg-zinc-800"
                >
                  Simulate client reply
                </button>
              )}
            </div>
          </div>

          <div className="space-y-1.5">
            {followUps.length === 0 && (
              <p className="text-[11px] text-zinc-600">
                Sequences are created automatically when a proposal is sent.
              </p>
            )}
            {followUps.map((followUp) => (
              <div
                key={followUp.id}
                className="flex items-center justify-between gap-2 rounded bg-zinc-900 px-3 py-2 text-[11px]"
              >
                <div className="min-w-0">
                  <div className="truncate">
                    <span className="text-zinc-500">Step {followUp.step_number}</span> · {followUp.subject}
                  </div>
                  <div className="text-[10px] text-zinc-500">
                    <Clock className="mr-1 inline h-2.5 w-2.5" />
                    {followUp.status === "sent" ? `sent ${fmt(followUp.sent_at)}` : `due ${fmt(followUp.scheduled_for)}`}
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
                  {followUp.status.replace("_", " ")}
                </Badge>
              </div>
            ))}
          </div>
        </section>

        {/* ---------------------------------------------------------- invoices */}
        {invoices.length > 0 && (
          <section ref={invoicesSectionRef}>
            <h3 className="mb-2 flex items-center gap-2 text-sm font-semibold">
              <Receipt className="h-4 w-4 text-indigo-400" /> Invoices
              {lead.stage === "won" && <Badge tone="green">Current stage</Badge>}
            </h3>
            <div className="space-y-1.5">
              {invoices.map((invoice) => (
                <div
                  key={invoice.id}
                  className="flex items-center justify-between rounded bg-zinc-900 px-3 py-2 text-[11px]"
                >
                  <span>
                    <span className="font-medium">{invoice.number}</span> · ${Number(invoice.amount).toLocaleString()}
                  </span>
                  <span className="flex items-center gap-2">
                    <span className="text-zinc-500">due {fmt(invoice.due_at)}</span>
                    <Badge tone={invoice.status === "paid" ? "green" : "zinc"}>{invoice.status}</Badge>
                  </span>
                </div>
              ))}
            </div>
          </section>
        )}

        {/* ---------------------------------------------------------- activity */}
        <section>
          <h3 className="mb-2 flex items-center gap-2 text-sm font-semibold">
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
            className="mb-3 flex gap-2"
          >
            <input
              value={note}
              onChange={(event) => setNote(event.target.value)}
              placeholder="Add a note…"
              className="flex-1 rounded-lg border border-zinc-700 bg-zinc-900 px-3 py-1.5 text-xs outline-none focus:border-indigo-500"
            />
            <button type="submit" className="rounded-lg bg-zinc-800 px-3 py-1.5 text-xs hover:bg-zinc-700">
              Add
            </button>
          </form>

          <div className="space-y-1.5">
            {activities.map((activity) => (
              <div key={activity.id} className="rounded bg-zinc-900 px-3 py-2 text-[11px] text-zinc-300">
                <div className="flex items-center gap-1.5 text-[10px] text-zinc-500">
                  <CheckCircle2 className="h-2.5 w-2.5" /> [{activity.kind}] {activity.actor} · {fmt(activity.created_at)}
                </div>
                <div className="mt-0.5">{activity.summary}</div>
              </div>
            ))}
          </div>
        </section>

        <div className="flex items-center gap-2 pb-4 text-[10px] text-zinc-600">
          <Download className="h-3 w-3" />
          Data lives in your own database; exports and integrations are additive workflows.
        </div>
      </div>
    </div>
  );
}
