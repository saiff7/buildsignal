import { expect, test } from "@playwright/test";

const PAGES: [string, RegExp][] = [
  ["Overview", /Overview/], ["Projects", /Projects/], ["Lookahead", /Three-week lookahead/], ["Findings", /Findings/],
  ["Data Sources", /Data sources/], ["Data Quality", /Data quality/], ["Actions", /Actions/], ["Rules & Configuration", /Rules & configuration/],
  ["Evaluations", /Evaluations/], ["Audit & Operations", /Audit & operations/], ["ROI Calculator", /ROI calculator/], ["Documentation", /Documentation/],
];

test("main navigation reaches every page", async ({ page }) => {
  await page.goto("/");
  for (const [link, heading] of PAGES) {
    await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: link, exact: true }).click();
    await expect(page.getByRole("heading", { level: 1 }).first()).toHaveText(heading);
  }
});

test("project is selected and overview shows live metrics", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByLabel("Project")).toHaveValue("1");
  await expect(page.getByText("Activities in lookahead")).toBeVisible();
  await expect(page.getByText("Administrative coordination signal only.").first()).toBeVisible();
});

test("lookahead filters by readiness and opens ACT-104", async ({ page }) => {
  await page.goto("/lookahead");
  await page.getByLabel("Readiness").selectOption("BLOCKED");
  await expect(page.getByRole("link", { name: "ACT-104" })).toBeVisible();
  await expect(page.getByRole("link", { name: "ACT-107" })).toHaveCount(0);
  await page.getByRole("link", { name: "ACT-104" }).click();
  await expect(page.getByText("Why this classification")).toBeVisible();
  await expect(page.getByRole("link", { name: "RFI-042 is open and marked as blocking work" }).first()).toBeVisible();
});

test("finding shows verbatim evidence and records a review note", async ({ page }) => {
  await page.goto("/findings?search=RFI-042");
  await page.getByRole("link", { name: "RFI-042 is open and marked as blocking work" }).click();
  await expect(page.getByText("Source evidence (3)")).toBeVisible();
  await expect(page.getByText('"Open"', { exact: true })).toBeVisible();
  await page.getByLabel("Action", { exact: true }).selectOption("ADD_NOTE");
  await page.getByLabel("Comment").fill("E2E: follow-up requested from the engineer of record.");
  await page.getByRole("button", { name: "Record: Add note" }).click();
  await expect(page.getByText("Add note recorded and written to the audit log.")).toBeVisible();
});

test("audit chain verifies in the UI", async ({ page }) => {
  await page.goto("/audit");
  await page.getByRole("button", { name: "Verify audit chain" }).click();
  await expect(page.getByText(/Chain intact/)).toBeVisible();
});
