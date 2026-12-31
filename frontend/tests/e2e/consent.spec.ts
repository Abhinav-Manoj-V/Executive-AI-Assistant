import { randomUUID } from "node:crypto";
import { expect, test } from "@playwright/test";
import { finishSetup } from "../helpers/onboarding";

test("grants capability separately from approval and reviews the execution receipt", async ({ page }) => {
  test.skip(!process.env.PHASE2_BROWSER_PASSWORD, "Use the isolated localhost verifier.");
  await page.goto("/register");
  await page.getByLabel("Full name").fill("Consent Executive");
  await page.getByLabel("Email address").fill("consent-policy-" + randomUUID() + "@example.test");
  await page.getByLabel("Password", { exact: true }).fill("A long example for the executive");
  await page.getByLabel("Confirm password").fill("A long example for the executive");
  await page.getByRole("button", { name: "Create account" }).click();
  await finishSetup(page);
  const draft = { action: "send_email", recipient: "fixture@example.test", subject: "Reviewed demo", body: "Exact body" };
  const proposal = () => page.request.post("/api/productivity?resource=approvals",
    { data: draft, headers: { Origin: process.env.FRONTEND_URL! } });
  expect((await proposal()).status()).toBe(403);
  await page.getByRole("link", { name: "Approval Centre", exact: true }).click();
  await page.getByRole("article", { name: "Permission request mail_send" }).getByRole("button", { name: "Grant request" }).click();
  await expect(page.getByRole("article", { name: "Permission request mail_send" }).getByText(/granted/)).toBeVisible();
  expect((await proposal()).status()).toBe(201);
  await page.reload();
  const item = page.getByRole("article", { name: "Send email", exact: true });
  await expect(item.getByText("pending", { exact: true })).toBeVisible();
  await expect(item.getByText(/fixture@example.test/).first()).toBeVisible();
  await item.getByRole("button", { name: /^approve$/i }).click();
  await expect(item.getByText("executed", { exact: true })).toBeVisible();
  await expect(item.getByText(/Receipt/)).toBeVisible();
  await page.getByRole("link", { name: "Permissions", exact: true }).click();
  const capability = page.getByRole("article", { name: "Send mock email", exact: true });
  await capability.getByRole("button", { name: "Revoke" }).click();
  await expect(capability.getByText(/Last revoked/)).toBeVisible();
});
