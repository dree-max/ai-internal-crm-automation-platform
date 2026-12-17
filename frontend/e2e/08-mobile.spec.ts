import { expect, test } from "@playwright/test";
import { adminToken, apiEnsureLead, loginUI } from "./helpers";

test.describe("mobile layout (390x844)", () => {
  test.use({ viewport: { width: 390, height: 844 } });

  test.beforeAll(async ({ request }) => {
    const token = await adminToken(request);
    await apiEnsureLead(request, token, {
      company_name: "Mobile Seed Co",
      contact_name: "Mia Mobile",
      contact_email: "mia@mobile-seed.example.com",
      estimated_value: 7500,
    });
  });

  test("sign in, open a lead, use modals and admin panel on a small screen", async ({ page }) => {
    await loginUI(page);

    // Sidebar is hidden; the mobile brand bar shows in the header.
    await expect(page.getByRole("button", { name: "Runs & team", exact: true })).toBeHidden();
    await expect(page.locator("header").getByText("AI CRM", { exact: true })).toBeVisible();
    await expect(page.getByRole("button", { name: "New lead", exact: true })).toBeVisible();
    await expect(page.getByTestId("stage-new_lead")).toBeVisible();

    // Lead drawer is full-width and usable.
    const search = page.getByPlaceholder("Search leads…");
    await search.fill("Mobile Seed Co");
    await page.locator('[data-company="Mobile Seed Co"]').first().click();
    const drawer = page.getByRole("complementary", { name: "Lead record: Mobile Seed Co" });
    await expect(drawer).toBeVisible();
    const box = await drawer.boundingBox();
    expect(box).toBeTruthy();
    expect(box!.width).toBeGreaterThanOrEqual(380);
    await expect(drawer.getByRole("button", { name: /^Documents \d+$/ })).toBeVisible();
    await drawer.getByRole("button", { name: /^Activity \d+$/ }).click();
    await drawer.getByPlaceholder("Add a note…").fill("Mobile note added from phone");
    await drawer.getByRole("button", { name: "Add", exact: true }).click();
    await expect(drawer.getByText("Mobile note added from phone")).toBeVisible();
    await drawer.getByRole("button", { name: "Close (Esc)" }).click();
    await expect(drawer).toHaveCount(0);
    await search.fill("");

    // New lead modal opens and cancels.
    await page.getByRole("button", { name: "New lead", exact: true }).click();
    const newLead = page.getByRole("dialog", { name: "Create new lead" });
    await expect(newLead).toBeVisible();
    await expect(newLead.getByLabel("Company name")).toBeVisible();
    await newLead.getByRole("button", { name: "Cancel", exact: true }).click();
    await expect(newLead).toHaveCount(0);

    // Account menu and admin panel work on mobile.
    await page.getByRole("button", { name: "Account menu" }).click();
    await expect(page.getByRole("button", { name: "Admin & automation" })).toBeVisible();
    await page.getByRole("button", { name: "Admin & automation" }).click();
    const adminDialog = page.getByRole("dialog", { name: "Admin & automation" });
    await expect(adminDialog).toBeVisible();
    await expect(adminDialog.getByTestId("email-mode")).toBeVisible({ timeout: 15_000 });
    await adminDialog.getByRole("button", { name: "Close", exact: true }).click();
    await expect(adminDialog).toHaveCount(0);

    // Sign out from the account menu.
    await page.getByRole("button", { name: "Account menu" }).click();
    await page.getByRole("button", { name: "Sign out" }).last().click();
    await expect(page.getByRole("heading", { name: "Welcome back" })).toBeVisible();
  });
});
