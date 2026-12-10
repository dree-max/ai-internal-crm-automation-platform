"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Bot,
  ChevronDown,
  FileText,
  Flame,
  LogOut,
  Plus,
  Search,
  Settings,
  ShieldCheck,
  TrendingUp,
  Upload,
  Users,
  Workflow,
  Zap,
} from "lucide-react";
import AdminPanel from "@/components/AdminPanel";
import Board from "@/components/Board";
import LeadDrawer from "@/components/LeadDrawer";
import LoginScreen from "@/components/LoginScreen";
import NewLeadModal from "@/components/NewLeadModal";
import UploadDocumentModal from "@/components/UploadDocumentModal";
import {
  ApiError,
  api,
  getToken,
  setToken,
  type DashboardStats,
  type Lead,
  type User,
} from "@/lib/api";

export default function HomePage() {
  const [booting, setBooting] = useState(true);
  const [user, setUser] = useState<User | null>(null);
  const [stats, setStats] = useState<DashboardStats | null>(null);
  const [leads, setLeads] = useState<Lead[]>([]);
  const [due, setDue] = useState<{ due: number; scheduled: number } | null>(null);
  const [selectedLeadId, setSelectedLeadId] = useState<number | null>(null);
  const [showNewLead, setShowNewLead] = useState(false);
  const [showUploadDocument, setShowUploadDocument] = useState(false);
  const [showAdmin, setShowAdmin] = useState(false);
  const [search, setSearch] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [dispatching, setDispatching] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);

  const logout = useCallback((message?: string) => {
    setToken(null);
    setUser(null);
    setLeads([]);
    setStats(null);
    setSelectedLeadId(null);
    setShowAdmin(false);
    setError(message ?? null);
  }, []);

  const refreshAll = useCallback(async () => {
    try {
      const [nextStats, nextLeads, dueCount] = await Promise.all([
        api.getDashboard(),
        api.listLeads({ limit: 500 }),
        api.dueFollowUps(),
      ]);
      setStats(nextStats);
      setLeads(nextLeads);
      setDue(dueCount);
      setError(null);
    } catch (err) {
      if (err instanceof ApiError && (err.status === 401 || err.status === 403)) {
        logout("Your session expired. Please sign in again.");
        return;
      }
      setError(err instanceof ApiError ? err.message : "Could not reach the API.");
    }
  }, [logout]);

  useEffect(() => {
    async function bootstrap() {
      if (!getToken()) {
        setBooting(false);
        return;
      }
      try {
        const me = await api.me();
        setUser(me);
        await refreshAll();
      } catch (err) {
        if (err instanceof ApiError && (err.status === 401 || err.status === 403)) {
          setToken(null);
          setError("Your session expired. Please sign in again.");
        } else {
          setError("Could not reach the API. Is the backend running?");
        }
      } finally {
        setBooting(false);
      }
    }
    void bootstrap();
  }, [refreshAll]);

  const selectedLead = useMemo(
    () => leads.find((lead) => lead.id === selectedLeadId) ?? null,
    [leads, selectedLeadId],
  );

  const visibleLeads = useMemo(() => {
    const query = search.trim().toLowerCase();
    if (!query) return leads;
    return leads.filter((lead) =>
      [lead.company_name, lead.contact_name, lead.contact_email, lead.owner]
        .join(" ")
        .toLowerCase()
        .includes(query),
    );
  }, [leads, search]);

  if (booting) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-zinc-950 text-sm text-zinc-400">
        Loading workspace…
      </div>
    );
  }

  if (!user) {
    return (
      <LoginScreen
        initialError={error}
        onAuthenticated={(authenticated) => {
          setError(null);
          setUser(authenticated);
          void refreshAll();
        }}
      />
    );
  }

  async function moveLead(leadId: number, stage: string) {
    try {
      const updated = await api.updateLead(leadId, { stage });
      setLeads((current) => current.map((lead) => (lead.id === updated.id ? updated : lead)));
      await refreshAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not move the lead.");
    }
  }

  async function dispatchNow() {
    setDispatching(true);
    try {
      const result = await api.dispatchFollowUps();
      await refreshAll();
      setError(
        result.dispatched === 0
          ? "No follow-ups are due right now."
          : `Sent ${result.dispatched} follow-up(s) — ${result.retried} retrying, ${result.failed} failed.`,
      );
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Dispatch failed.");
    } finally {
      setDispatching(false);
    }
  }

  const metrics = [
    { label: "Open leads", value: stats?.total_leads ?? 0, icon: Users, tone: "text-zinc-100" },
    {
      label: "Pipeline value",
      value: `$${(stats?.pipeline_value ?? 0).toLocaleString()}`,
      icon: TrendingUp,
      tone: "text-emerald-300",
    },
    {
      label: "Won",
      value: `$${(stats?.won_value ?? 0).toLocaleString()}`,
      icon: ShieldCheck,
      tone: "text-emerald-300",
    },
    {
      label: "Docs processed",
      value: `${stats?.documents_processed ?? 0}${stats?.documents_failed ? ` / ${stats.documents_failed} failed` : ""}`,
      icon: Bot,
      tone: "text-indigo-300",
    },
    {
      label: "Proposals sent",
      value: `${stats?.proposals_sent ?? 0}/${stats?.proposals_drafted ?? 0}`,
      icon: FileText,
      tone: "text-zinc-100",
    },
    {
      label: "Follow-ups (due)",
      value: `${stats?.scheduled_follow_ups ?? 0}${due?.due ? ` (${due.due})` : ""}`,
      icon: Zap,
      tone: due?.due ? "text-amber-300" : "text-zinc-100",
    },
    {
      label: "Workflow failures",
      value: stats?.workflow_failures ?? 0,
      icon: Workflow,
      tone: stats?.workflow_failures ? "text-rose-300" : "text-zinc-100",
    },
    {
      label: "Invoiced",
      value: `$${(stats?.invoices_total ?? 0).toLocaleString()}`,
      icon: Flame,
      tone: "text-zinc-100",
    },
  ];

  return (
    <div className="min-h-screen bg-zinc-950 text-zinc-100">
      <header className="sticky top-0 z-30 border-b border-zinc-800 bg-zinc-950/95 backdrop-blur">
        <div className="flex flex-wrap items-center justify-between gap-3 px-5 py-3">
          <div className="min-w-0">
            <h1 className="text-sm font-semibold tracking-tight">AI Internal CRM &amp; Automation</h1>
            <p className="text-[11px] text-zinc-500">
              Pipeline · document intelligence · proposals · follow-up automation
            </p>
          </div>

          <div className="flex items-center gap-2">
            <div className="hidden items-center gap-1.5 rounded-lg border border-zinc-800 bg-zinc-900 px-2 py-1.5 md:flex">
              <Search className="h-3.5 w-3.5 text-zinc-500" />
              <input
                value={search}
                onChange={(event) => setSearch(event.target.value)}
                placeholder="Search leads…"
                className="w-40 bg-transparent text-xs outline-none placeholder:text-zinc-600"
              />
            </div>

            {user.role === "admin" && (
              <button
                onClick={() => void dispatchNow()}
                disabled={dispatching}
                className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-700 bg-zinc-900 px-2.5 py-1.5 text-xs hover:bg-zinc-800 disabled:opacity-60"
                title="Send any follow-ups that are due"
              >
                <Zap className="h-3.5 w-3.5 text-amber-400" />
                {dispatching ? "Running…" : "Run automation"}
              </button>
            )}

            <button
              onClick={() => setShowUploadDocument(true)}
              className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-emerald-500"
              title="Upload a document from your PC and attach it to a lead"
            >
              <Upload className="h-3.5 w-3.5" /> Upload document
            </button>

            <button
              onClick={() => setShowNewLead(true)}
              className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-indigo-500"
            >
              <Plus className="h-3.5 w-3.5" /> New lead
            </button>

            <div className="relative">
              <button
                onClick={() => setMenuOpen((open) => !open)}
                className="flex items-center gap-1.5 rounded-lg border border-zinc-800 bg-zinc-900 px-2 py-1.5 text-xs hover:bg-zinc-800"
              >
                <span className="flex h-5 w-5 items-center justify-center rounded-full bg-indigo-600/20 text-[10px] font-semibold text-indigo-300">
                  {user.name.slice(0, 1).toUpperCase()}
                </span>
                <span className="hidden sm:inline">{user.name}</span>
                <ChevronDown className="h-3 w-3 text-zinc-500" />
              </button>

              {menuOpen && (
                <div className="absolute right-0 mt-1 w-52 overflow-hidden rounded-lg border border-zinc-800 bg-zinc-900 shadow-xl">
                  <div className="border-b border-zinc-800 px-3 py-2">
                    <div className="truncate text-xs font-medium">{user.name}</div>
                    <div className="truncate text-[10px] text-zinc-500">{user.email}</div>
                    <div className="mt-1 inline-flex rounded bg-zinc-800 px-1.5 py-0.5 text-[10px] text-zinc-300">
                      {user.role}
                    </div>
                  </div>
                  {user.role === "admin" && (
                    <button
                      onClick={() => {
                        setShowAdmin(true);
                        setMenuOpen(false);
                      }}
                      className="flex w-full items-center gap-2 px-3 py-2 text-left text-xs hover:bg-zinc-800"
                    >
                      <Settings className="h-3.5 w-3.5 text-zinc-400" /> Admin &amp; automation
                    </button>
                  )}
                  <button
                    onClick={() => logout()}
                    className="flex w-full items-center gap-2 px-3 py-2 text-left text-xs text-rose-300 hover:bg-zinc-800"
                  >
                    <LogOut className="h-3.5 w-3.5" /> Sign out
                  </button>
                </div>
              )}
            </div>
          </div>
        </div>
      </header>

      {error && (
        <div className="mx-5 mt-3 flex items-center justify-between gap-3 rounded-lg border border-amber-500/40 bg-amber-500/10 px-3 py-2 text-xs text-amber-200">
          <span>{error}</span>
          <button onClick={() => setError(null)} className="text-amber-300/70 hover:text-amber-200">
            dismiss
          </button>
        </div>
      )}

      <section className="grid grid-cols-2 gap-2 px-5 py-3 md:grid-cols-4 xl:grid-cols-8">
        {metrics.map((metric) => (
          <div key={metric.label} className="rounded-xl border border-zinc-800 bg-zinc-900/50 px-3 py-2">
            <div className="flex items-center gap-1.5 text-[10px] text-zinc-500">
              <metric.icon className="h-3 w-3" />
              {metric.label}
            </div>
            <div className={`mt-1 truncate text-base font-semibold ${metric.tone}`}>{metric.value}</div>
          </div>
        ))}
      </section>

      <main className="px-5 pb-10">
        <Board
          leads={visibleLeads}
          onSelect={(lead) => setSelectedLeadId(lead.id)}
          onMove={(leadId, stage) => void moveLead(leadId, stage)}
        />
      </main>

      {selectedLead && (
        <LeadDrawer
          lead={selectedLead}
          user={user}
          onClose={() => setSelectedLeadId(null)}
          onLeadChanged={() => void refreshAll()}
          onSessionError={() => logout("Your session expired. Please sign in again.")}
        />
      )}

      {showUploadDocument && (
        <UploadDocumentModal
          leads={leads}
          initialLeadId={selectedLeadId}
          onClose={() => setShowUploadDocument(false)}
          onUpload={async (leadId, file) => {
            await api.uploadDocument(leadId, file);
            setShowUploadDocument(false);
            await refreshAll();
            setSelectedLeadId(leadId);
          }}
        />
      )}

      {showNewLead && (
        <NewLeadModal
          onClose={() => setShowNewLead(false)}
          onCreate={async (payload) => {
            const created = await api.createLead(payload);
            setShowNewLead(false);
            await refreshAll();
            setSelectedLeadId(created.id);
          }}
        />
      )}

      {showAdmin && user.role === "admin" && (
        <AdminPanel
          currentUser={user}
          onClose={() => {
            setShowAdmin(false);
            void refreshAll();
          }}
          onSessionError={() => logout("Your session expired. Please sign in again.")}
        />
      )}
    </div>
  );
}
