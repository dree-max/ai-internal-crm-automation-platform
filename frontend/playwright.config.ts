import { defineConfig, devices } from "@playwright/test";

/**
 * End-to-end tests. The runner in `e2e/run.mjs` starts an isolated backend
 * (SQLite), a local SMTP sink, a dedicated production build and the Next.js
 * server, then invokes Playwright. Running `node e2e/run.mjs` directly is the
 * recommended entry point (also wired to `npm run test:e2e`).
 */
/**
 * Escape hatch for containers without Playwright's bundled browser: point
 * E2E_CHROMIUM_PATH at any compatible Chromium build.
 */
const chromiumExecutablePath = process.env.E2E_CHROMIUM_PATH;

export default defineConfig({
  testDir: "./e2e",
  timeout: 60_000,
  expect: { timeout: 10_000 },
  fullyParallel: false,
  workers: 1,
  retries: 0,
  reporter: [["list"]],
  use: {
    baseURL: process.env.E2E_BASE_URL || "http://127.0.0.1:3100",
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
    video: "off",
    acceptDownloads: true,
    launchOptions: chromiumExecutablePath
      ? { executablePath: chromiumExecutablePath, args: ["--no-sandbox"] }
      : {},
  },
  projects: [
    {
      name: "bootstrap",
      testMatch: /bootstrap\.setup\.ts/,
      use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 } },
    },
    {
      name: "chromium",
      testIgnore: /bootstrap\.setup\.ts/,
      dependencies: ["bootstrap"],
      use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 } },
    },
  ],
});
