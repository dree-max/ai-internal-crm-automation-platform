"use client";

import { useCallback, useEffect, useState } from "react";
import { Activity, Loader2, Mail, Play, Plus, Send, Shield, UserPlus, UserX, X } from "lucide-react";
import {
  ApiError,
  api,
  type DispatchResult,
  type EmailDeliveryStatus,
  type EmailTestResult,
  type Subscriber,
  type User,
  type WorkflowRun,
} from "@/lib/api";
import { initials } from "@/lib/format";

interface Props {
  currentUser: User;
  onClose: () => void;
  onSessionError: (error: unknown) => void;
}

export default function AdminPanel({ currentUser, onClose, onSessionError }: Props) {
  const [users, setUsers] = useState<User[]>([]);
  const [runs, setRuns] = useState<WorkflowRun[]>([]);
  const [subscribers, setSubscribers] = useState<Subscriber[]>([]);
  const [due, setDue] = useState<{ due: number; scheduled: number } | null>(null);
  const [lastDispatch, setLastDispatch] = useState<DispatchResult | null>(null);
  const [emailStatus, setEmailStatus] = useState<EmailDeliveryStatus | null>(null);
  const [testEmail, setTestEmail] = useState("");
  const [testResult, setTestResult] = useState<EmailTestResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [showInvite, setShowInvite] = useState(false);
  const [invite, setInvite] = useState({
    name: "",
    email: "",
    password: "",
    role: "member" as "admin" | "member",
  });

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
      const [userList, runList, subList, dueCount, emailInfo] = await Promise.all([
        api.listUsers(),
        api.listWorkflowRuns({ limit: 40 }),
        api.listSubscribers(),
        api.dueFollowUps(),
        api.getEmailStatus(),
      ]);
      setUsers(userList);
      setRuns(runList);
      setSubscribers(subList);
      setDue(dueCount);
      setEmailStatus(emailInfo);
      setError(null);
    } catch (err) {
      handleError(err);
    }
  }, [handleError]);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") onClose();
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [onClose]);

  async function run(key: string, action: () => Promise<void>) {
    setBusy(key);
    setError(null);
    try {
      await action();
    } catch (err) {
      handleError(err);
    } finally {
      setBusy(null);
    }
  }

  async function submitTestEmail(event: React.FormEvent) {
    event.preventDefault();
    const recipient = testEmail.trim();
    if (!recipient) return;
    setBusy("email-test");
    setError(null);
    setTestResult(null);
    try {
      const result = await api.sendTestEmail(recipient);
      setTestResult(result);
      if (result.delivered) setTestEmail("");
    } catch (err) {
      handleError(err);
    } finally {
      setBusy(null);
    }
  }

  const emailModeLabel = !emailStatus
    ? "…"
    : emailStatus.mode === "smtp"
      ? `SMTP · ${emailStatus.host}:${emailStatus.port}`
      : emailStatus.mode === "webhook"
        ? "Webhook"
        : "Simulated";

  const emailModeTone = !emailStatus
    ? "bg-white/[0.06] text-zinc-400"
    : emailStatus.mode === "smtp"
      ? "bg-emerald-500/15 text-emerald-300 ring-1 ring-inset ring-emerald-400/20"
      : emailStatus.mode === "webhook"
        ? "bg-sky-500/15 text-sky-300 ring-1 ring-inset ring-sky-400/20"
        : "bg-amber-500/15 text-amber-300 ring-1 ring-inset ring-amber-400/20";

  const inputClass =
    "w-full rounded-lg border border-white/[0.1] bg-white/[0.03] px-2.5 py-1.5 text-[11px] text-zinc-100 outline-none transition placeholder:text-zinc-600 focus:border-indigo-400/70";

  return (
    <div
      className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-black/70 p-4 backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
      aria-label="Admin & automation"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
    >
      <div className="animate-scale-in my-6 w-full max-w-5xl overflow-hidden rounded-2xl border border-white/[0.08] bg-[#0f0f15] shadow-2xl shadow-black/60">
        <header className="flex items-center justify-between border-b border-white/[0.06] px-5 py-4">
          <div className="flex items-center gap-2.5">
            <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-indigo-500/15 text-indigo-300">
              <Shield className="h-4 w-4" />
            </span>
            <div>
              <h2 className="text-sm font-semibold tracking-tight">Admin &amp; automation</h2>
              <p className="text-[11px] text-zinc-500">Team access, follow-up dispatcher and workflow runs</p>
            </div>
          </div>
          <button
            onClick={onClose}
            className="rounded-lg p-1.5 text-zinc-500 transition hover:bg-white/[0.06] hover:text-zinc-200"
            aria-label="Close"
          >
            <X className="h-4 w-4" />
          </button>
        </header>

        <div className="grid gap-6 p-5 md:grid-cols-2">
          {/* users */}
          <section>
            <div className="mb-2.5 flex items-center justify-between">
              <h3 className="text-[11px] font-semibold uppercase tracking-[0.08em] text-zinc-400">
                Team access ({users.length})
              </h3>
            </div>
            <div className="space-y-2">
              {users.map((member) => (
                <div
                  key={member.id}
                  data-testid={`user-row-${member.email}`}
                  className="flex items-center justify-between gap-2 rounded-xl border border-white/[0.06] bg-white/[0.025] px-3 py-2.5 text-xs"
                >
                  <div className="flex min-w-0 items-center gap-2.5">
                    <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-indigo-500/15 text-[10px] font-semibold text-indigo-300">
                      {initials(member.name)}
                    </span>
                    <div className="min-w-0">
                      <div className="truncate font-medium">
                        {member.name}
                        {member.id === currentUser.id && (
                          <span className="ml-1.5 rounded bg-indigo-500/15 px-1.5 py-px text-[9px] font-medium text-indigo-300">
                            you
                          </span>
                        )}
                      </div>
                      <div className="truncate text-[10px] text-zinc-500">{member.email}</div>
                    </div>
                  </div>
                  <div className="flex shrink-0 items-center gap-1.5">
                    <select
                      value={member.role}
                      disabled={member.id === currentUser.id}
                      onChange={(event) =>
                        void run(`role-${member.id}`, async () => {
                          await api.updateUser(member.id, { role: event.target.value as "admin" | "member" });
                          await refresh();
                        })
                      }
                      className="cursor-pointer rounded-lg border border-white/[0.1] bg-white/[0.04] px-1.5 py-1 text-[10px] text-zinc-300 disabled:opacity-50"
                    >
                      <option value="admin" className="bg-zinc-900">
                        admin
                      </option>
                      <option value="member" className="bg-zinc-900">
                        member
                      </option>
                    </select>
                    {!member.is_active && (
                      <span className="rounded-full bg-rose-500/15 px-2 py-0.5 text-[10px] text-rose-300 ring-1 ring-inset ring-rose-400/20">
                        inactive
                      </span>
                    )}
                    {member.is_active && member.id !== currentUser.id && (
                      <button
                        title="Deactivate"
                        onClick={() =>
                          void run(`deactivate-${member.id}`, async () => {
                            await api.deactivateUser(member.id);
                            await refresh();
                          })
                        }
                        className="rounded p-1 text-zinc-500 transition hover:bg-white/[0.06] hover:text-rose-300"
                      >
                        <UserX className="h-3.5 w-3.5" />
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>

            {showInvite ? (
              <form
                onSubmit={(event) => {
                  event.preventDefault();
                  void run("invite", async () => {
                    await api.register({
                      email: invite.email,
                      name: invite.name,
                      password: invite.password,
                      role: invite.role,
                    });
                    setInvite({ name: "", email: "", password: "", role: "member" });
                    setShowInvite(false);
                    await refresh();
                  });
                }}
                className="mt-2.5 space-y-2 rounded-xl border border-white/[0.08] bg-white/[0.03] p-3"
              >
                <input
                  required
                  value={invite.name}
                  onChange={(event) => setInvite({ ...invite, name: event.target.value })}
                  placeholder="Full name"
                  className={inputClass}
                />
                <input
                  required
                  type="email"
                  value={invite.email}
                  onChange={(event) => setInvite({ ...invite, email: event.target.value })}
                  placeholder="Email"
                  className={inputClass}
                />
                <div className="flex gap-2">
                  <input
                    required
                    type="password"
                    minLength={8}
                    value={invite.password}
                    onChange={(event) => setInvite({ ...invite, password: event.target.value })}
                    placeholder="Temporary password (8+)"
                    className={`${inputClass} min-w-0 flex-1`}
                  />
                  <select
                    value={invite.role}
                    onChange={(event) =>
                      setInvite({ ...invite, role: event.target.value as "admin" | "member" })
                    }
                    className="rounded-lg border border-white/[0.1] bg-white/[0.04] px-2 py-1.5 text-[11px] text-zinc-300"
                  >
                    <option value="member" className="bg-zinc-900">
                      member
                    </option>
                    <option value="admin" className="bg-zinc-900">
                      admin
                    </option>
                  </select>
                </div>
                <div className="flex gap-2">
                  <button
                    type="submit"
                    disabled={busy === "invite"}
                    className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-lg bg-indigo-600 py-2 text-[11px] font-medium text-white transition hover:bg-indigo-500 disabled:opacity-60"
                  >
                    {busy === "invite" ? (
                      <Loader2 className="h-3 w-3 animate-spin" />
                    ) : (
                      <UserPlus className="h-3 w-3" />
                    )}
                    Create account
                  </button>
                  <button
                    type="button"
                    onClick={() => setShowInvite(false)}
                    className="rounded-lg border border-white/[0.1] px-3 py-2 text-[11px] text-zinc-300 transition hover:bg-white/[0.06]"
                  >
                    Cancel
                  </button>
                </div>
              </form>
            ) : (
              <button
                onClick={() => setShowInvite(true)}
                className="mt-2.5 inline-flex w-full items-center justify-center gap-1.5 rounded-xl border border-dashed border-white/[0.12] py-2 text-[11px] text-zinc-300 transition hover:border-white/25 hover:bg-white/[0.03]"
              >
                <Plus className="h-3.5 w-3.5" /> Add teammate
              </button>
            )}

            <p className="mt-2.5 text-[10px] leading-relaxed text-zinc-600">
              New accounts are created here while signed in as an admin. The first account in an
              empty workspace becomes admin automatically.
            </p>
          </section>

          {/* automation */}
          <section>
            <div className="mb-2.5 flex items-center justify-between">
              <h3 className="text-[11px] font-semibold uppercase tracking-[0.08em] text-zinc-400">
                Automation
              </h3>
              <span className="rounded-full bg-white/[0.05] px-2 py-0.5 text-[10px] tabular-nums text-zinc-400">
                {due ? `${due.due} due · ${due.scheduled} scheduled` : "…"}
              </span>
            </div>

            <button
              onClick={() =>
                void run("dispatch", async () => {
                  const result = await api.dispatchFollowUps();
                  setLastDispatch(result);
                  await refresh();
                })
              }
              disabled={busy === "dispatch"}
              className="mb-2.5 inline-flex w-full items-center justify-center gap-2 rounded-lg bg-indigo-600 py-2.5 text-xs font-medium text-white shadow-lg shadow-indigo-950/40 transition hover:bg-indigo-500 disabled:opacity-60"
            >
              {busy === "dispatch" ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <Play className="h-3.5 w-3.5" />
              )}
              Run follow-up dispatcher
            </button>

            {lastDispatch && (
              <div className="mb-3 rounded-xl border border-emerald-500/25 bg-emerald-500/[0.07] px-3.5 py-2.5 text-[10px] text-emerald-200">
                Sent {lastDispatch.dispatched} · retried {lastDispatch.retried} · failed{" "}
                {lastDispatch.failed} · skipped {lastDispatch.skipped}
              </div>
            )}

            <div className="mb-3.5">
              <h4 className="mb-2 text-[10px] font-semibold uppercase tracking-[0.08em] text-zinc-500">
                Registered workflows
              </h4>
              <div className="flex flex-wrap gap-1.5">
                {subscribers.map((subscriber) => (
                  <span
                    key={`${subscriber.event_name}-${subscriber.workflow_name}`}
                    className="rounded-lg border border-white/[0.07] bg-white/[0.03] px-2 py-1 text-[10px] text-zinc-300"
                    title={subscriber.event_name}
                  >
                    <span className="text-indigo-300">{subscriber.event_name}</span> →{" "}
                    {subscriber.workflow_name}
                  </span>
                ))}
              </div>
            </div>

            <h4 className="mb-2 flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-[0.08em] text-zinc-500">
              <Activity className="h-3 w-3" /> Recent runs
            </h4>
            <div data-testid="workflow-runs" className="max-h-72 space-y-1.5 overflow-y-auto pr-1">
              {runs.length === 0 && (
                <p className="rounded-xl border border-dashed border-white/[0.1] px-3 py-6 text-center text-[11px] text-zinc-500">
                  No workflow runs yet. They appear as leads move through the pipeline.
                </p>
              )}
              {runs.map((workflowRun) => (
                <div
                  key={workflowRun.id}
                  className="flex items-center justify-between gap-2 rounded-lg border border-white/[0.05] bg-white/[0.025] px-2.5 py-1.5 text-[10px]"
                >
                  <span className="min-w-0 truncate">
                    <code className="text-indigo-300">{workflowRun.event_name}</code> →{" "}
                    {workflowRun.workflow_name}
                    {workflowRun.lead_id ? ` · #${workflowRun.lead_id}` : ""}
                  </span>
                  <span className="flex shrink-0 items-center gap-1.5">
                    <span className="tabular-nums text-zinc-600">{workflowRun.duration_ms}ms</span>
                    <span
                      className={`rounded-full px-2 py-0.5 ${
                        workflowRun.status === "failed"
                          ? "bg-rose-500/15 text-rose-300 ring-1 ring-inset ring-rose-400/20"
                          : "bg-emerald-500/15 text-emerald-300 ring-1 ring-inset ring-emerald-400/20"
                      }`}
                    >
                      {workflowRun.status}
                    </span>
                  </span>
                </div>
              ))}
            </div>
          </section>
        </div>

        {/* email delivery */}
        <section className="border-t border-white/[0.06] px-5 py-4">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div className="flex items-start gap-2.5">
              <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-emerald-500/15 text-emerald-300">
                <Mail className="h-3.5 w-3.5" />
              </span>
              <div>
                <h3 className="text-[11px] font-semibold uppercase tracking-[0.08em] text-zinc-400">
                  Email delivery
                </h3>
                <p className="mt-0.5 text-[10px] leading-relaxed text-zinc-500">
                  {emailStatus?.mode === "smtp"
                    ? `Proposal sends and follow-ups go out via ${emailStatus.host}:${emailStatus.port}${emailStatus.from_email ? ` as ${emailStatus.from_email}` : ""}.`
                    : emailStatus?.mode === "webhook"
                      ? "Proposal sends and follow-ups are posted to EMAIL_WEBHOOK_URL."
                      : "Emails are simulated — nothing leaves this machine. Add SMTP_HOST, SMTP_USERNAME, SMTP_PASSWORD and SMTP_FROM_EMAIL to backend/.env, then restart the API to send real email."}
                </p>
              </div>
            </div>
            <span
              data-testid="email-mode"
              className={`rounded-full px-2.5 py-0.5 text-[10px] font-medium ${emailModeTone}`}
            >
              {emailModeLabel}
            </span>
          </div>

          <form onSubmit={submitTestEmail} className="mt-3 flex flex-wrap items-center gap-2">
            <input
              type="email"
              required
              aria-label="Test email recipient"
              value={testEmail}
              onChange={(event) => setTestEmail(event.target.value)}
              placeholder="Send a test email to…"
              className={`${inputClass} max-w-xs flex-1`}
            />
            <button
              type="submit"
              disabled={busy === "email-test" || !testEmail.trim()}
              className="inline-flex shrink-0 items-center gap-1.5 rounded-lg border border-white/[0.1] bg-white/[0.04] px-3 py-1.5 text-[11px] font-medium text-zinc-200 transition hover:bg-white/[0.08] disabled:opacity-50"
            >
              {busy === "email-test" ? (
                <Loader2 className="h-3 w-3 animate-spin" />
              ) : (
                <Send className="h-3 w-3" />
              )}
              Send test email
            </button>
          </form>

          {testResult && (
            <div
              role="status"
              data-testid="email-test-result"
              className={`mt-2.5 rounded-xl px-3.5 py-2.5 text-[11px] ${
                testResult.delivered
                  ? "border border-emerald-500/25 bg-emerald-500/[0.07] text-emerald-200"
                  : "border border-rose-500/30 bg-rose-500/10 text-rose-200"
              }`}
            >
              {testResult.delivered
                ? testResult.mode === "smtp"
                  ? `Test email delivered to ${testResult.to} via SMTP.`
                  : testResult.mode === "webhook"
                    ? `Test email delivered to ${testResult.to} via webhook.`
                    : `Simulated delivery to ${testResult.to} — configure SMTP to send for real.`
                : `Test email failed (${testResult.mode}): ${testResult.error || "unknown error"}`}
            </div>
          )}
        </section>

        {error && (
          <div className="mx-5 mb-4 rounded-xl border border-rose-500/30 bg-rose-500/10 px-3.5 py-2.5 text-xs text-rose-200">
            {error}
          </div>
        )}
      </div>
    </div>
  );
}
