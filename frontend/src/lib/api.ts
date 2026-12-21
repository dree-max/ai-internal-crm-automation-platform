/**
 * Default to a same-origin, relative base. Next.js proxies `/api/*` to the
 * backend (see next.config.ts), so the browser never needs to reach the API
 * host directly and no CORS preflight is involved. Set NEXT_PUBLIC_API_URL
 * only when the API lives on a different public origin.
 */
const API_BASE = (process.env.NEXT_PUBLIC_API_URL || "").replace(/\/$/, "");
const TOKEN_KEY = "crm_access_token";
const REQUEST_TIMEOUT_MS = 30_000;
const UPLOAD_TIMEOUT_MS = 120_000;

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
    this.name = "ApiError";
  }
}

let token: string | null = null;

export function getToken(): string | null {
  if (token) return token;
  if (typeof window !== "undefined") {
    token = window.localStorage.getItem(TOKEN_KEY);
  }
  return token;
}

export function setToken(value: string | null) {
  token = value;
  if (typeof window === "undefined") return;
  if (value) window.localStorage.setItem(TOKEN_KEY, value);
  else window.localStorage.removeItem(TOKEN_KEY);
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

/** Unix epoch (ms) at which the stored token expires, or null when unknown. */
export function getTokenExpiry(): number | null {
  const current = getToken();
  if (!current) return null;
  const payload = decodeTokenPayload(current);
  const exp = payload?.exp;
  return typeof exp === "number" ? exp * 1000 : null;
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
  access_token: string;
  token_type: string;
  expires_in: number;
  user: User;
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
  const current = getToken();
  if (current) headers.set("Authorization", `Bearer ${current}`);
  if (init.body && typeof init.body === "string" && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const timeout = init.body instanceof FormData ? UPLOAD_TIMEOUT_MS : REQUEST_TIMEOUT_MS;
  let res: Response;
  try {
    res = await fetch(`${API_BASE}${path}`, {
      ...init,
      headers,
      signal: init.signal ?? AbortSignal.timeout(timeout),
    });
  } catch (error) {
    if (error instanceof DOMException && error.name === "TimeoutError") {
      throw new ApiError(0, "The API took too long to respond. Please try again.");
    }
    throw new ApiError(0, "Cannot reach the API. Check that the backend is running.");
  }

  if (!res.ok) {
    if (res.status === 401 && !path.startsWith("/api/auth/login")) {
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
  login: (email: string, password: string) =>
    request<TokenResponse>("/api/auth/login", json({ email, password })),
  me: () => request<User>("/api/auth/me"),
  /** Rotates the password, revokes other sessions and returns a fresh token. */
  changePassword: (current_password: string, new_password: string) =>
    request<TokenResponse>(
      "/api/auth/change-password",
      json({ current_password, new_password }),
    ),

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
