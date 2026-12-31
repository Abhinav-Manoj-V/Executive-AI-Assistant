import { expect, test } from "@playwright/test";
import { randomUUID } from "node:crypto";
import { finishSetup } from "../helpers/onboarding";

test("registers, sets up a workspace, edits profile, and changes the application password", async ({ page, context }) => {
  test.skip(!process.env.PHASE2_BROWSER_PASSWORD, "Use the isolated localhost verifier.");
  const email = "registration+" + randomUUID() + "@example.test";
  const password = "Field guide by the blue arch";
  const next = "River stones in a linen bag";

  await page.goto("/login");
  await expect(page.getByRole("button", { name: "Sign in with Google", exact: true })).toBeVisible();
  await page.getByRole("link", { name: "Sign up" }).click();
  await expect(page.getByRole("button", { name: "Sign up with Google", exact: true })).toBeVisible();
  async function fillRegistration(confirmation: string) {
    await page.getByLabel("Full name", { exact: true }).fill("Local Executive");
    await page.getByLabel("Email address").fill(email);
    await page.getByLabel("Password", { exact: true }).fill(password);
    await page.getByLabel("Confirm password").fill(confirmation);
    await page.getByRole("button", { name: "Create account", exact: true }).click();
  }
  await fillRegistration(next);
  await expect(page.getByText("The passwords do not match.", { exact: true })).toBeVisible();
  await page.getByLabel("Confirm password").fill(password);
  await page.getByRole("button", { name: "Create account", exact: true }).click();
  await expect(page).toHaveURL(/\/setup$/);
  await expect(page.getByRole("heading", { name: "Workspace setup" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Welcome to Executive AI Assistant" })).toBeVisible();
  await finishSetup(page);
  await expect(page.getByRole("region", { name: "Your role" })).toContainText("Executive · Owner");
  await expect(page.getByRole("heading", { name: "Audit activity" })).toHaveCount(0);
  await expect(page.getByText("Application account · " + email)).toBeVisible();
  await page.getByLabel("Full name", { exact: true }).fill("Updated Executive");
  await page.getByRole("button", { name: "Save name" }).click();
  await expect(page.getByRole("status").filter({ hasText: "Name saved." })).toBeVisible();
  const before = (await context.cookies()).find(({ name }) => name === "executive_session");
  await page.getByLabel("Current password").fill(password);
  await page.getByLabel("New password", { exact: true }).fill(next);
  await page.getByLabel("Confirm password").fill(next);
  await page.getByRole("button", { name: "Change password", exact: true }).click();
  await expect(page.getByRole("status").filter({ hasText: "Password changed" })).toBeVisible();
  expect((await context.cookies()).find(({ name }) => name === "executive_session")?.value).not.toBe(before?.value);
  await page.getByRole("button", { name: "Sign out" }).click();
  await page.getByRole("link", { name: "Sign up" }).click();
  await fillRegistration(password);
  await expect(page.getByText(/An application account already uses this email/)).toBeVisible();
  await page.getByRole("link", { name: "Login", exact: true }).click();
  await expect(page).toHaveURL(/\/login$/);
  await expect(page.getByRole("heading", { name: "Sign in", exact: true })).toBeVisible();
  await page.getByLabel("Email address").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page.getByText(/Sign-in failed\. Check your credentials/)).toBeVisible();
  await expect(page).toHaveURL(/\/login$/);
  await page.getByLabel("Password", { exact: true }).fill(next);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Workspace overview" })).toBeVisible();
});

test("uses Google identity to create a workspace without connecting productivity tools", async ({ page }, info) => {
  test.skip(process.env.VERIFY_INTEGRATIONS !== "1" || !process.env.PHASE2_BROWSER_PASSWORD,
    "Use the synthetic Google verifier.");
  await page.route("https://accounts.google.com/**", async (route) => {
    const url = new URL(route.request().url());
    expect(url.searchParams.get("scope")?.split(" ").sort()).toEqual(["email", "openid", "profile"]);
    const callback = new URL(url.searchParams.get("redirect_uri")!);
    callback.searchParams.set("state", url.searchParams.get("state")!);
    callback.searchParams.set("code", "synthetic-signup-" + info.project.name);
    await route.fulfill({ status: 302, headers: { location: callback.toString() } });
  });
  await page.goto("/register");
  await page.getByRole("button", { name: "Sign up with Google", exact: true }).click();
  await expect(page).toHaveURL(/\/setup$/);
  await finishSetup(page);
  await expect(page.getByRole("region", { name: "Your role" })).toContainText("Executive · Owner");
  await expect(page.getByText("Application account · google-" + info.project.name + "@example.test")).toBeVisible();
  await expect(page.getByText("This application account uses Google sign-in.")).toBeVisible();
});
