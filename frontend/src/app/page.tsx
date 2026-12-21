"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  AlertTriangle,
  Bot,
  ChevronDown,
  FileText,
  Flame,
  LayoutGrid,
  LogOut,
  Plus,
  Search,
  Settings,
  ShieldCheck,
  Sparkles,
  Table2,
  TrendingUp,
  Upload,
  Users,
  Workflow,
  X,
  Zap,
} from "lucide-react";
import AccountModal from "@/components/AccountModal";
import AdminPanel from "@/components/AdminPanel";
import Board from "@/components/Board";
import LeadDrawer from "@/components/LeadDrawer";
import LeadTable from "@/components/LeadTable";
import LoginScreen from "@/components/LoginScreen";
import NewLeadModal from "@/components/NewLeadModal";
import UploadDocumentModal from "@/components/UploadDocumentModal";
import { useToast } from "@/components/Toast";
import {
  ApiError,
  UNAUTHORIZED_EVENT,
  api,
  clearSessionHint,
  getSessionExpiry,
  hasSessionCredential,
  type DashboardStats,
  type Lead,
  type User,
} from "@/lib/api";
import { fmtCurrency, initials } from "@/lib/format";

type ViewMode = "board" | "list";
const VIEW_STORAGE_KEY = "crm_view_mode";

function SidebarItem({
  active,
  icon: Icon,
  label,
  badge,
  onClick,
}: {
  active?: boolean;
  icon: typeof LayoutGrid;
  label: string;
  badge?: number;
  onClick: () => void;
}) {
  return (
    <button
      onClick={onClick}
      aria-label={label}
      aria-current={active ? "page" : undefined}
      className={`flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2 text-xs font-medium transition ${
        active
          ? "bg-white/[0.08] text-white shadow-sm"
          : "text-zinc-400 hover:bg-white/[0.04] hover:text-zinc-200"
      }`}
    >
      <Icon className={`h-4 w-4 ${active ? "text-indigo-300" : "text-zinc-500"}`} />
      <span className="flex-1 text-left">{label}</span>
      {badge !== undefined && (
        <span className="rounded-full bg-white/[0.06] px-1.5 py-px text-[10px] tabular-nums text-zinc-400">
          {badge}
        </span>
      )}
    </button>
  );
}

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
  const [showAccount, setShowAccount] = useState(false);
  const [search, setSearch] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [dispatching, setDispatching] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);
  const [view, setView] = useState<ViewMode>("board");
  const [initialLoading, setInitialLoading] = useState(true);
  const searchRef = useRef<HTMLInputElement>(null);
  const toast = useToast();

  useEffect(() => {
    const stored = window.localStorage.getItem(VIEW_STORAGE_KEY);
    if (stored === "board" || stored === "list") setView(stored);
  }, []);

  const changeView = useCallback((next: ViewMode) => {
    setView(next);
    window.localStorage.setItem(VIEW_STORAGE_KEY, next);
  }, []);

  const logout = useCallback((message?: string) => {
    // Clear the cookie server-side as well as the in-memory UI state.
    void api.logout().catch(() => undefined);
    clearSessionHint();
    setUser(null);
    setLeads([]);
    setStats(null);
    setSelectedLeadId(null);
    setShowAdmin(false);
    setShowAccount(false);
    setMenuOpen(false);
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
    } finally {
      setInitialLoading(false);
    }
  }, [logout]);

  const handleSessionError = useCallback(
    () => logout("Your session expired. Please sign in again."),
    [logout],
  );
  const handleLeadChanged = useCallback(() => {
    void refreshAll();
  }, [refreshAll]);

  useEffect(() => {
    async function bootstrap() {
      if (!hasSessionCredential()) {
        setBooting(false);
        return;
      }
      try {
        const me = await api.me();
        setUser(me);
        await api.ensureCsrfToken();
        await refreshAll();
      } catch (err) {
        if (err instanceof ApiError && (err.status === 401 || err.status === 403)) {
          clearSessionHint();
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

  // The API answers 401 for expired or revoked tokens; handle it once here so
  // every request path ends in a clean sign-in instead of a broken screen.
  useEffect(() => {
    const onUnauthorized = () => logout("Your session expired. Please sign in again.");
    window.addEventListener(UNAUTHORIZED_EVENT, onUnauthorized);
    return () => window.removeEventListener(UNAUTHORIZED_EVENT, onUnauthorized);
  }, [logout]);

  // Warn shortly before the token expires instead of failing mid-task.
  useEffect(() => {
    if (!user) return;
    let warnedFor: number | null = null;
    const check = () => {
      const expiry = getSessionExpiry();
      if (!expiry) return;
      const remaining = expiry - Date.now();
      if (remaining <= 0) {
        logout("Your session expired. Please sign in again.");
        return;
      }
      if (remaining <= 5 * 60_000 && warnedFor !== expiry) {
        warnedFor = expiry;
        const minutes = Math.max(1, Math.round(remaining / 60_000));
        toast.info(
          "Session ending soon",
          `You will be signed out in about ${minutes} minute${minutes === 1 ? "" : "s"}. Save your work.`,
        );
      }
    };
    check();
    const timer = window.setInterval(check, 30_000);
    return () => window.clearInterval(timer);
  }, [user, logout, toast]);

  // Single-key shortcuts that stay out of the way while typing.
  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if (event.metaKey || event.ctrlKey || event.altKey) return;
      const target = event.target as HTMLElement | null;
      const typing =
        !!target &&
        (target.tagName === "INPUT" ||
          target.tagName === "TEXTAREA" ||
          target.tagName === "SELECT" ||
          target.isContentEditable);
      if (typing) return;
      if (showNewLead || showAdmin || showAccount || selectedLeadId !== null) return;

      if (event.key === "/") {
        event.preventDefault();
        searchRef.current?.focus();
      } else if (event.key.toLowerCase() === "n") {
        event.preventDefault();
        setShowNewLead(true);
      } else if (event.key === "?") {
        event.preventDefault();
        toast.info(
          "Keyboard shortcuts",
          "/ focus search · n new lead · Esc close panels · Tab cycles inside dialogs",
        );
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [showNewLead, showAdmin, showAccount, selectedLeadId, toast]);

  const selectedLead = useMemo(
    () => leads.find((lead) => lead.id === selectedLeadId) ?? null,
    [leads, selectedLeadId],
  );

  const visibleLeads = useMemo(() => {
    const query = search.trim().toLowerCase();
    if (!query) return leads;
    return leads.filter((lead) =>
      [lead.company_name, lead.contact_name, lead.contact_email, lead.owner, lead.source]
        .join(" ")
        .toLowerCase()
        .includes(query),
    );
  }, [leads, search]);

  if (booting) {
    return (
      <div className="flex min-h-screen flex-col items-center justify-center gap-3 bg-[#09090b] text-sm text-zinc-500">
        <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-500 to-violet-600 shadow-lg shadow-indigo-950/50">
          <Sparkles className="h-4.5 w-4.5 text-white" />
        </span>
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
      toast.error("Could not move the lead", err instanceof ApiError ? err.message : undefined);
    }
  }

  async function dispatchNow() {
    setDispatching(true);
    try {
      const result = await api.dispatchFollowUps();
      await refreshAll();
      const summary = `${result.retried} retrying · ${result.failed} failed · ${result.skipped} skipped`;
      if (result.dispatched === 0) {
        toast.info("No follow-ups were due", summary);
      } else if (result.failed > 0) {
        toast.error(`Sent ${result.dispatched} follow-up(s), ${result.failed} failed`, summary);
      } else {
        toast.success(`Sent ${result.dispatched} follow-up(s)`, summary);
      }
    } catch (err) {
      toast.error("Dispatch failed", err instanceof ApiError ? err.message : undefined);
    } finally {
      setDispatching(false);
    }
  }

  const activeLeadsCount = leads.filter((lead) => lead.stage !== "won" && lead.stage !== "lost").length;

  const metrics = [
    {
      label: "Open leads",
      value: (stats?.total_leads ?? 0).toLocaleString(),
      hint: `${activeLeadsCount} active in pipeline`,
      icon: Users,
      iconTone: "bg-sky-500/15 text-sky-300",
      valueTone: "text-zinc-50",
    },
    {
      label: "Pipeline value",
      value: fmtCurrency(stats?.pipeline_value),
      hint: "Active opportunities",
      icon: TrendingUp,
      iconTone: "bg-indigo-500/15 text-indigo-300",
      valueTone: "text-zinc-50",
    },
    {
      label: "Won",
      value: fmtCurrency(stats?.won_value),
      hint: "Closed-won revenue",
      icon: ShieldCheck,
      iconTone: "bg-emerald-500/15 text-emerald-300",
      valueTone: "text-emerald-300",
    },
    {
      label: "Invoiced",
      value: fmtCurrency(stats?.invoices_total),
      hint: "Billed to clients",
      icon: Flame,
      iconTone: "bg-orange-500/15 text-orange-300",
      valueTone: "text-zinc-50",
    },
    {
      label: "Docs processed",
      value: `${stats?.documents_processed ?? 0}${stats?.documents_failed ? ` / ${stats.documents_failed} failed` : ""}`,
      hint: stats?.documents_failed ? `${stats.documents_failed} need attention` : "Extraction complete",
      icon: Bot,
      iconTone: "bg-violet-500/15 text-violet-300",
      valueTone: "text-zinc-50",
    },
    {
      label: "Proposals sent",
      value: `${stats?.proposals_sent ?? 0}/${stats?.proposals_drafted ?? 0}`,
      hint: "Sent / drafted",
      icon: FileText,
      iconTone: "bg-amber-500/15 text-amber-300",
      valueTone: "text-zinc-50",
    },
    {
      label: "Follow-ups",
      value: `${stats?.scheduled_follow_ups ?? 0}${due?.due ? ` · ${due.due} due` : ""}`,
      hint: due?.due ? "Due now — run automation" : "All scheduled",
      icon: Zap,
      iconTone: due?.due ? "bg-amber-500/15 text-amber-300" : "bg-white/[0.06] text-zinc-300",
      valueTone: due?.due ? "text-amber-300" : "text-zinc-50",
    },
    {
      label: "Workflow failures",
      value: String(stats?.workflow_failures ?? 0),
      hint: `${stats?.workflow_runs ?? 0} runs logged`,
      icon: Workflow,
      iconTone: stats?.workflow_failures
        ? "bg-rose-500/15 text-rose-300"
        : "bg-white/[0.06] text-zinc-300",
      valueTone: stats?.workflow_failures ? "text-rose-300" : "text-zinc-50",
    },
  ];

  return (
    <div className="min-h-screen bg-[#09090b] text-zinc-100">
      <div className="flex min-h-screen">
        {/* ------------------------------------------------------------ sidebar */}
        <aside className="sticky top-0 hidden h-screen w-60 shrink-0 flex-col border-r border-white/[0.06] bg-[#0b0b10] px-3 py-5 md:flex">
          <div className="flex items-center gap-2.5 px-1.5 pb-5">
            <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-500 to-violet-600 shadow-lg shadow-indigo-950/50">
              <Sparkles className="h-4.5 w-4.5 text-white" />
            </span>
            <div className="min-w-0">
              <div className="text-sm font-semibold tracking-tight">AI CRM</div>
              <div className="truncate text-[11px] text-zinc-500">Automation workspace</div>
            </div>
          </div>

          <div className="px-2.5 pb-2 text-[10px] font-semibold uppercase tracking-[0.1em] text-zinc-600">
            Workspace
          </div>
          <nav className="space-y-0.5">
            <SidebarItem
              active={view === "board"}
              icon={LayoutGrid}
              label="Pipeline"
              badge={leads.length}
              onClick={() => changeView("board")}
            />
            <SidebarItem
              active={view === "list"}
              icon={Table2}
              label="Leads"
              onClick={() => changeView("list")}
            />
          </nav>

          {user.role === "admin" && (
            <>
              <div className="mt-5 px-2.5 pb-2 text-[10px] font-semibold uppercase tracking-[0.1em] text-zinc-600">
                Automation
              </div>
              <nav className="space-y-0.5">
                <SidebarItem
                  icon={Workflow}
                  label="Runs & team"
                  badge={due?.due || undefined}
                  onClick={() => setShowAdmin(true)}
                />
              </nav>
            </>
          )}

          <div className="mt-auto space-y-3 pt-4">
            <div className="rounded-xl border border-white/[0.06] bg-white/[0.025] p-3.5">
              <div className="flex items-center gap-2 text-[11px] font-medium text-zinc-300">
                <Zap className="h-3.5 w-3.5 text-amber-300" /> Follow-ups
              </div>
              <div className="mt-1.5 flex items-baseline gap-1.5">
                <span className={`text-2xl font-semibold tabular-nums ${due?.due ? "text-amber-300" : "text-zinc-100"}`}>
                  {due?.due ?? 0}
                </span>
                <span className="text-[11px] text-zinc-500">due · {due?.scheduled ?? 0} scheduled</span>
              </div>
              {user.role === "admin" && (
                <button
                  onClick={() => setShowAdmin(true)}
                  className="mt-3 w-full rounded-lg border border-white/[0.1] bg-white/[0.04] py-1.5 text-[11px] font-medium text-zinc-200 transition hover:bg-white/[0.08]"
                >
                  Open automation
                </button>
              )}
            </div>

            <div className="flex items-center gap-2.5 rounded-xl border border-white/[0.06] px-2.5 py-2">
              <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-indigo-500/20 text-[10px] font-semibold text-indigo-300">
                {initials(user.name)}
              </span>
              <div className="min-w-0 flex-1">
                <div className="truncate text-xs font-medium">{user.name}</div>
                <div className="truncate text-[10px] text-zinc-500">{user.role}</div>
              </div>
              <button
                onClick={() => logout()}
                title="Sign out"
                aria-label="Sign out"
                className="rounded-lg p-1.5 text-zinc-500 transition hover:bg-white/[0.06] hover:text-rose-300"
              >
                <LogOut className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>
        </aside>

        {/* ------------------------------------------------------------ content */}
        <div className="flex min-w-0 flex-1 flex-col">
          <header className="sticky top-0 z-30 border-b border-white/[0.06] bg-[#09090b]/85 backdrop-blur-xl">
            <div className="flex flex-wrap items-center gap-x-3 gap-y-2.5 px-4 py-3 sm:px-6 lg:px-8">
              <div className="flex items-center gap-2.5 md:hidden">
                <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-gradient-to-br from-indigo-500 to-violet-600 shadow-lg shadow-indigo-950/50">
                  <Sparkles className="h-4 w-4 text-white" />
                </span>
                <span className="text-sm font-semibold tracking-tight">AI CRM</span>
              </div>
              <div className="hidden min-w-0 md:block">
                <h1 className="text-lg font-semibold tracking-tight">
                  {view === "board" ? "Pipeline" : "Leads"}
                </h1>
                <p className="text-xs text-zinc-500">
                  {view === "board"
                    ? "Drag leads between stages to move them through the pipeline."
                    : "Every lead with stage, value, owner and last activity."}
                </p>
              </div>

              <div className="ml-auto flex flex-wrap items-center justify-end gap-2">
                <div className="flex w-36 items-center gap-2 rounded-xl border border-white/[0.08] bg-white/[0.03] px-3 py-2 transition focus-within:border-indigo-400/60 sm:w-48">
                  <Search className="h-3.5 w-3.5 shrink-0 text-zinc-500" />
                  <input
                    ref={searchRef}
                    type="search"
                    value={search}
                    onChange={(event) => setSearch(event.target.value)}
                    placeholder="Search leads…"
                    aria-label="Search leads"
                    aria-keyshortcuts="/"
                    spellCheck={false}
                    className="w-full min-w-0 bg-transparent text-xs outline-none placeholder:text-zinc-600 [&::-webkit-search-cancel-button]:hidden"
                  />
                  {search && (
                    <button
                      onClick={() => setSearch("")}
                      className="text-zinc-500 transition hover:text-zinc-200"
                      aria-label="Clear search"
                    >
                      <X className="h-3 w-3" />
                    </button>
                  )}
                </div>

                {user.role === "admin" && (
                  <button
                    onClick={() => void dispatchNow()}
                    disabled={dispatching}
                    className="inline-flex shrink-0 items-center gap-1.5 rounded-xl border border-white/[0.08] bg-white/[0.03] px-3 py-2 text-xs font-medium text-zinc-200 transition hover:bg-white/[0.07] disabled:opacity-60"
                    title="Send any follow-ups that are due"
                  >
                    <Zap className="h-3.5 w-3.5 text-amber-300" />
                    {dispatching ? "Running…" : "Run automation"}
                  </button>
                )}

                <button
                  onClick={() => setShowUploadDocument(true)}
                  className="inline-flex shrink-0 items-center gap-1.5 rounded-xl bg-emerald-600 px-3 py-2 text-xs font-medium text-white shadow-lg shadow-emerald-950/30 transition hover:bg-emerald-500"
                  title="Upload a document from your PC and attach it to a lead"
                >
                  <Upload className="h-3.5 w-3.5" /> Upload document
                </button>

                <button
                  onClick={() => setShowNewLead(true)}
                  aria-keyshortcuts="n"
                  title="Create a new lead (n)"
                  className="inline-flex shrink-0 items-center gap-1.5 rounded-xl bg-indigo-600 px-3 py-2 text-xs font-medium text-white shadow-lg shadow-indigo-950/30 transition hover:bg-indigo-500"
                >
                  <Plus className="h-3.5 w-3.5" /> New lead
                </button>

                <div className="relative">
                  <button
                    onClick={() => setMenuOpen((open) => !open)}
                    aria-label="Account menu"
                    aria-expanded={menuOpen}
                    className="flex shrink-0 items-center gap-1.5 rounded-xl border border-white/[0.08] bg-white/[0.03] px-2 py-1.5 text-xs text-zinc-200 transition hover:bg-white/[0.07]"
                  >
                    <span className="flex h-6 w-6 items-center justify-center rounded-full bg-indigo-500/20 text-[10px] font-semibold text-indigo-300">
                      {initials(user.name)}
                    </span>
                    <span className="hidden xl:inline">{user.name}</span>
                    <ChevronDown className="h-3 w-3 text-zinc-500" />
                  </button>

                  {menuOpen && (
                    <>
                      <div className="fixed inset-0 z-40" onClick={() => setMenuOpen(false)} />
                      <div className="absolute right-0 z-50 mt-1.5 w-56 animate-scale-in overflow-hidden rounded-xl border border-white/[0.09] bg-[#111117] shadow-2xl shadow-black/50">
                        <div className="border-b border-white/[0.06] px-3.5 py-3">
                          <div className="truncate text-xs font-medium">{user.name}</div>
                          <div className="truncate text-[10px] text-zinc-500">{user.email}</div>
                          <div className="mt-1.5 inline-flex rounded-md bg-white/[0.06] px-1.5 py-0.5 text-[10px] capitalize text-zinc-300">
                            {user.role}
                          </div>
                        </div>
                        {user.role === "admin" && (
                          <button
                            onClick={() => {
                              setShowAdmin(true);
                              setMenuOpen(false);
                            }}
                            className="flex w-full items-center gap-2 px-3.5 py-2.5 text-left text-xs text-zinc-300 transition hover:bg-white/[0.05]"
                          >
                            <Settings className="h-3.5 w-3.5 text-zinc-400" /> Admin &amp; automation
                          </button>
                        )}
                        <button
                          onClick={() => {
                            setShowAccount(true);
                            setMenuOpen(false);
                          }}
                          className="flex w-full items-center gap-2 border-t border-white/[0.06] px-3.5 py-2.5 text-left text-xs text-zinc-300 transition hover:bg-white/[0.05]"
                        >
                          <ShieldCheck className="h-3.5 w-3.5 text-zinc-400" /> Account &amp; security
                        </button>
                        <button
                          onClick={() => logout()}
                          className="flex w-full items-center gap-2 border-t border-white/[0.06] px-3.5 py-2.5 text-left text-xs text-rose-300 transition hover:bg-white/[0.05]"
                        >
                          <LogOut className="h-3.5 w-3.5" /> Sign out
                        </button>
                      </div>
                    </>
                  )}
                </div>
              </div>
            </div>
          </header>

          <main id="workspace" className="flex-1 px-4 pb-12 pt-5 sm:px-6 lg:px-8">
            {error && (
              <div
                role="alert"
                className="mb-4 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-amber-500/30 bg-amber-500/10 px-3.5 py-2.5 text-xs text-amber-200"
              >
                <span className="flex min-w-0 items-start gap-2">
                  <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                  <span className="min-w-0">{error}</span>
                </span>
                <span className="flex shrink-0 items-center gap-1">
                  <button
                    onClick={() => {
                      setError(null);
                      setInitialLoading(true);
                      void refreshAll();
                    }}
                    className="rounded-md px-2 py-0.5 font-medium text-amber-200 transition hover:bg-amber-500/15"
                  >
                    Retry
                  </button>
                  <button
                    onClick={() => setError(null)}
                    className="rounded-md px-1.5 py-0.5 text-amber-300/70 transition hover:bg-amber-500/10 hover:text-amber-200"
                  >
                    Dismiss
                  </button>
                </span>
              </div>
            )}

            <section className="grid grid-cols-2 gap-3 md:grid-cols-4">
              {metrics.map((metric) => (
                <div
                  key={metric.label}
                  className="rounded-2xl border border-white/[0.06] bg-gradient-to-b from-white/[0.04] to-white/[0.01] px-4 py-3.5 transition hover:border-white/[0.12]"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="min-w-0 text-[11px] font-medium text-zinc-500">
                      {metric.label}
                    </span>
                    <span className={`flex h-7 w-7 shrink-0 items-center justify-center rounded-lg ${metric.iconTone}`}>
                      <metric.icon className="h-3.5 w-3.5" />
                    </span>
                  </div>
                  <div className={`mt-2 truncate text-2xl font-semibold tabular-nums tracking-tight ${metric.valueTone}`}>
                    {metric.value}
                  </div>
                  <div className="mt-0.5 truncate text-[11px] text-zinc-500">{metric.hint}</div>
                </div>
              ))}
            </section>

            <div className="mb-4 mt-6 flex flex-wrap items-center justify-between gap-3">
              <div className="flex flex-wrap items-center gap-2 text-xs text-zinc-500">
                <span>
                  <span className="font-medium text-zinc-200">{visibleLeads.length}</span> of {leads.length}{" "}
                  lead{leads.length === 1 ? "" : "s"}
                </span>
                {search.trim() && (
                  <span className="rounded-full bg-white/[0.06] px-2 py-0.5 text-[11px] text-zinc-400">
                    matching “{search.trim()}”
                  </span>
                )}
              </div>

              <div className="flex items-center gap-1 rounded-xl border border-white/[0.08] bg-white/[0.03] p-1">
                <button
                  onClick={() => changeView("board")}
                  aria-pressed={view === "board"}
                  className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                    view === "board"
                      ? "bg-white/[0.09] text-white shadow-sm"
                      : "text-zinc-400 hover:text-zinc-200"
                  }`}
                >
                  <LayoutGrid className="h-3.5 w-3.5" /> Board
                </button>
                <button
                  onClick={() => changeView("list")}
                  aria-pressed={view === "list"}
                  className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                    view === "list"
                      ? "bg-white/[0.09] text-white shadow-sm"
                      : "text-zinc-400 hover:text-zinc-200"
                  }`}
                >
                  <Table2 className="h-3.5 w-3.5" /> List
                </button>
              </div>
            </div>

            {initialLoading && leads.length === 0 ? (
              <div
                aria-hidden="true"
                className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4"
                data-testid="board-skeleton"
              >
                {Array.from({ length: 4 }).map((_, column) => (
                  <div
                    key={column}
                    className="space-y-2 rounded-2xl border border-white/[0.06] bg-white/[0.02] p-3"
                  >
                    <div className="skeleton h-3 w-24" />
                    <div className="skeleton h-16 w-full" />
                    <div className="skeleton h-16 w-full" />
                  </div>
                ))}
              </div>
            ) : leads.length === 0 ? (
              <div className="flex flex-col items-center justify-center rounded-2xl border border-dashed border-white/[0.1] bg-white/[0.015] px-6 py-20 text-center">
                <span className="flex h-12 w-12 items-center justify-center rounded-2xl bg-indigo-500/15 text-indigo-300">
                  <Users className="h-5 w-5" />
                </span>
                <h2 className="mt-4 text-base font-semibold tracking-tight">No leads yet</h2>
                <p className="mt-1 max-w-sm text-xs leading-relaxed text-zinc-500">
                  Create your first lead to start building the pipeline — then upload a brief or RFP
                  to let the AI extract requirements and draft a proposal.
                </p>
                <button
                  onClick={() => setShowNewLead(true)}
                  className="mt-5 inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 px-4 py-2 text-sm font-medium text-white shadow-lg shadow-indigo-950/40 transition hover:bg-indigo-500"
                >
                  <Plus className="h-4 w-4" /> Create your first lead
                </button>
              </div>
            ) : visibleLeads.length === 0 ? (
              <div className="flex flex-col items-center justify-center rounded-2xl border border-dashed border-white/[0.1] bg-white/[0.015] px-6 py-16 text-center">
                <span className="flex h-11 w-11 items-center justify-center rounded-2xl bg-white/[0.04] text-zinc-400">
                  <Search className="h-4.5 w-4.5" />
                </span>
                <h2 className="mt-4 text-sm font-semibold">No leads match “{search.trim()}”</h2>
                <p className="mt-1 text-xs text-zinc-500">Try a different company, contact, owner or source.</p>
                <button
                  onClick={() => setSearch("")}
                  className="mt-4 rounded-lg border border-white/[0.1] bg-white/[0.04] px-3.5 py-1.5 text-xs text-zinc-200 transition hover:bg-white/[0.08]"
                >
                  Clear search
                </button>
              </div>
            ) : view === "board" ? (
              <Board
                leads={visibleLeads}
                onSelect={(lead) => setSelectedLeadId(lead.id)}
                onMove={(leadId, stage) => void moveLead(leadId, stage)}
              />
            ) : (
              <LeadTable leads={visibleLeads} onSelect={(lead) => setSelectedLeadId(lead.id)} />
            )}
          </main>
        </div>
      </div>

      {selectedLead && (
        <LeadDrawer
          lead={selectedLead}
          user={user}
          onClose={() => setSelectedLeadId(null)}
          onLeadChanged={handleLeadChanged}
          onSessionError={handleSessionError}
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
            toast.success(
              "Document uploaded",
              `${file.name} is being processed — requirements will appear in a moment.`,
            );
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
            toast.success("Lead created", `${created.company_name} is in the pipeline.`);
          }}
        />
      )}

      {showAccount && (
        <AccountModal
          user={user}
          onClose={() => setShowAccount(false)}
          onPasswordChanged={(nextUser) => {
            setUser(nextUser);
            setError(null);
            void refreshAll();
          }}
          onSignedOutEverywhere={() => {
            logout("You signed out of every device. Please sign in again.");
          }}
          onSessionError={handleSessionError}
        />
      )}

      {showAdmin && user.role === "admin" && (
        <AdminPanel
          currentUser={user}
          onClose={() => {
            setShowAdmin(false);
            void refreshAll();
          }}
          onSessionError={handleSessionError}
        />
      )}
    </div>
  );
}
