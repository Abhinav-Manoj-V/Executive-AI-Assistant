import { expect, test } from "@playwright/test";

test("works with the mock inbox, approvals, calendar, tasks and reminders", async ({ page }, info) => {
  test.setTimeout(55_000);
  const password = process.env.PHASE2_BROWSER_PASSWORD;
  test.skip(!password, "Use the localhost verifier to provision productivity accounts.");
  await page.goto("/productivity");
  await page.getByLabel("Email address").fill("productivity-" + info.project.name + "@example.test");
  await page.getByLabel("Password", { exact: true }).fill(password!);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page.getByRole("link", { name: "Productivity", exact: true }).click();

  await page.getByRole("button", { name: "Load sample data" }).click();
  await expect(page.getByText("Sample data loaded.")).toBeVisible();
  await page.getByLabel("Search email").fill("project review");
  await page.getByRole("button", { name: "Search", exact: true }).click();
  await page.getByRole("button", { name: /Project review agenda/ }).click();
  await expect(page.getByRole("region", { name: "Email detail" })).toContainText("Summary");
  await page.getByRole("button", { name: "Draft reply" }).click();
  await page.getByRole("textbox", { name: "Message", exact: true }).fill("Thank you. The milestones are ready for review.");
  await page.getByRole("button", { name: "Save for review" }).click();

  await expect(page.getByRole("heading", { name: "Approvals", exact: true })).toBeVisible();
  const email = page.getByRole("article", { name: "Send mock email · Awaiting approval" });
  await expect(email).toContainText("The milestones are ready for review.");
  await email.getByRole("button", { name: "Approve", exact: true }).click();
  await expect(page.getByText("Simulated email added to Sent.")).toBeVisible();

  await page.getByRole("link", { name: "Calendar", exact: true }).click();
  await page.getByRole("button", { name: "New event" }).click();
  await page.getByLabel("Event title").fill("Local project check-in");
  await page.getByRole("button", { name: "Check availability" }).click();
  await expect(page.getByText("The selected time is available.")).toBeVisible();
  await page.getByRole("button", { name: "Save for review" }).click();
  await page.getByRole("article", { name: "Create mock calendar event · Awaiting approval" })
    .getByRole("button", { name: "Approve", exact: true }).click();
  await expect(page.getByText("Simulated calendar event created.")).toBeVisible();
  await page.getByRole("link", { name: "Calendar", exact: true }).click();
  await expect(page.getByRole("region", { name: "Calendar", exact: true })).toContainText("Local project check-in");

  await page.getByRole("link", { name: "Tasks & reminders", exact: true }).click();
  await page.getByLabel("Task title").fill("Send the revised agenda");
  await page.getByRole("button", { name: "Add task" }).click();
  const tasks = page.getByRole("region", { name: "Tasks", exact: true });
  await expect(tasks).toContainText("Send the revised agenda");
  await page.getByLabel("Reminder title").fill("Check the revised agenda");
  await page.getByLabel("Remind at").fill("2030-04-01T11:00");
  await page.getByLabel("Linked task").selectOption({ label: "Send the revised agenda" });
  await page.getByRole("button", { name: "Add reminder" }).click();
  const item = page.getByRole("listitem").filter({ hasText: "Check the revised agenda" });
  await expect(item).toContainText("Scheduled");
  await item.getByRole("button", { name: "Dismiss", exact: true }).click();
  await expect(item).toContainText("Dismissed");
});
