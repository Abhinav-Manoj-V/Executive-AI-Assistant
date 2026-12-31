import { defineConfig, devices } from "@playwright/test";

const audioFixture = process.env.PHASE5_AUDIO_FIXTURE;

export default defineConfig({
  testDir: "./tests/e2e",
  use: {
    baseURL: process.env.FRONTEND_URL ?? "http://127.0.0.1:3000",
    launchOptions: {
      executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE,
      args: audioFixture
        ? ["--use-fake-device-for-media-stream", "--use-file-for-fake-audio-capture=" + audioFixture]
        : [],
    },
  },
  projects: [
    { name: "chromium", use: { ...devices["Desktop Chrome"] } },
    { name: "mobile", use: { ...devices["Pixel 7"] } },
  ],
});
