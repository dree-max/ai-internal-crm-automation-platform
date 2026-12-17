import { expect, test } from "@playwright/test";
import { adminToken, apiEnsureLead, clearSearch, loginUI, setView } from "./helpers";

test.describe("app shell, dashboard and views", () => {
  test.beforeAll(async ({ request }) => {
    const token = await adminToken(request);
    await apiEnsureLead(request, token, {
      company_name: "Shell Seed Co",
      contact_name: "Sam Seed",
      contact_email: "sam@shell-seed.example.com",
      source: "website",
      estimated_value: 15000,
      notes: "Seed lead for shell tests.",
    });
  });

  test("renders all KPI cards, the sidebar, board columns and view toggle", async ({ page }) => {
    await loginUI(page);

    const kpis = page.locator("main section").first();
    for (const label of [
      "Open leads",
      "Pipeline value",
      "Won",
      "Invoiced",
      "Docs processed",
      "Proposals sent",
      "Follow-ups",
      "Workflow failures",
    ]) {
      await expect(kpis.getByText(label, { exact: true })).toBeVisible();
    }
    await expect(kpis.getByText("$15,000").first()).toBeVisible();

    await expect(page.getByRole("button", { name: "Pipeline", exact: true })).toHaveAttribute("aria-current", "page");
    await expect(page.getByRole("button", { name: "Leads", exact: true })).toBeVisible();
    await expect(page.getByRole("button", { name: "Runs & team", exact: true })).toBeVisible();

    for (const stage of ["new_lead", "qualified", "doc_review", "proposal_draft", "proposal_sent", "won", "lost"]) {
      await expect(page.getByTestId(`stage-${stage}`)).toBeVisible();
    }
    await expect(page.locator('[data-company="Shell Seed Co"]').first()).toBeVisible();
    await expect(page.getByText("Drop a lead here").first()).toBeVisible();

    // Header actions.
    await expect(page.getByRole("button", { name: "Upload document", exact: true })).toBeVisible();
    await expect(page.getByRole("button", { name: "New lead", exact: true })).toBeVisible();
    await expect(page.getByRole("button", { name: /Run automation/ })).toBeVisible();
  });

  test("Board/List toggle works, survives reload and syncs with the sidebar", async ({ page }) => {
    await loginUI(page);
    await setView(page, "List");

    await expect(page.getByRole("table")).toBeVisible();
    for (const header of ["Company", "Stage", "Value", "Updated"]) {
      await expect(page.getByRole("button", { name: header, exact: true })).toBeVisible();
    }
    await expect(page.locator('[data-company="Shell Seed Co"]').first()).toBeVisible();

    // Persisted in localStorage across reload.
    await page.reload();
    await expect(page.getByRole("button", { name: "New lead", exact: true })).toBeVisible();
    await expect(page.getByRole("button", { name: "List", exact: true })).toHaveAttribute("aria-pressed", "true");
    await expect(page.getByRole("table")).toBeVisible();
    await expect(page.getByRole("heading", { name: "Leads", exact: true })).toBeVisible();

    // Sidebar switches the same view state.
    await page.getByRole("button", { name: "Pipeline", exact: true }).click();
    await expect(page.getByRole("button", { name: "Board", exact: true })).toHaveAttribute("aria-pressed", "true");
    await expect(page.getByRole("heading", { name: "Pipeline", exact: true })).toBeVisible();
    await expect(page.getByTestId("stage-new_lead")).toBeVisible();

    await page.getByRole("button", { name: "Leads", exact: true }).click();
    await expect(page.getByRole("table")).toBeVisible();
    await expect(page.getByRole("heading", { name: "Leads", exact: true })).toBeVisible();

    await page.reload();
    await expect(page.getByRole("button", { name: "New lead", exact: true })).toBeVisible();
    await expect(page.getByRole("button", { name: "List", exact: true })).toHaveAttribute("aria-pressed", "true");

    await setView(page, "Board");
    await page.reload();
    await expect(page.getByRole("button", { name: "New lead", exact: true })).toBeVisible();
    await expect(page.getByRole("button", { name: "Board", exact: true })).toHaveAttribute("aria-pressed", "true");
  });

  test("search filters leads, shows an empty state and clears from both locations", async ({ page }) => {
    await loginUI(page);
    const search = page.getByPlaceholder("Search leads…");

    await search.fill("zzzz-no-such-lead");
    await expect(page.getByRole("heading", { name: /No leads match/ })).toBeVisible();
    await expect(page.locator('[data-company="Shell Seed Co"]')).toHaveCount(0);
    await page.getByRole("button", { name: "Clear search", exact: true }).last().click();
    await expect(search).toHaveValue("");
    await expect(page.locator('[data-company="Shell Seed Co"]').first()).toBeVisible();

    await search.fill("Shell Seed");
    await expect(page.locator('[data-company="Shell Seed Co"]').first()).toBeVisible();
    await expect(page.getByText(/matching/)).toBeVisible();
    await page.getByRole("button", { name: "Clear search", exact: true }).first().click();
    await expect(search).toHaveValue("");

    await clearSearch(page);
    await page.getByRole("button", { name: "Account menu" }).click();
    await expect(page.getByText("E2E Admin").first()).toBeVisible();
    await expect(page.getByRole("button", { name: "Admin & automation" })).toBeVisible();
  });

  test("sidebar automation shortcuts open and close the admin panel", async ({ page }) => {
    await loginUI(page);

    await page.getByRole("button", { name: "Open automation", exact: true }).click();
    let dialog = page.getByRole("dialog", { name: "Admin & automation" });
    await expect(dialog).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(dialog).toHaveCount(0);

    await page.getByRole("button", { name: "Runs & team", exact: true }).click();
    dialog = page.getByRole("dialog", { name: "Admin & automation" });
    await expect(dialog).toBeVisible();
    await dialog.getByRole("button", { name: "Close", exact: true }).click();
    await expect(dialog).toHaveCount(0);

    await page.getByRole("button", { name: "Account menu" }).click();
    await page.getByRole("button", { name: "Admin & automation" }).click();
    dialog = page.getByRole("dialog", { name: "Admin & automation" });
    await expect(dialog).toBeVisible();
    // Backdrop click closes.
    await page.mouse.click(8, 8);
    await expect(dialog).toHaveCount(0);
  });
});
