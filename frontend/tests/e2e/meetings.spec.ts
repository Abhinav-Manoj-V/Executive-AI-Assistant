import { expect, test } from "@playwright/test";
import { localDateValue } from "@/lib/meetings";

test("keeps a meeting private and converts a reviewed action to a task and reminder", async ({ page, context }, info) => {
  test.setTimeout(100_000);
  test.skip(process.env.VERIFY_MEETINGS !== "1" || !process.env.PHASE2_BROWSER_PASSWORD,
    "Run the localhost verifier with the meeting worker.");
  const title = "Phase 6 budget review " + info.project.name;
  await page.goto("/meetings");
  await page.getByLabel("Email address").fill("assistant-" + info.project.name + "@example.test");
  await page.getByLabel("Password", { exact: true }).fill(process.env.PHASE2_BROWSER_PASSWORD!);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page.getByRole("link", { name: "Meetings", exact: true }).click();
  await page.getByRole("button", { name: "New meeting" }).click();
  await page.getByLabel("Meeting title").fill(title);
  await page.getByLabel("Visibility").selectOption("private");
  await page.getByLabel("Recurring series").fill("Budget review");
  await page.getByLabel("Attendees (comma-separated)").fill("Riya, Alice");
  await page.getByRole("button", { name: "Create meeting" }).click();
  await expect(page.getByRole("heading", { name: title })).toBeVisible();
  await expect(page.getByText("Private", { exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Record meeting" })).toBeDisabled();

  await page.getByLabel("Source file").setInputFiles({
    name: "notes.txt", mimeType: "text/plain", buffer: Buffer.from(
      "Discussion: Review milestone progress.\nDecision: Keep the existing budget.\nAction: Send the project report; owner: Riya; due: next Friday.\n",
    ),
  });
  await page.getByRole("button", { name: "Upload source" }).click();
  const transcript = page.locator("article").filter({ has: page.getByRole("heading", { name: "Transcript upload" }) });
  await expect(transcript.getByRole("heading", { name: "Decisions" })).toBeVisible({ timeout: 35_000 });
  await expect(transcript.getByText("Decision: Keep the existing budget.", { exact: true }).first()).toBeVisible();
  await expect(transcript.getByRole("link", { name: "Source line 2" }).first()).toHaveAttribute("href", /-2$/);
  await expect(transcript.getByText(/Owner in source.*Riya/)).toBeVisible();
  await transcript.getByRole("button", { name: "Review action" }).click();
  await page.getByLabel("Task title").fill("Reviewed meeting follow-up " + info.project.name);
  const tomorrow = Date.now() + 24 * 60 * 60_000;
  await page.getByLabel("Task deadline").fill(localDateValue(new Date(tomorrow + 60 * 60_000).toISOString()));
  await page.getByLabel("Reminder time").fill(localDateValue(new Date(tomorrow).toISOString()));
  await page.getByRole("button", { name: "Approve and create task" }).click();
  await expect(transcript.getByRole("link", { name: "Task created with reminder" })).toBeVisible();

  if (process.env.PHASE6_AUDIO_FIXTURE) {
    await page.getByLabel("Source type").selectOption("audio");
    await page.getByLabel("Source file").setInputFiles(process.env.PHASE6_AUDIO_FIXTURE);
    await expect(page.getByRole("button", { name: "Upload source" })).toBeDisabled();
    await page.getByRole("checkbox", { name: /All participants consented/ }).check();
    await page.getByRole("button", { name: "Upload source" }).click();
    const audio = page.locator("article").filter({ has: page.getByRole("heading", { name: "Audio recording" }) });
    await expect(audio.getByRole("heading", { name: "Decisions" })).toBeVisible({ timeout: 45_000 });
    await expect(audio.getByRole("link", { name: /Source line/ }).first()).toBeVisible();

    if (process.env.PHASE5_AUDIO_FIXTURE && info.project.name === "chromium") {
      await context.grantPermissions(["microphone"]);
      await page.getByRole("button", { name: "Record meeting" }).click();
      await expect(page.getByText("Recording meeting…")).toBeVisible();
      await page.waitForTimeout(3300);
      await page.getByRole("button", { name: "Stop recording" }).click();
      await page.getByRole("button", { name: "Upload recording" }).click();
      await expect(audio).toHaveCount(2);
      await expect(audio.first().getByText(/show workspace summary/i).first()).toBeVisible({ timeout: 45_000 });
    }
  }

  await page.getByLabel("Search by title or series").fill("no matching series");
  await page.getByRole("button", { name: "Search meetings" }).click();
  await expect(page.getByText("No matching meetings.")).toBeVisible();
  await page.getByRole("link", { name: "Tasks", exact: true }).click();
  await expect(page.getByText("Reviewed meeting follow-up " + info.project.name, { exact: true }).first()).toBeVisible();
});
