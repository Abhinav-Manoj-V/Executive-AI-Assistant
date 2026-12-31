import { expect, test } from "@playwright/test";

test("signs in, switches workspace roles, and signs out", async ({ page, context }, info) => {
  const password = process.env.PHASE2_BROWSER_PASSWORD;
  test.skip(!password, "Use the Phase 2 verifier to provision isolated browser accounts.");
  const browser = info.project.name;
  const ops = "Operations " + browser;
  const research = "Research " + browser;

  await page.goto("/");
  await expect(page).toHaveURL(/\/login$/);
  await page.getByLabel("Email address").fill("e2e-" + browser + "@example.test");
  await page.getByLabel("Password", { exact: true }).fill(password!);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Workspace overview" })).toBeVisible();
  expect((await context.cookies()).find((cookie) => cookie.name === "executive_session")?.httpOnly).toBe(true);
  await expect(page.getByRole("region", { name: "Your role" })).toContainText("Administrator");
  await expect(page.getByRole("region", { name: "Workspace members" })).toContainText("2");

  await page.getByLabel("Meeting visibility").selectOption("workspace");
  await page.getByRole("button", { name: "Save policy" }).click();
  await expect(page.getByRole("region", { name: "Default meeting privacy" })).toContainText("Workspace");
  await expect(page.getByText("Changed meeting privacy policy")).toBeVisible();
  await page.getByLabel("Time zone").fill("Europe/London");
  await page.getByRole("button", { name: "Save settings" }).click();
  await expect(page.getByText("Settings saved.")).toBeVisible();

  await page.getByLabel("Workspace", { exact: true }).selectOption({ label: research + " · Executive" });
  await page.getByRole("button", { name: "Open", exact: true }).click();
  await expect(page.getByRole("region", { name: "Your role" })).toContainText("Executive");
  await expect(page.getByRole("region", { name: "Default meeting privacy" })).toContainText("Private");
  await expect(page.getByRole("heading", { name: "Audit activity" })).toHaveCount(0);
  await page.getByLabel("Workspace", { exact: true }).selectOption({ label: ops + " · Administrator" });

  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page).toHaveURL(/\/login$/);
  await page.goto("/");
  await expect(page).toHaveURL(/\/login$/);
});
