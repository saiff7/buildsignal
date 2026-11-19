import { defineConfig, devices } from "@playwright/test";

// Runs against a running single-process instance (`make serve`) on http://127.0.0.1:8000.
export default defineConfig({
  testDir: "./e2e",
  timeout: 30_000,
  retries: 0,
  use: { baseURL: process.env.BUILDSIGNAL_E2E_URL ?? "http://127.0.0.1:8000", trace: "retain-on-failure" },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 } } }],
});
