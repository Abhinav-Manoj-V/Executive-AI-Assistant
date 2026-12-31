import { expect, type Page } from "@playwright/test";

export async function finishSetup(page: Page) {
  await page.getByRole("button", { name: "Get started" }).click();
  await page.getByRole("button", { name: "Skip for now" }).click();
  await page.getByRole("button", { name: "Finish setup" }).click();
  await expect(page.getByRole("heading", { name: "Workspace overview" })).toBeVisible();
}
