import { randomUUID } from "node:crypto";
import { expect, test } from "@playwright/test";

test("resumes onboarding, reviews mock permissions, and manages applications from Settings", async ({ page }) => {
  test.skip(!process.env.PHASE2_BROWSER_PASSWORD, "Use the isolated localhost verifier.");
  const email = "onboarding-" + randomUUID() + "@example.test";
  const password = "A quiet morning beside the lake";
  await page.goto("/register");
  await page.getByLabel("Full name").fill("Onboarding Fixture");
  await page.getByLabel("Email address").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByLabel("Confirm password").fill(password);
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page).toHaveURL(/\/setup$/);
  await page.getByRole("button", { name: "Get started" }).click();
  const gmail = page.getByRole("region", { name: "Gmail", exact: true });
  await gmail.getByRole("button", { name: "Use mock" }).click();
  await expect(gmail.getByText("Mock", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page).toHaveURL(/\/login$/);
  await page.getByLabel("Email address").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Connect applications" })).toBeVisible();
  await expect(gmail.getByText("demo@example.test")).toBeVisible();
  await page.getByRole("button", { name: "Continue to permissions" }).click();
  await expect(page.getByRole("heading", { name: "Review permissions" })).toBeVisible();
  await expect(gmail.getByText("Simulated permissions")).toBeVisible();
  await page.reload();
  await expect(page.getByRole("heading", { name: "Review permissions" })).toBeVisible();
  await page.getByRole("button", { name: "Finish setup" }).click();
  await expect(page.getByRole("heading", { name: "Workspace overview" })).toBeVisible();
  await page.getByRole("link", { name: "Connected Applications", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Connected Applications" })).toBeVisible();
  await expect(page.getByRole("region", { name: "Slack", exact: true }).getByText("Unavailable", { exact: true })).toBeVisible();
  await gmail.getByRole("button", { name: "Disconnect", exact: true }).click();
  await expect(gmail.getByText("None", { exact: true }).first()).toBeVisible();
  await expect(gmail.getByText("Never", { exact: true })).toBeVisible();
  await page.goto("/setup");
  await expect(page.getByRole("heading", { name: "Workspace overview" })).toBeVisible();
});

test("returns from scoped Google consent to the saved setup step", async ({ page }) => {
  test.skip(process.env.VERIFY_INTEGRATIONS !== "1" || !process.env.PHASE2_BROWSER_PASSWORD,
    "Use the synthetic localhost OAuth verifier.");
  await page.route("https://accounts.google.com/o/oauth2/v2/auth?*", async (route) => {
    const url = new URL(route.request().url());
    expect(url.searchParams.get("code_challenge_method")).toBe("S256");
    expect(url.searchParams.get("scope")?.split(" ").sort()).toEqual([
      "email", "https://www.googleapis.com/auth/drive.readonly", "openid",
    ]);
    const callback = new URL(url.searchParams.get("redirect_uri")!);
    callback.searchParams.set("state", url.searchParams.get("state")!);
    callback.searchParams.set("code", "synthetic-browser-code");
    await route.fulfill({ status: 302, headers: { location: callback.toString() } });
  });
  await page.goto("/register");
  await page.getByLabel("Full name").fill("Consent Fixture");
  await page.getByLabel("Email address").fill("consent-" + randomUUID() + "@example.test");
  await page.getByLabel("Password", { exact: true }).fill("A sample passphrase for consent");
  await page.getByLabel("Confirm password").fill("A sample passphrase for consent");
  await page.getByRole("button", { name: "Create account" }).click();
  await page.getByRole("button", { name: "Get started" }).click();
  const drive = page.getByRole("region", { name: "Google Drive", exact: true });
  await drive.getByRole("button", { name: "Connect", exact: true }).click();
  await expect(page).toHaveURL(/\/setup\?oauth=connected$/);
  await expect(drive.getByText("Live connection", { exact: true })).toBeVisible();
  await expect(drive.getByText("demo@example.test")).toBeVisible();
  await expect(page.getByRole("region", { name: "Gmail", exact: true }).getByText("Disconnected", { exact: true })).toBeVisible();
});
