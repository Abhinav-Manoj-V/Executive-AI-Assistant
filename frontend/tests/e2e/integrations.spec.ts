import { expect, test } from "@playwright/test";

test("connects a synthetic Google account and requires confirmation for a provider write", async ({ page }, info) => {
  test.skip(process.env.VERIFY_INTEGRATIONS !== "1" || !process.env.PHASE2_BROWSER_PASSWORD,
    "Run the isolated verifier with synthetic OAuth.");
  await page.route("https://accounts.google.com/o/oauth2/v2/auth?*", async (route) => {
    const url = new URL(route.request().url());
    expect(url.searchParams.get("code_challenge_method")).toBe("S256");
    const destination = new URL(url.searchParams.get("redirect_uri")!);
    expect(destination.hostname).toBe("127.0.0.1");
    destination.searchParams.set("state", url.searchParams.get("state")!);
    destination.searchParams.set("code", "synthetic-browser-code");
    await route.fulfill({ status: 302, headers: { location: destination.toString() } });
  });

  await page.goto("/integrations");
  await page.getByLabel("Email address").fill("productivity-" + info.project.name + "@example.test");
  await page.getByLabel("Password", { exact: true }).fill(process.env.PHASE2_BROWSER_PASSWORD!);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page.getByRole("link", { name: "Integrations", exact: true }).click();

  const google = page.getByRole("region", { name: "Google Workspace" });
  await google.getByRole("button", { name: "Connect Google Workspace" }).click();
  await expect(google.getByText("demo@example.test")).toBeVisible();
  await google.getByText("Compose live email", { exact: true }).click();
  await google.getByRole("textbox", { name: "Recipient", exact: true }).fill("fixture@example.test");
  await google.getByRole("textbox", { name: "Subject", exact: true }).fill("Browser fixture");
  await google.getByRole("textbox", { name: "Message", exact: true }).fill("Synthetic content");
  await google.getByRole("button", { name: "Review email" }).click();
  const review = page.getByRole("region", { name: "Live approvals" });
  await expect(review.getByText("Synthetic content")).toBeVisible();
  await expect(review.getByText(/demo@example.test · pending/)).toBeVisible();
  await review.getByRole("button", { name: "Approve live request" }).click();
  await expect(review.getByText(/demo@example.test · pending/)).toBeVisible();
  await review.getByRole("button", { name: "Confirm live operation" }).click();
  await expect(review.getByText(/Gmail accepted the message. ID: browser-receipt/)).toBeVisible();

  await google.getByLabel("Search Gmail").fill("subject:procurement");
  await google.getByRole("button", { name: "Search messages" }).click();
  await google.getByRole("button", { name: "Open thread" }).click();
  await expect(google.getByText("Demo thread contents")).toBeVisible();
  await google.getByRole("button", { name: "Draft reply" }).click();
  await expect(google.getByRole("textbox", { name: "Recipient", exact: true })).toHaveValue("fixture@example.test");
  await expect(google.getByRole("textbox", { name: "Message", exact: true })).toHaveValue(/Synthetic procurement/);
  await google.getByRole("button", { name: "Discard draft" }).click();

  await page.goto("/connected-applications");
  const driveCard = page.getByRole("region", { name: "Google Drive", exact: true });
  await driveCard.getByRole("button", { name: "Connect", exact: true }).click();
  await driveCard.getByRole("link", { name: "Open Google Drive" }).click();
  const files = page.getByRole("region", { name: "Live Google Drive" });
  await files.getByRole("button", { name: "Find files" }).click();
  await expect(files.getByText("Demo PDF")).toBeVisible();
  const url = await files.getByRole("link", { name: "Download" }).getAttribute("href");
  const bytes = await page.request.get(url!);
  expect(bytes.status()).toBe(200);
  expect(bytes.headers()["content-disposition"]).toContain("attachment");
  expect(await bytes.text()).toBe("%PDF-demo");

  await page.goto("/assistant");
  await page.getByRole("button", { name: "New conversation" }).click();
  await page.getByLabel("Email and calendar source").selectOption("google");
  await page.getByLabel("Message", { exact: true }).fill("Show inbox");
  await page.getByRole("button", { name: "Send", exact: true }).click();
  await expect(page.getByText("Gmail returned 1 message.", { exact: false })).toBeVisible();
  await page.getByLabel("Message", { exact: true }).fill("Schedule demo review tomorrow at 10 AM");
  await page.getByRole("button", { name: "Send", exact: true }).click();
  await expect(page.getByText("The Google Calendar proposal is ready in Approval Centre.", { exact: false })).toBeVisible();
  await page.getByRole("link", { name: "Approval Centre", exact: true }).last().click();
  await expect(page.getByText("demo review", { exact: false }).first()).toBeVisible();
});

test("connects scoped Outlook and calendar grants and reviews an Outlook reply", async ({ page }, info) => {
  test.skip(process.env.VERIFY_INTEGRATIONS !== "1" || !process.env.PHASE2_BROWSER_PASSWORD,
    "Run the isolated verifier with synthetic OAuth.");
  const scopes: string[][] = [];
  await page.route("https://login.microsoftonline.com/**/authorize?*", async (route) => {
    const url = new URL(route.request().url());
    expect(url.searchParams.get("code_challenge_method")).toBe("S256");
    scopes.push(url.searchParams.get("scope")!.split(" "));
    const callback = new URL(url.searchParams.get("redirect_uri")!);
    callback.searchParams.set("state", url.searchParams.get("state")!);
    callback.searchParams.set("code", "synthetic-outlook-code");
    await route.fulfill({ status: 302, headers: { location: callback.toString() } });
  });

  await page.goto("/connected-applications");
  await page.getByLabel("Email address").fill("productivity-" + info.project.name + "@example.test");
  await page.getByLabel("Password", { exact: true }).fill(process.env.PHASE2_BROWSER_PASSWORD!);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page.waitForURL((url) => url.pathname === "/");
  await page.goto("/integrations");
  await page.getByRole("link", { name: "Manage Microsoft connections" }).click();

  const outlook = page.getByRole("region", { name: "Microsoft Outlook", exact: true });
  await outlook.getByRole("button", { name: "Connect", exact: true }).click();
  await expect(outlook.getByRole("link", { name: "Open Microsoft Outlook" })).toBeVisible();
  const calendar = page.getByRole("region", { name: "Microsoft Calendar", exact: true });
  await calendar.getByRole("button", { name: "Connect", exact: true }).click();
  await calendar.getByRole("link", { name: "Open Microsoft Calendar" }).click();
  expect(scopes).toEqual([
    ["offline_access", "User.Read", "Mail.Read", "Mail.Send"],
    ["offline_access", "User.Read", "Calendars.ReadWrite"],
  ]);

  const graph = page.getByRole("region", { name: "Microsoft Graph", exact: true });
  await graph.getByRole("button", { name: "Load calendar" }).click();
  await expect(graph.getByText("No upcoming events.")).toBeVisible();
  await graph.getByText("Create live event", { exact: true }).click();
  await graph.getByLabel("Starts", { exact: true }).fill("2034-01-01T10:00");
  await graph.getByLabel("Ends", { exact: true }).fill("2034-01-01T11:00");
  await graph.getByRole("button", { name: "Check availability" }).click();
  await expect(graph.getByText("Available on your primary Microsoft Calendar.")).toBeVisible();
  await graph.getByLabel("Search Outlook").fill("subject:agenda");
  await graph.getByRole("button", { name: "Search messages" }).click();
  await graph.getByRole("button", { name: "Open thread" }).click();
  await expect(graph.getByText("Synthetic Outlook conversation contents")).toBeVisible();
  await graph.getByRole("button", { name: "Draft reply" }).click();
  await expect(graph.getByRole("textbox", { name: "Recipient", exact: true })).toHaveValue("fixture@example.test");
  await graph.getByRole("button", { name: "Review email" }).click();

  const review = page.getByRole("region", { name: "Live approvals" });
  const reply = review.getByRole("listitem").filter({ hasText: "Send email · Microsoft Graph" });
  await expect(reply.getByText(/outlook-demo@example.test · pending/)).toBeVisible();
  await reply.getByRole("button", { name: "Approve live request" }).click();
  await reply.getByRole("button", { name: "Confirm live operation" }).click();
  await expect(reply.getByText("Microsoft Graph accepted the reply request.")).toBeVisible();
  await expect(review.getByRole("listitem").filter({
    hasText: "Create calendar event · Google Workspace",
  }).getByText(/demo@example.test · pending/)).toBeVisible();
});
