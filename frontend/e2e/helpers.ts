import { expect, type APIRequestContext, type Page } from "@playwright/test";

export const API_URL = process.env.E2E_API_URL || "http://127.0.0.1:8010";
export const SMTP_INSPECT_URL = process.env.E2E_SMTP_INSPECT_URL || "http://127.0.0.1:2526";

export const ADMIN = {
  email: process.env.E2E_ADMIN_EMAIL || "admin@e2e.example.com",
  password: "E2EPass123!",
  name: "E2E Admin",
};

/** Log in through the real UI and wait for the workspace shell. */
export async function loginUI(page: Page, email: string = ADMIN.email, password: string = ADMIN.password) {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Welcome back" })).toBeVisible();
  await page.getByPlaceholder("you@company.com").fill(email);
  await page.getByPlaceholder("At least 8 characters").fill(password);
  await page.locator('form button[type="submit"]').click();
  await expect(page.getByRole("button", { name: "New lead", exact: true })).toBeVisible({ timeout: 15_000 });
  await expect(page.getByRole("button", { name: "Upload document", exact: true })).toBeVisible();
}

/** Get an admin access token from the API (admin is created by bootstrap.setup.ts). */
export async function adminToken(request: APIRequestContext): Promise<string> {
  const res = await request.post(`${API_URL}/api/auth/login`, {
    data: { email: ADMIN.email, password: ADMIN.password },
  });
  expect(res.ok(), `admin login failed: ${res.status()} ${await res.text()}`).toBeTruthy();
  const body = await res.json();
  return body.access_token as string;
}

function authHeaders(token: string) {
  return { Authorization: `Bearer ${token}` };
}

export async function apiCreateLead(
  request: APIRequestContext,
  token: string,
  payload: Partial<{
    company_name: string;
    contact_name: string;
    contact_email: string;
    source: string;
    stage: string;
    estimated_value: number;
    notes: string;
  }>,
) {
  const res = await request.post(`${API_URL}/api/leads`, {
    headers: authHeaders(token),
    data: payload,
  });
  expect(res.status(), `create lead failed: ${await res.text()}`).toBe(201);
  return res.json();
}

/**
 * Idempotent seed helper: Playwright restarts a worker after a failed test and
 * re-runs `beforeAll`, so check whether the company already exists first.
 */
export async function apiEnsureLead(
  request: APIRequestContext,
  token: string,
  payload: Partial<{
    company_name: string;
    contact_name: string;
    contact_email: string;
    source: string;
    stage: string;
    estimated_value: number;
    notes: string;
  }>,
) {
  const company = payload.company_name ?? "";
  const res = await request.get(`${API_URL}/api/leads?q=${encodeURIComponent(company)}&limit=100`, {
    headers: authHeaders(token),
  });
  expect(res.ok(), `list leads failed: ${await res.text()}`).toBeTruthy();
  const existing = (await res.json()) as Array<{ id: number; company_name: string }>;
  const match = existing.find((lead) => lead.company_name === company);
  if (match) return match;
  return apiCreateLead(request, token, payload);
}

export async function apiUploadDocument(
  request: APIRequestContext,
  token: string,
  leadId: number,
  filename: string,
  content: string,
  mimeType = "text/plain",
) {
  const res = await request.post(`${API_URL}/api/leads/${leadId}/documents`, {
    headers: authHeaders(token),
    multipart: {
      file: { name: filename, mimeType, buffer: Buffer.from(content, "utf8") },
    },
  });
  expect(res.status(), `upload document failed: ${await res.text()}`).toBe(201);
  return res.json();
}

export async function apiEnsureDocument(
  request: APIRequestContext,
  token: string,
  leadId: number,
  filename: string,
  content: string,
) {
  const res = await request.get(`${API_URL}/api/leads/${leadId}/documents`, {
    headers: authHeaders(token),
  });
  expect(res.ok(), `list documents failed: ${await res.text()}`).toBeTruthy();
  const existing = (await res.json()) as Array<{ filename: string }>;
  if (existing.some((document) => document.filename === filename)) {
    return existing.find((document) => document.filename === filename);
  }
  return apiUploadDocument(request, token, leadId, filename, content);
}

export async function apiUpdateLead(
  request: APIRequestContext,
  token: string,
  leadId: number,
  data: Record<string, unknown>,
) {
  const res = await request.patch(`${API_URL}/api/leads/${leadId}`, {
    headers: authHeaders(token),
    data,
  });
  expect(res.ok(), `update lead failed: ${await res.text()}`).toBeTruthy();
  return res.json();
}

export async function clearSearch(page: Page) {
  const search = page.getByPlaceholder("Search leads…");
  if ((await search.inputValue()) !== "") {
    await search.fill("");
  }
}

/** Search the workspace for a company and click its card/row to open the drawer. */
export async function openLead(page: Page, company: string) {
  const search = page.getByPlaceholder("Search leads…");
  await search.fill(company);
  const target = page.locator(`[data-company="${company}"]`).first();
  await expect(target).toBeVisible();
  await target.click();
  const drawer = page.getByRole("complementary", { name: `Lead record: ${company}` });
  await expect(drawer).toBeVisible();
  return drawer;
}

export async function setView(page: Page, view: "Board" | "List") {
  await page.getByRole("button", { name: view, exact: true }).click();
  await expect(page.getByRole("button", { name: view, exact: true })).toHaveAttribute("aria-pressed", "true");
}
