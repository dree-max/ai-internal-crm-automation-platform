import { expect, test } from "@playwright/test";
import { SMTP_INSPECT_URL, adminToken, apiEnsureDocument, apiEnsureLead, loginUI } from "./helpers";

test.describe("admin and automation panel", () => {
  test.beforeAll(async ({ request }) => {
    const token = await adminToken(request);
    const lead = await apiEnsureLead(request, token, {
      company_name: "Admin Runs E2E",
      contact_name: "Avery Admin",
      contact_email: "avery@admin-runs.example.com",
      estimated_value: 6000,
      notes: "Seeds a document workflow run for the admin panel spec.",
    });
    await apiEnsureDocument(
      request,
      token,
      lead.id,
      "admin_runs_brief.txt",
      "Goal: verify workflow runs appear in the admin panel.\nBudget: $8,000.",
    );
  });

  test("email delivery status, test email, team management and automation runs", async ({ page, request }) => {
    await loginUI(page);
    await page.getByRole("button", { name: "Runs & team", exact: true }).click();
    const dialog = page.getByRole("dialog", { name: "Admin & automation" });
    await expect(dialog).toBeVisible();
    await expect(dialog.getByRole("heading", { name: "Admin & automation" })).toBeVisible();

    // Email delivery reflects the configured SMTP transport (no secrets shown).
    await expect(dialog.getByTestId("email-mode")).toHaveText("SMTP · 127.0.0.1:2525", { timeout: 15_000 });
    await expect(dialog.getByText(/Proposal sends and follow-ups go out via 127\.0\.0\.1:2525/)).toBeVisible();

    // Send a real test email through the API + SMTP sink.
    await dialog.getByLabel("Test email recipient").fill("admin@e2e.example.com");
    await dialog.getByRole("button", { name: "Send test email", exact: true }).click();
    await expect(dialog.getByTestId("email-test-result")).toContainText(
      "Test email delivered to admin@e2e.example.com via SMTP.",
    );

    const smtpRes = await request.get(`${SMTP_INSPECT_URL}/messages`);
    expect(smtpRes.ok()).toBeTruthy();
    const messages = (await smtpRes.json()) as Array<{ to: string[]; data: string }>;
    const testMessage = messages.find((message) => message.to.includes("admin@e2e.example.com"));
    expect(testMessage, "test email should reach the SMTP sink").toBeTruthy();
    expect(testMessage!.data).toContain("Subject: AI CRM email delivery test");

    // Invite a teammate.
    await dialog.getByRole("button", { name: "Add teammate", exact: true }).click();
    await dialog.getByPlaceholder("Full name").fill("Teammate E2E");
    await dialog.getByPlaceholder("Email", { exact: true }).fill("teammate.e2e@example.com");
    await dialog.getByPlaceholder("Temporary password (8+)").fill("TeammatePass123!");
    await dialog.getByRole("button", { name: "Create account", exact: true }).click();

    const teammateRow = dialog.getByTestId("user-row-teammate.e2e@example.com");
    await expect(teammateRow).toBeVisible({ timeout: 15_000 });
    await expect(teammateRow.getByText("Teammate E2E")).toBeVisible();
    await expect(dialog.getByRole("heading", { name: /Team access \(2\)/ })).toBeVisible();

    // Promote, demote, then deactivate the teammate.
    await teammateRow.locator("select").selectOption("admin");
    await expect(teammateRow.locator("select")).toHaveValue("admin", { timeout: 15_000 });
    await teammateRow.locator("select").selectOption("member");
    await expect(teammateRow.locator("select")).toHaveValue("member", { timeout: 15_000 });
    await teammateRow.locator('button[title="Deactivate"]').click();
    await expect(teammateRow.getByText("inactive", { exact: true })).toBeVisible({ timeout: 15_000 });
    await expect(teammateRow.locator('button[title="Deactivate"]')).toHaveCount(0);

    // The current admin cannot be demoted or deactivated from the UI.
    const selfRow = dialog.getByTestId("user-row-admin@e2e.example.com");
    await expect(selfRow.locator("select")).toBeDisabled();
    await expect(selfRow.locator('button[title="Deactivate"]')).toHaveCount(0);

    // Automation: registered workflows, dispatcher and recent runs.
    await expect(dialog.getByText(/→ ai_document_extraction/).first()).toBeVisible();
    await expect(dialog.getByText(/→ invoice_generation/).first()).toBeVisible();
    const runs = dialog.getByTestId("workflow-runs");
    await expect(runs.getByText("document.uploaded").first()).toBeVisible({ timeout: 15_000 });
    await expect(runs.getByText("completed", { exact: true }).first()).toBeVisible();

    await dialog.getByRole("button", { name: "Run follow-up dispatcher", exact: true }).click();
    await expect(dialog.getByText(/Sent \d+ · retried \d+ · failed \d+ · skipped \d+/)).toBeVisible({
      timeout: 15_000,
    });

    await dialog.getByRole("button", { name: "Close", exact: true }).click();
    await expect(dialog).toHaveCount(0);

    // Escape also closes the panel.
    await page.getByRole("button", { name: "Runs & team", exact: true }).click();
    await expect(dialog).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(dialog).toHaveCount(0);
  });
});
