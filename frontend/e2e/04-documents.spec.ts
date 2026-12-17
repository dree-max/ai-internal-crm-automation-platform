import path from "node:path";
import { expect, test } from "@playwright/test";
import { adminToken, apiEnsureLead, loginUI, openLead } from "./helpers";

const briefPath = path.resolve(process.cwd(), "e2e", "fixtures", "brief.txt");

test.describe("ai document processing", () => {
  test.beforeAll(async ({ request }) => {
    const token = await adminToken(request);
    await apiEnsureLead(request, token, {
      company_name: "DocuFlow E2E",
      contact_name: "Dana Docs",
      contact_email: "dana@docuflow.example.com",
      estimated_value: 12000,
    });
    await apiEnsureLead(request, token, {
      company_name: "DocModal E2E",
      contact_name: "Morgan Modal",
      contact_email: "morgan@docmodal.example.com",
      estimated_value: 8000,
    });
  });

  test("uploads, processes, reprocesses and deletes a document from the lead drawer", async ({ page }) => {
    await loginUI(page);
    const drawer = await openLead(page, "DocuFlow E2E");

    await expect(drawer.getByRole("heading", { name: "AI document processing" })).toBeVisible();
    await expect(drawer.getByText("Upload a brief, RFP or discovery notes to extract requirements.")).toBeVisible();

    // Hidden file input behind the "Upload PDF / TXT" label.
    await drawer.locator('input[type="file"]').setInputFiles(briefPath);
    await expect(drawer.getByText("brief.txt", { exact: true })).toBeVisible({ timeout: 15_000 });
    await expect(drawer.getByText("Processed", { exact: true })).toBeVisible();
    await expect(drawer.getByRole("button", { name: /^Documents 1$/ })).toBeVisible();
    await expect(drawer.getByText("Goals:")).toBeVisible();
    await expect(drawer.getByText(/Missing:/)).toBeVisible();
    await expect(drawer.getByText(/Deliverables:/)).toBeVisible();

    // Re-run extraction.
    await drawer.locator('button[title="Re-run extraction"]').first().click();
    await expect(drawer.getByText("Processed", { exact: true })).toBeVisible({ timeout: 15_000 });

    // Delete the document.
    await drawer.locator('button[title="Delete document"]').first().click();
    await expect(drawer.getByText("brief.txt", { exact: true })).toHaveCount(0);
    await expect(drawer.getByRole("button", { name: /^Documents 0$/ })).toBeVisible();
    await expect(drawer.getByText("Upload a brief, RFP or discovery notes to extract requirements.")).toBeVisible();
  });

  test("header upload modal attaches a file to the chosen lead and rejects bad file types", async ({ page }) => {
    await loginUI(page);

    await page.getByRole("button", { name: "Upload document", exact: true }).click();
    let dialog = page.getByRole("dialog", { name: "Upload document to a lead" });
    await expect(dialog).toBeVisible();

    const submit = dialog.getByRole("button", { name: "Upload & process document" });
    await expect(submit).toBeDisabled();

    await dialog.getByLabel("Lead").selectOption({ label: "DocModal E2E — Morgan Modal" });
    await dialog.locator('input[type="file"]').setInputFiles(briefPath);
    await expect(dialog.getByText(/Selected:/)).toBeVisible();
    await expect(submit).toBeEnabled();
    await submit.click();

    // Modal closes and the lead drawer opens on the Documents tab with the processed file.
    await expect(dialog).toHaveCount(0);
    let drawer = page.getByRole("complementary", { name: "Lead record: DocModal E2E" });
    await expect(drawer).toBeVisible({ timeout: 15_000 });
    await expect(drawer.getByText("brief.txt", { exact: true })).toBeVisible();
    await expect(drawer.getByText("Processed", { exact: true })).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(drawer).toHaveCount(0);

    // Unsupported extension is rejected by the API and surfaced in the modal.
    await page.getByRole("button", { name: "Upload document", exact: true }).click();
    dialog = page.getByRole("dialog", { name: "Upload document to a lead" });
    await dialog.getByLabel("Lead").selectOption({ label: "DocModal E2E — Morgan Modal" });
    await dialog.locator('input[type="file"]').setInputFiles({
      name: "malware.exe",
      mimeType: "application/octet-stream",
      buffer: Buffer.from("not allowed"),
    });
    await dialog.getByRole("button", { name: "Upload & process document" }).click();
    await expect(dialog.getByText(/Unsupported file type '\.exe'/)).toBeVisible();
    await expect(dialog).toBeVisible();
    await dialog.getByRole("button", { name: "Cancel", exact: true }).click();
    await expect(dialog).toHaveCount(0);
  });
});
