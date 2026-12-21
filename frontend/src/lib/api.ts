/**
 * Default to a same-origin, relative base. Next.js proxies `/api/*` to the
 * backend (see next.config.ts), so the browser never needs to reach the API
 * host directly and no CORS preflight is involved. Set NEXT_PUBLIC_API_URL
 * only when the API lives on a different public origin.
 */
const API_BASE = (process.env.NEXT_PUBLIC_API_URL || "").replace(/\/$/, "");
const TOKEN_KEY = "crm_access_token";
const SESSION_EXPIRY_KEY = "crm_session_expires_at";
const CSRF_COOKIE = "crm_csrf";
const REQUEST_TIMEOUT_MS = 30_000;
const UPLOAD_TIMEOUT_MS = 120_000;

/**
 * Cookie auth is the default whenever the API is same-origin (through the Next
 * proxy): the session lives in an HttpOnly cookie that JavaScript cannot read.
 * A cross-origin API (NEXT_PUBLIC_API_URL set) falls back to bearer tokens,
 * because SameSite cookies are not sent cross-site.
 */
export type AuthMode = "cookie" | "bearer";
export const AUTH_MODE: AuthMode =
  (process.env.NEXT_PUBLIC_AUTH_MODE as AuthMode | undefined) ??
  (process.env.NEXT_PUBLIC_API_URL ? "bearer" : "cookie");

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
    this.name = "ApiError";
  }
}

let token: string | null = null;

/** Bearer-mode only: cookie mode never stores a credential in JavaScript. */
export function getToken(): string | null {
  if (AUTH_MODE !== "bearer") return null;
  if (token) return token;
  if (typeof window !== "undefined") {
    token = window.localStorage.getItem(TOKEN_KEY);
  }
  return token;
}

export function setToken(value: string | null) {
  if (AUTH_MODE !== "bearer") return;
  token = value;
  if (typeof window === "undefined") return;
  if (value) window.localStorage.setItem(TOKEN_KEY, value);
  else window.localStorage.removeItem(TOKEN_KEY);
}

function readCookie(name: string): string | null {
  if (typeof document === "undefined") return null;
  const prefix = `${name}=`;
  const match = document.cookie.split("; ").find((row) => row.startsWith(prefix));
  return match ? decodeURIComponent(match.slice(prefix.length)) : null;
}

/** Remember when the session ends (a timestamp reveals nothing sensitive). */
export function setSessionExpiry(expiresInSeconds: number) {
  if (typeof window === "undefined") return;
  window.localStorage.setItem(SESSION_EXPIRY_KEY, String(Date.now() + expiresInSeconds * 1000));
}

/**
 * True when the app runs inside an iframe (preview pane, portal embed).
 *
 * Browsers refuse to store SameSite=Strict cookies for a framed third-party
 * document, so the API needs to know and switch to partitioned cookies.
 */
/**
 * Fallback credential, kept only in memory.
 *
 * Some embedding contexts (sandboxed frames, hardened privacy settings) refuse
 * to store any cookie at all. Rather than dead-ending the user, sign-in retries
 * over the bearer endpoint and keeps the token in a closure — never in
 * localStorage, never on disk, gone when the tab closes.
 */
let memoryToken: string | null = null;

export function isMemorySession(): boolean {
  return memoryToken !== null;
}

export function setMemoryToken(token: string | null) {
  memoryToken = token;
}

export function isEmbedded(): boolean {
  if (typeof window === "undefined") return false;
  try {
    return window.self !== window.top;
  } catch {
    // Cross-origin parent: touching window.top throws, which itself proves embedding.
    return true;
  }
}

export function clearSessionHint() {
  memoryToken = null;
  if (typeof window === "undefined") return;
  window.localStorage.removeItem(SESSION_EXPIRY_KEY);
  window.localStorage.removeItem(TOKEN_KEY);
  token = null;
}

/**
 * Whether a credential may exist. The HttpOnly cookie is invisible to
 * JavaScript, so cookie mode answers optimistically and lets /me decide.
 */
export function hasSessionCredential(): boolean {
  return AUTH_MODE === "cookie" ? true : Boolean(getToken());
}

/** Make sure the readable CSRF cookie exists before a mutating request. */
export async function ensureCsrfToken(): Promise<void> {
  if (AUTH_MODE !== "cookie" || readCookie(CSRF_COOKIE)) return;
  try {
    await request<{ csrf_token: string }>("/api/auth/csrf");
  } catch {
    /* the request path itself will surface any real problem */
  }
}

function decodeTokenPayload(value: string): Record<string, unknown> | null {
  try {
    const segment = value.split(".")[0];
    const padded = segment.replace(/-/g, "+").replace(/_/g, "/");
    const json = decodeURIComponent(
      atob(padded + "=".repeat((4 - (padded.length % 4)) % 4))
        .split("")
        .map((character) => `%${character.charCodeAt(0).toString(16).padStart(2, "0")}`)
        .join(""),
    );
    const parsed = JSON.parse(json);
    return typeof parsed === "object" && parsed !== null ? parsed : null;
  } catch {
    return null;
  }
}

/** Unix epoch (ms) at which the session expires, or null when unknown. */
export function getSessionExpiry(): number | null {
  if (AUTH_MODE === "bearer") {
    const current = getToken();
    if (!current) return null;
    const payload = decodeTokenPayload(current);
    const exp = payload?.exp;
    return typeof exp === "number" ? exp * 1000 : null;
  }
  if (typeof window === "undefined") return null;
  const stored = window.localStorage.getItem(SESSION_EXPIRY_KEY);
  const parsed = stored ? Number(stored) : NaN;
  return Number.isFinite(parsed) ? parsed : null;
}

/** Broadcast when the API rejects a request as unauthenticated (401). */
export const UNAUTHORIZED_EVENT = "crm:unauthorized";

function announceUnauthorized() {
  if (typeof window === "undefined") return;
  window.dispatchEvent(new CustomEvent(UNAUTHORIZED_EVENT));
}

// ------------------------------------------------------------------ types
export interface User {
  id: number;
  email: string;
  name: string;
  role: "admin" | "member";
  is_active: boolean;
  created_at: string;
}

export interface TokenResponse {
  access_token: string | null;
  token_type: string;
  expires_in: number;
  user: User;
}

export interface SessionResponse {
  user: User;
  expires_in: number;
}

export interface Lead {
  id: number;
  company_name: string;
  contact_name: string;
  contact_email: string;
  source: string;
  stage: string;
  estimated_value: number;
  owner: string;
  owner_id: number | null;
  notes: string;
  created_at: string;
  updated_at: string;
}

export interface Activity {
  id: number;
  lead_id: number;
  kind: string;
  summary: string;
  actor: string;
  created_at: string;
}

export interface ExtractedData {
  client_goals?: string[];
  deliverables?: string[];
  timeline_signal?: string;
  budget_signal?: string;
  technical_constraints?: string[];
  missing_details?: string[];
  summary?: string;
  citations?: string[];
}

export interface DocumentItem {
  id: number;
  lead_id: number;
  filename: string;
  status: "uploaded" | "processing" | "processed" | "failed";
  extracted_data: ExtractedData;
  missing_details: string[];
  error_message: string;
  page_count: number;
  processed_at: string | null;
  created_at: string;
}

export interface Proposal {
  id: number;
  lead_id: number;
  title: string;
  template_name: string;
  status: "draft" | "approved" | "sent" | "accepted";
  content_markdown: string;
  ai_generated: boolean;
  model_name: string;
  approved_at: string | null;
  sent_at: string | null;
  version: number;
  created_at: string;
  updated_at: string;
}

export interface FollowUp {
  id: number;
  lead_id: number;
  sequence_key: string;
  step_number: number;
  channel: string;
  subject: string;
  body: string;
  status: "scheduled" | "sent" | "cancelled_replied" | "failed";
  attempts: number;
  last_error: string;
  scheduled_for: string;
  sent_at: string | null;
  created_at: string;
}

export interface Invoice {
  id: number;
  lead_id: number;
  number: string;
  amount: number;
  status: string;
  line_items: Array<{ description?: string; quantity?: number; unit_price?: number }>;
  issued_at: string;
  due_at: string | null;
  created_at: string;
}

export interface WorkflowRun {
  id: number;
  event_name: string;
  workflow_name: string;
  lead_id: number | null;
  status: "running" | "completed" | "failed";
  payload: Record<string, unknown>;
  result: Record<string, unknown>;
  duration_ms: number;
  created_at: string;
}

export interface Subscriber {
  event_name: string;
  workflow_name: string;
}

export interface DispatchResult {
  as_of: string;
  dispatched: number;
  retried: number;
  failed: number;
  skipped: number;
  items: Array<{ follow_up_id: number; lead_id: number; status: string; detail: string }>;
}

export interface EmailDeliveryStatus {
  mode: "smtp" | "webhook" | "simulated";
  configured: boolean;
  host: string;
  port: number;
  username: string;
  from_email: string;
  use_tls: boolean;
  webhook_configured: boolean;
}

export interface EmailTestResult {
  to: string;
  delivered: boolean;
  mode: string;
  error: string;
}

export interface DashboardStats {
  total_leads: number;
  pipeline_value: number;
  won_value: number;
  documents_processed: number;
  documents_failed: number;
  proposals_drafted: number;
  proposals_sent: number;
  scheduled_follow_ups: number;
  overdue_follow_ups: number;
  workflow_runs: number;
  workflow_failures: number;
  invoices_total: number;
  stage_counts: Record<string, number>;
}

// ------------------------------------------------------------------ transport
async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  const method = (init.method ?? "GET").toUpperCase();
  const mutating = !["GET", "HEAD", "OPTIONS"].includes(method);

  if (memoryToken) {
    headers.set("Authorization", `Bearer ${memoryToken}`);
  } else if (AUTH_MODE === "bearer") {
    const current = getToken();
    if (current) headers.set("Authorization", `Bearer ${current}`);
  } else if (mutating) {
    const csrf = readCookie(CSRF_COOKIE);
    if (csrf) headers.set("X-CSRF-Token", csrf);
  }
  if (init.body && typeof init.body === "string" && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  // Tells the API to issue partitioned cookies when we are framed cross-site.
  if (AUTH_MODE === "cookie" && isEmbedded()) headers.set("X-Embed-Frame", "1");

  const timeout = init.body instanceof FormData ? UPLOAD_TIMEOUT_MS : REQUEST_TIMEOUT_MS;
  let res: Response;
  try {
    res = await fetch(`${API_BASE}${path}`, {
      ...init,
      headers,
      credentials: AUTH_MODE === "cookie" ? "include" : "same-origin",
      signal: init.signal ?? AbortSignal.timeout(timeout),
    });
  } catch (error) {
    if (error instanceof DOMException && error.name === "TimeoutError") {
      throw new ApiError(0, "The API took too long to respond. Please try again.");
    }
    throw new ApiError(0, "Cannot reach the API. Check that the backend is running.");
  }

  if (!res.ok) {
    if (
      res.status === 401 &&
      !path.startsWith("/api/auth/login") &&
      !path.startsWith("/api/auth/session")
    ) {
      announceUnauthorized();
    }
    let detail = `Request failed (${res.status})`;
    try {
      const body = await res.json();
      if (typeof body?.detail === "string") detail = body.detail;
      else if (Array.isArray(body?.detail)) detail = body.detail.map((d: { msg: string }) => d.msg).join("; ");
    } catch {
      /* non-JSON error body */
    }
    throw new ApiError(res.status, detail);
  }

  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

function json(body: unknown): RequestInit {
  return { method: "POST", body: JSON.stringify(body) };
}

// ------------------------------------------------------------------ endpoints
export const api = {
  health: () => request<{ status: string }>("/health"),

  register: (data: { email: string; name: string; password: string; role?: string }) =>
    request<User>("/api/auth/register", json(data)),
  /** Bearer-mode sign-in for scripts/API clients (returns a token). */
  login: (email: string, password: string) =>
    request<TokenResponse>("/api/auth/login", json({ email, password })),
  /** Browser sign-in: sets HttpOnly cookies and returns no credential.
   *
   * If the browser refuses to keep those cookies (a framed or locked-down
   * context), retry over the bearer endpoint and hold the token in memory so the
   * workspace still works for the life of the tab.
   */
  createSession: async (email: string, password: string) => {
    const session = await request<SessionResponse>(
      "/api/auth/session",
      json({ email, password }),
    );
    setSessionExpiry(session.expires_in);

    if (AUTH_MODE === "cookie") {
      try {
        await request<User>("/api/auth/me");
        await ensureCsrfToken();
        return session;
      } catch (error) {
        if (!(error instanceof ApiError) || error.status !== 401) throw error;
      }

      const fallback = await request<TokenResponse>("/api/auth/login", json({ email, password }));
      if (!fallback.access_token) {
        throw new ApiError(
          401,
          "This browser is blocking the session cookie and bearer sign-in is disabled on the server.",
        );
      }
      setMemoryToken(fallback.access_token);
      setSessionExpiry(fallback.expires_in);
      return session;
    }

    await ensureCsrfToken();
    return session;
  },
  logout: async () => {
    try {
      await request<void>("/api/auth/logout", { method: "POST" });
    } finally {
      clearSessionHint();
    }
  },
  logoutAll: async () => {
    try {
      await request<void>("/api/auth/logout-all", { method: "POST" });
    } finally {
      clearSessionHint();
    }
  },
  ensureCsrfToken,
  me: () => request<User>("/api/auth/me"),
  /** Rotates the password, revokes other sessions and refreshes this one. */
  changePassword: async (current_password: string, new_password: string) => {
    const result = await request<TokenResponse>("/api/auth/change-password", {
      method: "POST",
      body: JSON.stringify({ current_password, new_password }),
    });
    setSessionExpiry(result.expires_in);
    return result;
  },

  listUsers: () => request<User[]>("/api/users"),
  updateUser: (id: number, data: Partial<Pick<User, "name" | "role" | "is_active">> & { password?: string }) =>
    request<User>(`/api/users/${id}`, { method: "PATCH", body: JSON.stringify(data) }),
  deactivateUser: (id: number) => request<User>(`/api/users/${id}`, { method: "DELETE" }),

  getDashboard: () => request<DashboardStats>("/api/dashboard"),

  listLeads: (filters: { stage?: string; q?: string; limit?: number; offset?: number } = {}) => {
    const params = new URLSearchParams();
    if (filters.stage) params.set("stage", filters.stage);
    if (filters.q) params.set("q", filters.q);
    if (filters.limit) params.set("limit", String(filters.limit));
    if (filters.offset) params.set("offset", String(filters.offset));
    const suffix = params.toString();
    return request<Lead[]>(`/api/leads${suffix ? `?${suffix}` : ""}`);
  },
  createLead: (data: Partial<Lead>) => request<Lead>("/api/leads", json(data)),
  updateLead: (id: number, data: Partial<Lead>) =>
    request<Lead>(`/api/leads/${id}`, { method: "PATCH", body: JSON.stringify(data) }),
  deleteLead: (id: number) => request<void>(`/api/leads/${id}`, { method: "DELETE" }),

  listActivities: (leadId: number) => request<Activity[]>(`/api/leads/${leadId}/activities`),
  addActivity: (leadId: number, summary: string) =>
    request<Activity>(`/api/leads/${leadId}/activities`, json({ kind: "note", summary })),

  listDocuments: (leadId: number) => request<DocumentItem[]>(`/api/leads/${leadId}/documents`),
  uploadDocument: (leadId: number, file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<DocumentItem>(`/api/leads/${leadId}/documents`, { method: "POST", body: form });
  },
  reprocessDocument: (documentId: number) =>
    request<DocumentItem>(`/api/documents/${documentId}/reprocess`, { method: "POST" }),
  deleteDocument: (documentId: number) =>
    request<void>(`/api/documents/${documentId}`, { method: "DELETE" }),

  listProposals: (leadId: number) => request<Proposal[]>(`/api/leads/${leadId}/proposals`),
  generateProposal: (leadId: number, custom_instructions = "") =>
    request<Proposal>(
      `/api/leads/${leadId}/proposals/generate`,
      json({ template_name: "standard_services", custom_instructions }),
    ),
  updateProposal: (id: number, data: { title?: string; content_markdown?: string }) =>
    request<Proposal>(`/api/proposals/${id}`, { method: "PATCH", body: JSON.stringify(data) }),
  approveProposal: (id: number) => request<Proposal>(`/api/proposals/${id}/approve`, { method: "POST" }),
  sendProposal: (id: number) => request<Proposal>(`/api/proposals/${id}/send`, { method: "POST" }),

  listFollowUps: (leadId: number) => request<FollowUp[]>(`/api/leads/${leadId}/follow-ups`),
  simulateReply: (leadId: number) =>
    request<{ workflow_runs: number }>(`/api/leads/${leadId}/follow-ups/reply`, { method: "POST" }),
  listInvoices: (leadId: number) => request<Invoice[]>(`/api/leads/${leadId}/invoices`),

  listWorkflowRuns: (filters: { event_name?: string; status?: string; lead_id?: number; limit?: number } = {}) => {
    const params = new URLSearchParams();
    Object.entries(filters).forEach(([key, value]) => {
      if (value !== undefined) params.set(key, String(value));
    });
    const suffix = params.toString();
    return request<WorkflowRun[]>(`/api/workflows/runs${suffix ? `?${suffix}` : ""}`);
  },
  listSubscribers: () => request<Subscriber[]>("/api/workflows/subscribers"),
  dueFollowUps: () => request<{ due: number; scheduled: number }>("/api/workflows/dispatch/due"),
  dispatchFollowUps: (limit = 50) =>
    request<DispatchResult>("/api/workflows/dispatch", json({ limit })),

  getEmailStatus: () => request<EmailDeliveryStatus>("/api/integrations/email"),
  sendTestEmail: (to: string) => request<EmailTestResult>("/api/integrations/email/test", json({ to })),
};
