"use client";

import { useCallback, useEffect, useState } from "react";
import { Activity, Loader2, Play, Plus, Shield, UserPlus, UserX, X } from "lucide-react";
import {
  ApiError,
  api,
  type DispatchResult,
  type Subscriber,
  type User,
  type WorkflowRun,
} from "@/lib/api";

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
      const [userList, runList, subList, dueCount] = await Promise.all([
        api.listUsers(),
        api.listWorkflowRuns({ limit: 40 }),
        api.listSubscribers(),
        api.dueFollowUps(),
      ]);
      setUsers(userList);
      setRuns(runList);
      setSubscribers(subList);
      setDue(dueCount);
      setError(null);
    } catch (err) {
      handleError(err);
    }
  }, [handleError]);

  useEffect(() => {
    void refresh();
  }, [refresh]);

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

  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-black/75 p-4">
      <div className="my-6 w-full max-w-5xl rounded-xl border border-zinc-800 bg-zinc-950">
        <header className="flex items-center justify-between border-b border-zinc-800 px-5 py-3">
          <div className="flex items-center gap-2">
            <Shield className="h-4 w-4 text-indigo-400" />
            <h2 className="text-sm font-semibold">Admin &amp; automation</h2>
          </div>
          <button onClick={onClose} className="text-zinc-400 hover:text-zinc-200">
            <X className="h-4 w-4" />
          </button>
        </header>

        <div className="grid gap-5 p-5 md:grid-cols-2">
          {/* users */}
          <section>
            <div className="mb-2 flex items-center justify-between">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-zinc-400">
                Team access ({users.length})
              </h3>
            </div>
            <div className="space-y-1.5">
              {users.map((member) => (
                <div
                  key={member.id}
                  className="flex items-center justify-between gap-2 rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-xs"
                >
                  <div className="min-w-0">
                    <div className="truncate font-medium">
                      {member.name}
                      {member.id === currentUser.id && (
                        <span className="ml-1.5 text-[10px] text-indigo-400">you</span>
                      )}
                    </div>
                    <div className="truncate text-[10px] text-zinc-500">{member.email}</div>
                  </div>
                  <div className="flex items-center gap-1.5">
                    <select
                      value={member.role}
                      disabled={member.id === currentUser.id}
                      onChange={(event) =>
                        void run(`role-${member.id}`, async () => {
                          await api.updateUser(member.id, { role: event.target.value as "admin" | "member" });
                          await refresh();
                        })
                      }
                      className="rounded border border-zinc-700 bg-zinc-950 px-1.5 py-1 text-[10px] disabled:opacity-50"
                    >
                      <option value="admin">admin</option>
                      <option value="member">member</option>
                    </select>
                    {!member.is_active && (
                      <span className="rounded bg-rose-500/15 px-1.5 py-0.5 text-[10px] text-rose-300">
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
                        className="text-zinc-500 hover:text-rose-300"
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
                className="mt-2 space-y-1.5 rounded-lg border border-zinc-800 bg-zinc-900 p-2.5"
              >
                <input
                  required
                  value={invite.name}
                  onChange={(event) => setInvite({ ...invite, name: event.target.value })}
                  placeholder="Full name"
                  className="w-full rounded border border-zinc-700 bg-zinc-950 px-2 py-1.5 text-[11px] outline-none focus:border-indigo-500"
                />
                <input
                  required
                  type="email"
                  value={invite.email}
                  onChange={(event) => setInvite({ ...invite, email: event.target.value })}
                  placeholder="Email"
                  className="w-full rounded border border-zinc-700 bg-zinc-950 px-2 py-1.5 text-[11px] outline-none focus:border-indigo-500"
                />
                <div className="flex gap-1.5">
                  <input
                    required
                    type="password"
                    minLength={8}
                    value={invite.password}
                    onChange={(event) => setInvite({ ...invite, password: event.target.value })}
                    placeholder="Temporary password (8+)"
                    className="min-w-0 flex-1 rounded border border-zinc-700 bg-zinc-950 px-2 py-1.5 text-[11px] outline-none focus:border-indigo-500"
                  />
                  <select
                    value={invite.role}
                    onChange={(event) =>
                      setInvite({ ...invite, role: event.target.value as "admin" | "member" })
                    }
                    className="rounded border border-zinc-700 bg-zinc-950 px-1.5 py-1.5 text-[11px]"
                  >
                    <option value="member">member</option>
                    <option value="admin">admin</option>
                  </select>
                </div>
                <div className="flex gap-1.5">
                  <button
                    type="submit"
                    disabled={busy === "invite"}
                    className="inline-flex flex-1 items-center justify-center gap-1 rounded bg-indigo-600 py-1.5 text-[11px] font-medium hover:bg-indigo-500 disabled:opacity-60"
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
                    className="rounded border border-zinc-700 px-2.5 py-1.5 text-[11px] hover:bg-zinc-800"
                  >
                    Cancel
                  </button>
                </div>
              </form>
            ) : (
              <button
                onClick={() => setShowInvite(true)}
                className="mt-2 inline-flex w-full items-center justify-center gap-1.5 rounded-lg border border-zinc-700 bg-zinc-900 py-1.5 text-[11px] hover:bg-zinc-800"
              >
                <Plus className="h-3.5 w-3.5" /> Add teammate
              </button>
            )}

            <p className="mt-2 text-[10px] leading-relaxed text-zinc-600">
              New accounts are created here while signed in as an admin. The first account in an
              empty workspace becomes admin automatically.
            </p>
          </section>

          {/* automation */}
          <section>
            <div className="mb-2 flex items-center justify-between">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-zinc-400">
                Automation
              </h3>
              <span className="text-[10px] text-zinc-500">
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
              className="mb-2 inline-flex w-full items-center justify-center gap-2 rounded-lg bg-indigo-600 py-2 text-xs font-medium hover:bg-indigo-500 disabled:opacity-60"
            >
              {busy === "dispatch" ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <Play className="h-3.5 w-3.5" />
              )}
              Run follow-up dispatcher
            </button>

            {lastDispatch && (
              <div className="mb-3 rounded-lg border border-emerald-500/30 bg-emerald-500/5 px-3 py-2 text-[10px] text-emerald-200">
                Sent {lastDispatch.dispatched} · retried {lastDispatch.retried} · failed{" "}
                {lastDispatch.failed} · skipped {lastDispatch.skipped}
              </div>
            )}

            <div className="mb-3">
              <h4 className="mb-1.5 text-[10px] font-semibold uppercase tracking-wider text-zinc-500">
                Registered workflows
              </h4>
              <div className="flex flex-wrap gap-1">
                {subscribers.map((subscriber) => (
                  <span
                    key={`${subscriber.event_name}-${subscriber.workflow_name}`}
                    className="rounded border border-zinc-700 bg-zinc-900 px-1.5 py-0.5 text-[10px] text-zinc-300"
                    title={subscriber.event_name}
                  >
                    <span className="text-indigo-300">{subscriber.event_name}</span> →{" "}
                    {subscriber.workflow_name}
                  </span>
                ))}
              </div>
            </div>

            <h4 className="mb-1.5 flex items-center gap-1 text-[10px] font-semibold uppercase tracking-wider text-zinc-500">
              <Activity className="h-3 w-3" /> Recent runs
            </h4>
            <div className="max-h-64 space-y-1 overflow-y-auto pr-1">
              {runs.map((workflowRun) => (
                <div
                  key={workflowRun.id}
                  className="flex items-center justify-between gap-2 rounded bg-zinc-900 px-2 py-1.5 text-[10px]"
                >
                  <span className="min-w-0 truncate">
                    <code className="text-indigo-300">{workflowRun.event_name}</code> →{" "}
                    {workflowRun.workflow_name}
                    {workflowRun.lead_id ? ` · #${workflowRun.lead_id}` : ""}
                  </span>
                  <span className="flex shrink-0 items-center gap-1.5">
                    <span className="text-zinc-600">{workflowRun.duration_ms}ms</span>
                    <span
                      className={`rounded px-1.5 py-0.5 ${
                        workflowRun.status === "failed"
                          ? "bg-rose-500/15 text-rose-300"
                          : "bg-emerald-500/15 text-emerald-300"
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

        {error && (
          <div className="mx-5 mb-4 rounded-lg border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-xs text-rose-200">
            {error}
          </div>
        )}
      </div>
    </div>
  );
}
