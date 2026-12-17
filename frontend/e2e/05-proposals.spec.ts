import { expect, test } from "@playwright/test";
import {
  SMTP_INSPECT_URL,
  adminToken,
  apiEnsureDocument,
  apiEnsureLead,
  clearSearch,
  loginUI,
  openLead,
} from "./helpers";

test.describe("proposals, sending and follow-up automation", () => {
  test.beforeAll(async ({ request }) => {
    const token = await adminToken(request);
    const lead = await apiEnsureLead(request, token, {
      company_name: "Propel Studio E2E",
      contact_name: "Peter Propel",
      contact_email: "peter@propel.example.com",
      estimated_value: 18500,
      notes: "Needs intake automation and proposal follow-ups.",
    });
    await apiEnsureDocument(request, token, lead.id, "propel_brief.txt",
      [
        "Goal: Automate proposal drafting and follow-ups.",
        "Deliverable: CRM pipeline with document extraction.",
        "Timeline: 5 weeks.",
        "Budget: $25,000 approved.",
        "Security: SSO and audit logging required.",
      ].join("\n"),
    );
  });

  test("generates, edits, approves, sends a proposal and manages follow-ups", async ({ page, request }) => {
    await loginUI(page);
    const drawer = await openLead(page, "Propel Studio E2E");

    // new_lead leads land on Documents; switch to Proposals.
    await expect(drawer.getByRole("heading", { name: "AI document processing" })).toBeVisible();
    await expect(drawer.getByText("propel_brief.txt", { exact: true })).toBeVisible();
    await drawer.getByRole("button", { name: /^Proposals \d+$/ }).click();
    await expect(drawer.getByRole("heading", { name: "Proposals" })).toBeVisible();

    // Generate a draft with custom instructions.
    await drawer.getByPlaceholder("Optional drafting instructions…").fill("Emphasize the timeline and SSO readiness.");
    await drawer.getByRole("button", { name: "Generate draft", exact: true }).click();

    const titleInput = drawer.getByLabel("Proposal title");
    const contentInput = drawer.getByLabel("Proposal content");
    await expect(titleInput).toBeVisible({ timeout: 15_000 });
    await expect(titleInput).toHaveValue(/Propel Studio E2E.*Automation Proposal/);
    await expect(drawer.getByRole("button", { name: "Approve", exact: true })).toBeVisible();
    await expect(drawer.getByLabel("Lead stage")).toHaveValue("proposal_draft");
    const originalContent = await contentInput.inputValue();
    expect(originalContent.length).toBeGreaterThan(50);

    // Edit and save -> version increments.
    await titleInput.fill("Propel Studio - Automation Proposal (E2E)");
    await contentInput.fill(`${originalContent}\n\nE2E scope note: weekly demo cadence.`);
    const save = drawer.getByRole("button", { name: "Save changes", exact: true });
    await expect(save).toBeEnabled();
    await save.click();
    await expect(drawer.getByText("v2", { exact: true })).toBeVisible({ timeout: 15_000 });
    await expect(save).toBeDisabled();

    // Approve then send.
    await drawer.getByRole("button", { name: "Approve", exact: true }).click();
    const sendButton = drawer.getByRole("button", { name: "Send", exact: true });
    await expect(sendButton).toBeVisible({ timeout: 15_000 });
    await sendButton.click();
    await expect(drawer.getByLabel("Lead stage")).toHaveValue("proposal_sent", { timeout: 15_000 });
    await expect(drawer.getByRole("button", { name: "Send", exact: true })).toHaveCount(0);
    await expect(drawer.getByRole("button", { name: /^Follow-ups 3$/ })).toBeVisible();

    // The proposal email was delivered through SMTP (local E2E sink).
    const smtpRes = await request.get(`${SMTP_INSPECT_URL}/messages`);
    expect(smtpRes.ok()).toBeTruthy();
    const messages = (await smtpRes.json()) as Array<{ to: string[]; data: string }>;
    const sent = messages.find((message) => message.to.includes("peter@propel.example.com"));
    expect(sent, "proposal email should reach the SMTP sink").toBeTruthy();
    expect(sent!.data).toContain("Subject: Propel Studio - Automation Proposal (E2E)");
    expect(sent!.data).toContain("E2E scope note: weekly demo cadence.");

    // Follow-ups tab: 3 scheduled steps, dispatch run and reply handling.
    await drawer.getByRole("button", { name: /^Follow-ups 3$/ }).click();
    await expect(drawer.getByRole("heading", { name: "Follow-up sequence" })).toBeVisible();
    await expect(drawer.getByText("Step 1")).toBeVisible();
    await expect(drawer.getByText("Step 2")).toBeVisible();
    await expect(drawer.getByText("Step 3")).toBeVisible();
    await expect(drawer.getByText("Scheduled", { exact: true })).toHaveCount(3);

    const dispatchResponse = page.waitForResponse(
      (response) => response.url().includes("/api/workflows/dispatch") && response.request().method() === "POST",
    );
    await drawer.getByRole("button", { name: "Send due now", exact: true }).click();
    expect((await dispatchResponse).ok()).toBeTruthy();

    const replyResponse = page.waitForResponse(
      (response) => response.url().includes("/follow-ups/reply") && response.request().method() === "POST",
    );
    await drawer.getByRole("button", { name: "Simulate client reply", exact: true }).click();
    expect((await replyResponse).ok()).toBeTruthy();
    await expect(drawer.getByText("Cancelled replied").first()).toBeVisible({ timeout: 15_000 });
    await expect(drawer.getByRole("button", { name: "Simulate client reply", exact: true })).toHaveCount(0);

    // Sent proposals open read-only.
    await drawer.getByRole("button", { name: /^Proposals 1$/ }).click();
    await drawer.getByRole("button", { name: /^(Review \/ edit|Editing)$/ }).first().click();
    await expect(drawer.getByLabel("Proposal content")).toBeDisabled();
    await expect(drawer.getByText("Sent proposals are locked.")).toBeVisible();

    // Close and confirm the card sits in Proposal Sent on the board.
    await page.keyboard.press("Escape");
    await expect(drawer).toHaveCount(0);
    await expect(page.locator('[data-testid="stage-proposal_sent"] [data-company="Propel Studio E2E"]')).toBeVisible();
    await clearSearch(page);
  });
});
