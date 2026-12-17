import { expect, test } from "@playwright/test";
import { ADMIN } from "./helpers";

test("bootstrap: first account created through the UI becomes workspace admin", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Welcome back" })).toBeVisible();
  await expect(page.getByText("Your pipeline, documents and follow-ups in one calm workspace.")).toBeVisible();

  await page.getByTestId("auth-mode-register").click();
  await expect(page.getByRole("heading", { name: "Create your workspace" })).toBeVisible();

  await page.getByPlaceholder("Jane Doe").fill(ADMIN.name);
  await page.getByPlaceholder("you@company.com").fill(ADMIN.email);
  await page.getByPlaceholder("At least 8 characters").fill(ADMIN.password);
  await page.locator('form button[type="submit"]').click();

  await expect(page.getByRole("button", { name: "New lead", exact: true })).toBeVisible({ timeout: 15_000 });
  // Admin-only navigation only renders for admins.
  await expect(page.getByRole("button", { name: "Runs & team" })).toBeVisible();
  await expect(page.getByRole("button", { name: /Run automation/ })).toBeVisible();
});
