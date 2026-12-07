const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export interface Lead {
  id: number;
  company_name: string;
  contact_name: string;
  contact_email: string;
  source: string;
  stage: string;
  estimated_value: number;
  owner: string;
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

export interface DocumentItem {
  id: number;
  lead_id: number;
  filename: string;
  status: string;
  extracted_data: {
    client_goals?: string[];
    deliverables?: string[];
    timeline_signal?: string;
    budget_signal?: string;
    technical_constraints?: string[];
    missing_details?: string[];
    summary?: string;
    citations?: string[];
  };
  missing_details: string[];
  created_at: string;
}

export interface Proposal {
  id: number;
  lead_id: number;
  title: string;
  template_name: string;
  status: string;
  content_markdown: string;
  created_at: string;
}

export interface FollowUp {
  id: number;
  lead_id: number;
  step_number: number;
  channel: string;
  subject: string;
  body: string;
  status: string;
  scheduled_for: string;
}

export interface WorkflowRun {
  id: number;
  event_name: string;
  workflow_name: string;
  lead_id: number | null;
  status: string;
  created_at: string;
}

export interface DashboardStats {
  total_leads: number;
  pipeline_value: number;
  documents_processed: number;
  proposals_drafted: number;
  scheduled_follow_ups: number;
  workflow_runs: number;
  stage_counts: Record<string, number>;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, init);
  if (!res.ok) {
    const text = await res.text();
    throw new Error(text || `Request failed (${res.status})`);
  }
  return res.json() as Promise<T>;
}

export const api = {
  getDashboard: () => request<DashboardStats>("/api/dashboard"),
  listLeads: () => request<Lead[]>("/api/leads"),
  createLead: (data: Partial<Lead>) =>
    request<Lead>("/api/leads", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(data),
    }),
  updateLead: (id: number, data: Partial<Lead>) =>
    request<Lead>(`/api/leads/${id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(data),
    }),
  listActivities: (leadId: number) => request<Activity[]>(`/api/leads/${leadId}/activities`),
  addActivity: (leadId: number, summary: string) =>
    request<Activity>(`/api/leads/${leadId}/activities`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ kind: "note", summary, actor: "team" }),
    }),
  listDocuments: (leadId: number) => request<DocumentItem[]>(`/api/leads/${leadId}/documents`),
  uploadDocument: (leadId: number, file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<DocumentItem>(`/api/leads/${leadId}/documents`, { method: "POST", body: form });
  },
  listProposals: (leadId: number) => request<Proposal[]>(`/api/leads/${leadId}/proposals`),
  generateProposal: (leadId: number) =>
    request<Proposal>(`/api/leads/${leadId}/proposals/generate`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ template_name: "standard_services" }),
    }),
  sendProposal: (proposalId: number) =>
    request<Proposal>(`/api/proposals/${proposalId}/send`, { method: "POST" }),
  listFollowUps: (leadId: number) => request<FollowUp[]>(`/api/leads/${leadId}/follow-ups`),
  simulateReply: (leadId: number) =>
    request<{ workflow_runs: number }>(`/api/leads/${leadId}/follow-ups/reply`, { method: "POST" }),
  listWorkflowRuns: () => request<WorkflowRun[]>("/api/workflows/runs"),
};
