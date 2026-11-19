import { test } from "@playwright/test";

// Portfolio screenshots. Run with: CAPTURE=1 npx playwright test capture (against `make serve`).
const SHOTS: [string, string][] = [
  ["01_overview", "/"], ["02_lookahead", "/lookahead"], ["03_activity_ACT-104", "/activities/4"],
  ["05_data_quality", "/data-quality"], ["06_integration_exceptions", "/data-quality"], ["07_data_sources_mapping", "/data-sources"],
  ["08_rules", "/rules?rule=RFI_BLOCKING_OPEN"], ["09_evaluations", "/evaluations"], ["10_audit", "/audit"], ["11_roi", "/roi"],
];

test.skip(!process.env.CAPTURE, "set CAPTURE=1 to capture screenshots");

test("capture portfolio screenshots", async ({ page }) => {
  for (const [name, path] of SHOTS) {
    await page.goto(path);
    await page.waitForLoadState("networkidle");
    if (name === "06_integration_exceptions") await page.getByRole("tab", { name: /Integration exceptions/ }).click();
    if (name === "07_data_sources_mapping") await page.getByRole("tab", { name: "Templates & field mapping" }).click();
    if (name === "10_audit") await page.getByRole("button", { name: "Verify audit chain" }).click();
    await page.waitForTimeout(400);
    await page.screenshot({ path: `../docs/screenshots/${name}.png`, fullPage: name !== "03_activity_ACT-104" });
  }
  await page.goto("/findings?search=RFI-042");
  await page.getByRole("link", { name: "RFI-042 is open and marked as blocking work" }).click();
  await page.waitForLoadState("networkidle");
  await page.screenshot({ path: "../docs/screenshots/04_finding_evidence_RFI-042.png", fullPage: true });
});
