import { randomUUID } from "node:crypto";
import { expect, test, type APIRequestContext } from "@playwright/test";
import { finishSetup } from "../helpers/onboarding";

async function getLink(request: APIRequestContext, email: string, path: string) {
  const mailpit = process.env.ACCOUNT_MAIL_TEST_URL!;
  let link = "";
  await expect.poll(async () => {
    const search = await request.get(mailpit + "/api/v1/search", { params: { query: "to:" + email } });
    if (!search.ok()) return false;
    for (const item of (await search.json()).messages) {
      const message = await request.get(mailpit + "/api/v1/message/" + item.ID);
      if (!message.ok()) continue;
      const body = (await message.json()).Text as string;
      link = body.split(/\s+/).find((value) => value.includes(path + "#token=")) ?? "";
      if (link) return true;
    }
    return false;
  }).toBe(true);
  return link;
}

test("uses local SMTP links to verify an inbox and recover a password", async ({ page, browser, request }) => {
  test.skip(!process.env.ACCOUNT_MAIL_TEST_URL || !process.env.PHASE2_BROWSER_PASSWORD,
    "Run with an isolated application database and local Mailpit.");
  const email = "recovery-" + randomUUID() + "@example.test";
  const password = "A field guide beside a pine tree";
  const replacement = "Mint tea on the eastern balcony";

  await page.goto("/register");
  await page.getByLabel("Full name").fill("Recovery Fixture");
  await page.getByLabel("Email address").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByLabel("Confirm password").fill(password);
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page).toHaveURL(/\/setup$/);
  await finishSetup(page);
  await page.getByRole("button", { name: "Send verification link" }).click();
  const verified = await page.goto(await getLink(request, email, "/verify-email"));
  expect(verified?.headers()["referrer-policy"]).toBe("no-referrer");
  await page.getByRole("button", { name: "Verify local email" }).click();
  await expect(page.getByText("Local test inbox verified.", { exact: true })).toBeVisible();

  const mobile = test.info().project.name === "mobile";
  const recovery = await browser.newContext({
    baseURL: process.env.FRONTEND_URL, viewport: page.viewportSize() ?? undefined,
    isMobile: mobile, hasTouch: mobile,
  });
  try {
    const recoveryPage = await recovery.newPage();
    await recoveryPage.goto("/login");
    await recoveryPage.getByRole("link", { name: "Forgot password?" }).click();
    await expect(recoveryPage).toHaveURL(/\/forgot-password$/);
    await recoveryPage.getByLabel("Email address").fill(email);
    await recoveryPage.getByRole("button", { name: "Send reset link" }).click();
    const link = await getLink(request, email, "/reset-password");
    const response = await recoveryPage.goto(link);
    expect(response?.headers()["referrer-policy"]).toBe("no-referrer");
    await expect(recoveryPage).toHaveURL(/\/reset-password$/);
    await recoveryPage.getByLabel("New password", { exact: true }).fill(replacement);
    await recoveryPage.getByLabel("Confirm password", { exact: true }).fill(replacement);
    await recoveryPage.getByRole("button", { name: "Reset password", exact: true }).click();
    await expect(recoveryPage.getByText("Password reset. Sign in with your new password.")).toBeVisible();
    expect((await recovery.cookies()).some(({ name }) => name === "executive_session")).toBe(false);

    await page.goto("/");
    await expect(page).toHaveURL(/\/login$/);
    await page.getByLabel("Email address").fill(email);
    await page.getByLabel("Password", { exact: true }).fill(password);
    await page.getByRole("button", { name: "Sign in", exact: true }).click();
    await expect(page.getByText(/Sign-in failed/)).toBeVisible();
    await page.getByLabel("Password", { exact: true }).fill(replacement);
    await page.getByRole("button", { name: "Sign in", exact: true }).click();
    await expect(page.getByRole("heading", { name: "Workspace overview" })).toBeVisible();
  } finally {
    await recovery.close();
  }
});
