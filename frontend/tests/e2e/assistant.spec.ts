import { expect, test } from "@playwright/test";

test("persists assistant chat and executes only a reviewed action", async ({ page }, info) => {
  const password = process.env.PHASE2_BROWSER_PASSWORD;
  test.skip(!password, "Use the localhost verifier to provision assistant accounts.");

  await page.goto("/assistant");
  await page.getByLabel("Email address").fill("assistant-" + info.project.name + "@example.test");
  await page.getByLabel("Password", { exact: true }).fill(password!);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page.getByRole("link", { name: "Assistant", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Assistant", exact: true })).toBeVisible();
  await page.getByRole("button", { name: "New conversation" }).click();

  const send = async (text: string) => {
    await page.getByLabel("Message", { exact: true }).fill(text);
    await page.getByRole("button", { name: "Send", exact: true }).click();
  };

  await send("Show workspace summary");
  await expect(page.getByRole("list", { name: "Messages" })).toContainText("Membership count: 1");
  await page.reload();
  await expect(page.getByRole("list", { name: "Messages" })).toContainText("Membership count: 1");

  await send("Set meeting privacy");
  await expect(page.getByText("Should default meeting privacy be private or workspace members?")).toBeVisible();
  await send("workspace");
  let pending = page.getByRole("article", { name: "Meeting privacy approval · Awaiting approval" });
  await expect(pending).toContainText("Workspace members");
  await pending.getByRole("button", { name: "Edit proposal" }).click();
  await pending.getByLabel("Revised visibility").selectOption("private");
  await pending.getByRole("button", { name: "Save for review" }).click();
  await expect(page.getByRole("article", { name: "Meeting privacy approval · Replaced by an edit" })).toBeVisible();
  pending = page.getByRole("article", { name: "Meeting privacy approval · Awaiting approval" });
  await expect(pending).toContainText("Private");
  await pending.getByRole("button", { name: "Reject", exact: true }).click();
  await expect(page.getByRole("article", { name: "Meeting privacy approval · Rejected" })).toBeVisible();

  await send("Set meeting privacy to workspace");
  await page.getByRole("article", { name: "Meeting privacy approval · Awaiting approval" })
    .getByRole("button", { name: "Approve", exact: true }).click();
  await expect(page.getByText("Default meeting privacy changed to workspace members.")).toBeVisible();
  await page.getByRole("link", { name: "Dashboard", exact: true }).click();
  await expect(page.getByRole("region", { name: "Default meeting privacy" })).toContainText("Workspace");
});
