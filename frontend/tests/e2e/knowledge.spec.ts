import { expect, test } from "@playwright/test";

test("indexes a document, cites it in Knowledge and Assistant, and removes the citations", async ({ page }, info) => {
  test.setTimeout(110_000);
  test.skip(process.env.VERIFY_KNOWLEDGE !== "1" || !process.env.PHASE2_BROWSER_PASSWORD,
    "Run the localhost verifier with the knowledge worker.");
  const name = "Phoenix Procurement " + info.project.name + ".txt";
  await page.goto("/knowledge");
  await page.getByLabel("Email address").fill("productivity-" + info.project.name + "@example.test");
  await page.getByLabel("Password", { exact: true }).fill(process.env.PHASE2_BROWSER_PASSWORD!);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page.getByRole("link", { name: "Knowledge", exact: true }).click();

  await page.getByLabel("Document file").setInputFiles({
    name, mimeType: "text/plain",
    buffer: Buffer.from("The Phoenix procurement budget was approved at 56000 rupees for equipment.\n"),
  });
  await page.getByRole("button", { name: "Upload document", exact: true }).click();
  const document = page.getByRole("region", { name: "Your documents" }).getByRole("listitem").filter({ hasText: name });
  await expect(document.getByText(/Private · Indexed/)).toBeVisible({ timeout: 42_000 });
  const question = "What was approved for the Phoenix procurement budget?";
  await page.getByLabel("Question").fill(question);
  await page.getByRole("button", { name: "Search sources" }).click();
  const citations = page.getByRole("list", { name: "Source citations" });
  const source = citations.getByRole("link", { name: /Phoenix Procurement.*Lines 1–1/ });
  await expect(citations.getByText(/56000 rupees/)).toBeVisible();
  const sourceHref = await source.getAttribute("href");
  await source.click();
  await expect(page.getByRole("heading", { name, exact: true })).toBeVisible();
  await expect(page.getByText(/56000 rupees/)).toBeVisible();

  await page.getByRole("link", { name: "Knowledge", exact: true }).click();
  await page.getByRole("link", { name: "Assistant", exact: true }).click();
  await page.getByRole("button", { name: "New conversation", exact: true }).first().click();
  await page.getByRole("textbox", { name: "Message", exact: true }).fill("Search knowledge for the Phoenix procurement budget");
  await page.getByRole("button", { name: "Send", exact: true }).click();
  await expect(page.getByRole("list", { name: "Source citations" }).getByText(/56000 rupees/)).toBeVisible();
  const chat = page.url();
  await page.goto("/knowledge");
  await document.getByRole("button", { name: "Remove", exact: true }).click();
  await document.getByRole("button", { name: "Delete document" }).click();
  await page.getByRole("link", { name: "Open Approval Centre" }).click();
  await page.getByRole("article", { name: "Delete document" }).getByRole("button", { name: /^approve$/i }).click();
  await expect(page.getByText(/Receipt · Document removed/)).toBeVisible();
  await page.goto("/knowledge");
  await expect(document).toHaveCount(0);
  await page.getByLabel("Question").fill(question);
  await page.getByRole("button", { name: "Search sources" }).click();
  await expect(page.getByText("I couldn’t find enough evidence in the sources you can access.")).toBeVisible();
  await page.goto(sourceHref!);
  await expect(page.getByRole("heading", { name: "Source unavailable" })).toBeVisible();
  await page.goto(chat);
  await expect(page.getByText("The sources for this answer are no longer available.")).toBeVisible();
  await expect(page.getByRole("list", { name: "Source citations" })).toHaveCount(0);
});
