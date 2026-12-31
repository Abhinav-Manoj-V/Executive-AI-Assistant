import { expect, test } from "@playwright/test";

test("runs a briefing, prepares a meeting, and delivers one in-app reminder", async ({ page }, info) => {
  test.setTimeout(85_000);
  test.skip(process.env.VERIFY_WORKFLOWS !== "1" || !process.env.PHASE2_BROWSER_PASSWORD,
    "Run the localhost verifier with the workflow worker.");
  await page.goto("/workflows");
  await page.getByLabel("Email address").fill("workflow-" + info.project.name + "@example.test");
  await page.getByLabel("Password", { exact: true }).fill(process.env.PHASE2_BROWSER_PASSWORD!);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page.getByRole("link", { name: "Workflows", exact: true }).click();

  await page.getByRole("button", { name: "Run now" }).click();
  const detail = page.getByRole("article");
  await expect(detail.getByRole("heading", { name: /Executive briefing/ })).toBeVisible({ timeout: 30_000 });
  await expect(detail.getByRole("heading", { name: "Important email" })).toBeVisible({ timeout: 30_000 });
  await expect(detail.getByText("Review workflow fixture")).toBeVisible();

  await page.getByRole("combobox", { name: "Workflow", exact: true }).selectOption("prep");
  const picker = page.getByRole("combobox", { name: "Calendar event", exact: true });
  const event = picker.locator("option").filter({ hasText: "Fixture equipment review" });
  await expect(event).toHaveCount(1);
  await picker.selectOption((await event.getAttribute("value"))!);
  await page.getByRole("button", { name: "Run now" }).click();
  await expect(detail.getByRole("heading", { name: "Meeting preparation · Fixture equipment review" })).toBeVisible({ timeout: 30_000 });
  await expect(detail.getByText("fixture@example.test")).toBeVisible();

  await page.getByRole("combobox", { name: "Workflow", exact: true }).selectOption("reminders");
  await page.getByRole("button", { name: "Run now" }).click();
  const notifications = page.getByRole("region", { name: "Notifications" });
  const reminder = notifications.getByRole("listitem").filter({ hasText: "Reminder · Review workflow fixture" });
  await expect(reminder).toHaveCount(1, { timeout: 30_000 });
  await reminder.getByRole("button", { name: "Mark as read" }).click();
  await expect(reminder.getByRole("button", { name: "Mark as read" })).toHaveCount(0);
  await page.getByRole("button", { name: "Run now" }).click();
  await expect(reminder).toHaveCount(1);
});
