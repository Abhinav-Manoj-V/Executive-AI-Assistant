import { expect, test } from "@playwright/test";

test("persists the selected theme", async ({ page }) => {
  await page.goto("/login");
  await page.getByLabel("Theme").selectOption("dark");
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await page.reload();
  await expect(page.getByLabel("Theme")).toHaveValue("dark");
  await page.getByLabel("Theme").selectOption("light");
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
});

test("renders the real FastAPI dependency status", async ({ page, request }) => {
  const api = process.env.BACKEND_URL ?? "http://127.0.0.1:8000";
  const result = await request.get(new URL("/health/ready", api).href);
  expect([200, 503]).toContain(result.status());
  if (process.env.REQUIRE_FULL_READINESS === "1") expect(result.status()).toBe(200);

  const { checks } = await result.json();
  await page.goto("/status");
  await expect(page.getByRole("heading", { name: "Local environment" })).toBeVisible();
  await expect(page.getByRole("status")).toContainText("FastAPI is connected");

  for (const [key, label] of [["postgres", "PostgreSQL"], ["qdrant", "Qdrant"], ["n8n", "n8n"]]) {
    expect(["ready", "unavailable"]).toContain(checks[key]);
    const status = checks[key] === "ready" ? "Ready" : "Unavailable";
    await expect(page.getByRole("listitem").filter({ hasText: label })).toContainText(status);
  }

  const refresh = page.getByRole("button", { name: "Refresh status" });
  await refresh.click();
  await expect(refresh).toBeEnabled();
  await expect(page.getByRole("status")).toContainText("FastAPI is connected");
});
