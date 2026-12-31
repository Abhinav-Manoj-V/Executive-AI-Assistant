import { randomUUID } from "node:crypto";
import { expect, test } from "@playwright/test";
import { finishSetup } from "../helpers/onboarding";

test("reviews, filters and exports the executive audit timeline", async ({ page }) => {
  test.skip(!process.env.PHASE2_BROWSER_PASSWORD, "Use the isolated localhost verifier.");
  await page.goto("/register");
  await page.getByLabel("Full name").fill("Audit Executive");
  await page.getByLabel("Email address").fill("audit-" + randomUUID() + "@example.test");
  await page.getByLabel("Password", { exact: true }).fill("A distinct audit example password");
  await page.getByLabel("Confirm password").fill("A distinct audit example password");
  await page.getByRole("button", { name: "Create account" }).click();
  await finishSetup(page);
  const draft = { action: "send_email", recipient: "private@example.test", subject: "Confidential", body: "Hidden fixture" };
  const denied = await page.request.post("/api/productivity?resource=approvals",
    { data: draft, headers: { Origin: process.env.FRONTEND_URL! } });
  expect(denied.status()).toBe(403);
  await page.getByRole("link", { name: "Audit & Activity", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Daily AI Activity Summary" })).toBeVisible();
  await page.getByLabel("Execution status").selectOption("denied");
  await page.getByRole("button", { name: "Apply filters" }).click();
  const event = page.getByText("Authorization denied", { exact: true });
  await expect(event).toBeVisible();
  await event.click();
  await expect(page.getByText("Access was denied.", { exact: true })).toBeVisible();
  const csv = await page.request.get((await page.getByRole("link", { name: "Export CSV" }).getAttribute("href"))!);
  expect(csv.status()).toBe(200);
  expect(await csv.text()).toContain("authorization_denied");
  expect(await csv.text()).not.toContain("private@example.test");
  const printable = await page.request.get((await page.getByRole("link", { name: "Printable report" }).getAttribute("href"))!);
  expect(printable.status()).toBe(200);
  expect(await printable.text()).toContain("Audit &amp; Activity");
  await expect(page.getByText("Email sent", { exact: true })).toHaveCount(0);
});
