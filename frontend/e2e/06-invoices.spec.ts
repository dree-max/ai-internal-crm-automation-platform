import { expect, test } from "@playwright/test";
import { adminToken, apiEnsureLead, clearSearch, loginUI, openLead, setView } from "./helpers";

test.describe("won deals and invoices", () => {
  test.beforeAll(async ({ request }) => {
    const token = await adminToken(request);
    await apiEnsureLead(request, token, {
      company_name: "InvoiceWorks E2E",
      contact_name: "Ivy Invoice",
      contact_email: "ivy@invoiceworks.example.com",
      estimated_value: 18500,
      stage: "proposal_sent",
      notes: "Ready to close.",
    });
  });

  test("marking a lead Won generates an invoice and lands on the Invoices tab", async ({ page }) => {
    await loginUI(page);
    const drawer = await openLead(page, "InvoiceWorks E2E");

    // proposal_sent lands on Proposals.
    await expect(drawer.getByRole("heading", { name: "Proposals" })).toBeVisible();
    await expect(drawer.getByLabel("Lead stage")).toHaveValue("proposal_sent");

    await drawer.getByLabel("Lead stage").selectOption("won");
    await expect(drawer.getByLabel("Lead stage")).toHaveValue("won", { timeout: 15_000 });

    // Invoice workflow created the invoice and the drawer switched to Invoices.
    await expect(drawer.getByRole("button", { name: /^Invoices 1$/ })).toBeVisible({ timeout: 15_000 });
    await expect(drawer.getByRole("heading", { name: /Invoices/ })).toBeVisible();
    await expect(drawer.getByText(/INV-\d{4}-/).first()).toBeVisible();
    await expect(drawer.getByText("$18,500").first()).toBeVisible();
    await expect(drawer.getByText("Draft", { exact: true })).toBeVisible();

    await page.keyboard.press("Escape");
    await expect(drawer).toHaveCount(0);
    await expect(page.locator('[data-testid="stage-won"] [data-company="InvoiceWorks E2E"]')).toBeVisible();
    await clearSearch(page);

    // Re-opening the won lead from the list lands directly on Invoices.
    await setView(page, "List");
    const wonDrawer = await openLead(page, "InvoiceWorks E2E");
    await expect(wonDrawer.getByText(/INV-\d{4}-/).first()).toBeVisible({ timeout: 15_000 });
    await expect(wonDrawer.getByLabel("Lead stage")).toHaveValue("won");
    await page.keyboard.press("Escape");
    await expect(wonDrawer).toHaveCount(0);
  });
});
