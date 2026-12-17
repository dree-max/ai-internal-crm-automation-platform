import { expect, test } from "@playwright/test";
import { ADMIN, loginUI } from "./helpers";

test.describe("authentication", () => {
  test("shows a clear error for invalid credentials", async ({ page }) => {
    await page.goto("/");
    await expect(page.getByRole("heading", { name: "Welcome back" })).toBeVisible();
    await page.getByPlaceholder("you@company.com").fill("nobody@e2e.example.com");
    await page.getByPlaceholder("At least 8 characters").fill("WrongPass123!");
    await page.locator('form button[type="submit"]').click();
    await expect(page.getByText("Invalid email or password.")).toBeVisible();
    await expect(page.getByRole("heading", { name: "Welcome back" })).toBeVisible();
  });

  test("register mode is closed once the workspace has an admin", async ({ page }) => {
    await page.goto("/");
    await page.getByTestId("auth-mode-register").click();
    await expect(page.getByRole("heading", { name: "Create your workspace" })).toBeVisible();
    await expect(page.getByPlaceholder("Jane Doe")).toBeVisible();
    await page.getByPlaceholder("Jane Doe").fill("Closed Registration");
    await page.getByPlaceholder("you@company.com").fill("closed@e2e.example.com");
    await page.getByPlaceholder("At least 8 characters").fill("ClosedPass123!");
    await page.locator('form button[type="submit"]').click();
    await expect(page.getByText("Registration is closed. An admin must create additional users.")).toBeVisible();

    await page.getByTestId("auth-mode-login").click();
    await expect(page.getByRole("heading", { name: "Welcome back" })).toBeVisible();
    await expect(page.getByPlaceholder("Jane Doe")).toHaveCount(0);
  });

  test("admin signs in, opens the account menu and signs out", async ({ page }) => {
    await loginUI(page);

    // Account menu contents and role badge.
    await page.getByRole("button", { name: "Account menu" }).click();
    await expect(page.getByText(ADMIN.email)).toBeVisible();
    await expect(page.getByRole("button", { name: "Admin & automation" })).toBeVisible();
    await page.getByRole("button", { name: "Sign out" }).last().click();

    await expect(page.getByRole("heading", { name: "Welcome back" })).toBeVisible();
    await expect(page.getByRole("button", { name: "New lead", exact: true })).toHaveCount(0);

    // Sign back in to confirm the session works again.
    await loginUI(page);
    await page.getByRole("button", { name: "Account menu" }).click();
    await page.getByRole("button", { name: "Sign out" }).last().click();
    await expect(page.getByRole("heading", { name: "Welcome back" })).toBeVisible();
  });
});
