import { expect, test } from "@playwright/test";
import { adminToken, apiEnsureLead, clearSearch, loginUI, setView } from "./helpers";

test.describe("leads: create, notes, stage changes, board and list", () => {
  test.beforeAll(async ({ request }) => {
    const token = await adminToken(request);
    await apiEnsureLead(request, token, {
      company_name: "Alpha Sort Co",
      contact_name: "Alice Alpha",
      contact_email: "alice@alpha-sort.example.com",
      estimated_value: 1000,
      source: "referral",
    });
    await apiEnsureLead(request, token, {
      company_name: "Zeta Sort Co",
      contact_name: "Zoe Zeta",
      contact_email: "zoe@zeta-sort.example.com",
      estimated_value: 9000,
      source: "inbound",
    });
  });

  test("creates a lead through the modal, adds a note and moves stage in the drawer", async ({ page }) => {
    await loginUI(page);

    // Escape, Cancel and backdrop all close the modal.
    await page.getByRole("button", { name: "New lead", exact: true }).click();
    let dialog = page.getByRole("dialog", { name: "Create new lead" });
    await expect(dialog).toBeVisible();
    await expect(dialog.getByLabel("Company name")).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(dialog).toHaveCount(0);

    await page.getByRole("button", { name: "New lead", exact: true }).click();
    dialog = page.getByRole("dialog", { name: "Create new lead" });
    await dialog.getByRole("button", { name: "Cancel", exact: true }).click();
    await expect(dialog).toHaveCount(0);

    await page.getByRole("button", { name: "New lead", exact: true }).click();
    dialog = page.getByRole("dialog", { name: "Create new lead" });
    await page.mouse.click(8, 8);
    await expect(dialog).toHaveCount(0);

    // Create for real.
    await page.getByRole("button", { name: "New lead", exact: true }).click();
    dialog = page.getByRole("dialog", { name: "Create new lead" });
    await dialog.getByLabel("Company name").fill("Nova Robotics E2E");
    await dialog.getByLabel("Contact name").fill("Ada Lovelace");
    await dialog.getByLabel("Contact email").fill("ada@nova-e2e.example.com");
    await dialog.getByLabel("Estimated value ($)").fill("24000");
    await dialog.getByLabel("Source").fill("referral");
    await dialog.getByLabel("Initial notes").fill("Wants an automated intake workflow.");
    await dialog.getByRole("button", { name: "Save lead", exact: true }).click();

    const drawer = page.getByRole("complementary", { name: "Lead record: Nova Robotics E2E" });
    await expect(drawer).toBeVisible({ timeout: 15_000 });
    await expect(drawer.getByRole("heading", { name: "Nova Robotics E2E" })).toBeVisible();
    await expect(drawer.getByLabel("Lead stage")).toHaveValue("new_lead");
    await expect(drawer.getByText("Current stage")).toBeVisible();
    await expect(drawer.getByRole("button", { name: /^Documents \d+$/ })).toBeVisible();
    await expect(drawer.getByRole("button", { name: /^Proposals \d+$/ })).toBeVisible();
    await expect(drawer.getByRole("button", { name: /^Follow-ups \d+$/ })).toBeVisible();
    await expect(drawer.getByRole("button", { name: /^Activity \d+$/ })).toBeVisible();
    await expect(drawer.getByRole("button", { name: /^Invoices \d+$/ })).toHaveCount(0);
    await expect(drawer.getByText("$24,000").first()).toBeVisible();

    // Add a note on the Activity tab.
    await drawer.getByRole("button", { name: /^Activity \d+$/ }).click();
    await expect(drawer.getByRole("heading", { name: "Activity history" })).toBeVisible();
    await drawer.getByPlaceholder("Add a note…").fill("Kickoff call booked for Tuesday");
    await drawer.getByRole("button", { name: "Add", exact: true }).click();
    await expect(drawer.getByText("Kickoff call booked for Tuesday")).toBeVisible();

    // Move stage from inside the drawer.
    await drawer.getByLabel("Lead stage").selectOption("qualified");
    await expect(drawer.getByLabel("Lead stage")).toHaveValue("qualified");

    // Escape closes the drawer.
    await page.keyboard.press("Escape");
    await expect(drawer).toHaveCount(0);
  });

  test("moves a lead on the board via stage select and drag-and-drop, then opens it from the card", async ({ page }) => {
    await loginUI(page);
    const search = page.getByPlaceholder("Search leads…");
    await search.fill("Nova Robotics E2E");

    // The lead was qualified in the previous test and is visible in that column.
    await expect(page.locator('[data-testid="stage-qualified"] [data-company="Nova Robotics E2E"]')).toBeVisible();

    // Stage select on the card.
    await page.getByLabel("Move Nova Robotics E2E to another stage").selectOption("doc_review");
    await expect(page.locator('[data-testid="stage-doc_review"] [data-company="Nova Robotics E2E"]')).toBeVisible();

    // Drag-and-drop from Doc Review to Proposal Draft.
    const card = page.locator('[data-testid="stage-doc_review"] [data-company="Nova Robotics E2E"]');
    const target = page.locator('[data-testid="stage-proposal_draft"]');
    await card.dispatchEvent("dragstart");
    await page.waitForTimeout(200);
    await target.dispatchEvent("dragover");
    await page.waitForTimeout(100);
    await target.dispatchEvent("drop");
    await expect(page.locator('[data-testid="stage-proposal_draft"] [data-company="Nova Robotics E2E"]')).toBeVisible();

    // Clicking the card opens the drawer; proposal_draft leads land on Proposals.
    await page.locator('[data-company="Nova Robotics E2E"]').click();
    const drawer = page.getByRole("complementary", { name: "Lead record: Nova Robotics E2E" });
    await expect(drawer).toBeVisible();
    await expect(drawer.getByRole("button", { name: "Generate draft", exact: true })).toBeVisible();
    await expect(drawer.getByLabel("Lead stage")).toHaveValue("proposal_draft");
    await drawer.getByRole("button", { name: "Close (Esc)" }).click();
    await expect(drawer).toHaveCount(0);
    await clearSearch(page);
  });

  test("list view: stage filters, sorting, row click and keyboard open", async ({ page }) => {
    await loginUI(page);
    await setView(page, "List");

    const rows = page.locator("tbody tr");
    await expect(rows).toHaveCount(4);

    // Company sort asc then desc.
    const companyHeader = page.getByRole("button", { name: "Company", exact: true });
    await companyHeader.click();
    await expect(rows.first()).toHaveAttribute("data-company", "Alpha Sort Co");
    await companyHeader.click();
    await expect(rows.first()).toHaveAttribute("data-company", "Zeta Sort Co");

    // Value sort desc then asc.
    const valueHeader = page.getByRole("button", { name: "Value", exact: true });
    await valueHeader.click();
    await expect(rows.first()).toContainText("$24,000");
    await valueHeader.click();
    await expect(rows.first()).toContainText("$1,000");

    // Stage chip filters.
    await page.getByRole("button", { name: /^Proposal Draft 1$/ }).click();
    await expect(rows).toHaveCount(1);
    await expect(rows.first()).toHaveAttribute("data-company", "Nova Robotics E2E");
    await page.getByRole("button", { name: /^All \d+$/ }).click();
    await expect(rows).toHaveCount(4);

    // Row click opens the drawer; close with the X button.
    await page.locator('[data-company="Zeta Sort Co"]').click();
    let drawer = page.getByRole("complementary", { name: "Lead record: Zeta Sort Co" });
    await expect(drawer).toBeVisible();
    await drawer.getByRole("button", { name: "Close (Esc)" }).click();
    await expect(drawer).toHaveCount(0);

    // Keyboard Enter opens the row.
    const alphaRow = page.locator('[data-company="Alpha Sort Co"]');
    await alphaRow.focus();
    await page.keyboard.press("Enter");
    drawer = page.getByRole("complementary", { name: "Lead record: Alpha Sort Co" });
    await expect(drawer).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(drawer).toHaveCount(0);
  });
});
