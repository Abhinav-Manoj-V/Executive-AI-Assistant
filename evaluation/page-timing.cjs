// Observe login load through Chromium on the running localhost demo.
const { chromium, devices } = require("../frontend/node_modules/playwright");
const { performance } = require("node:perf_hooks");
const fs = require("node:fs/promises");
const path = require("node:path");

async function main() {
  const root = path.resolve(__dirname, "..");
  const executablePath = process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE ||
    path.join(root, ".local", "playwright", "audit-chrome", "chrome-win64", "chrome.exe");
  const browser = await chromium.launch({ executablePath });
  const samples = [];
  try {
    for (const [label, device] of [["desktop", devices["Desktop Chrome"]], ["mobile", devices["Pixel 7"]]]) {
      const context = await browser.newContext(device);
      const page = await context.newPage();
      for (let sample = 0; sample < 8; sample++) {
        const start = performance.now();
        const response = await page.goto("http://127.0.0.1:3000/login", { waitUntil: "domcontentloaded" });
        if (response?.status() !== 200) throw new Error("Local login returned an unexpected response.");
        await page.getByRole("heading", { name: "Sign in", exact: true }).waitFor();
        samples.push([label, sample === 0 ? "first" : "warm", (performance.now() - start).toFixed(2)]);
      }
      await context.close();
    }
  } finally {
    await browser.close();
  }
  await fs.writeFile(path.join(__dirname, "results", "page-timing.csv"),
    "viewport,mode,ready_ms\n" + samples.map((row) => row.join(",")).join("\n") + "\n");
}

main().catch((error) => { process.stderr.write(error.message + "\n"); process.exitCode = 1; });
