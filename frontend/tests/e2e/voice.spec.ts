import { expect, test, type Page } from "@playwright/test";

declare global {
  interface Window {
    phase5Stream?: MediaStream;
  }
}

async function openAssistant(page: Page, browser: string) {
  await page.goto("/assistant");
  await page.getByLabel("Email address").fill("assistant-" + browser + "@example.test");
  await page.getByLabel("Password", { exact: true }).fill(process.env.PHASE2_BROWSER_PASSWORD!);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page.getByRole("link", { name: "Assistant", exact: true }).click();
  await page.getByRole("button", { name: "New conversation", exact: true }).first().click();
  await expect(page).toHaveURL(/conversation=[0-9a-f-]{36}/);
  await page.getByRole("button", { name: "Voice input", exact: true }).click();
}

test("records synthetic microphone audio, transcribes offline, edits and speaks a reply", async ({ page, context }, info) => {
  test.setTimeout(110_000);
  test.skip(!process.env.PHASE5_AUDIO_FIXTURE || !process.env.PHASE2_BROWSER_PASSWORD,
    "Use the localhost verifier with a synthetic microphone fixture.");
  await context.grantPermissions(["microphone"]);
  await page.addInitScript(() => {
    const media = navigator.mediaDevices;
    const open = media.getUserMedia.bind(media);
    media.getUserMedia = async (constraints) => {
      const stream = await open(constraints);
      window.phase5Stream = stream;
      return stream;
    };

    class TestUtterance {
      text: string;
      voice: { name: string };
      constructor(text: string) {
        this.text = text;
        this.voice = { name: "" };
      }
    }

    // Capture the requested text and verify the local voice wins over the remote default.
    Object.defineProperty(window, "SpeechSynthesisUtterance", { value: TestUtterance });
    Object.defineProperty(window, "speechSynthesis", {
      value: {
        getVoices: () => [
          { lang: "en-US", name: "Remote default", localService: false, default: true },
          ...(!document.documentElement.dataset.noLocalVoice
            ? [{ lang: "en-GB", name: "Local fixture", localService: true, default: false }]
            : []),
        ],
        speak: (utterance: TestUtterance) => {
          document.documentElement.dataset.voiceText = utterance.text;
          document.documentElement.dataset.voiceName = utterance.voice.name;
        },
        cancel: () => { document.documentElement.dataset.voiceStopped = "true"; },
      },
    });
  });
  await openAssistant(page, info.project.name);
  await page.getByRole("button", { name: "Start microphone" }).click();
  await expect(page.getByText("Recording microphone…")).toBeVisible();
  // Let the full 2.74-second speech fixture enter the MediaRecorder stream.
  await page.waitForTimeout(3300);
  await page.getByRole("button", { name: "Stop recording" }).click();
  await expect(page.getByText("Recording ready.")).toBeVisible();
  await expect.poll(() => page.evaluate(() =>
    window.phase5Stream?.getTracks().every((track) => track.readyState === "ended")
  )).toBe(true);
  const transcription = page.waitForResponse((response) => new URL(response.url()).pathname === "/api/voice", { timeout: 35_000 });
  await page.getByRole("button", { name: "Transcribe recording" }).click();
  const result = await transcription;
  expect(result.status(), await result.text()).toBe(200);
  await expect(page.getByRole("textbox", { name: "Transcript", exact: true })).toHaveValue(/workspace summary/i);
  await expect(page.getByRole("list", { name: "Messages", exact: true })).toHaveCount(0);

  await page.getByRole("textbox", { name: "Transcript", exact: true }).fill("Show workspace summary");
  await page.getByRole("button", { name: "Add transcript to message" }).click();
  await expect(page.getByRole("textbox", { name: "Message", exact: true })).toHaveValue("Show workspace summary");
  await expect(page.getByRole("list", { name: "Messages", exact: true })).toHaveCount(0);
  await page.getByRole("button", { name: "Send", exact: true }).click();
  const answer = page.getByRole("list", { name: "Messages", exact: true }).getByRole("listitem").last();
  await expect(answer).toContainText("Membership count: 1");
  await answer.getByRole("button", { name: "Speak reply" }).click();
  await expect(page.locator("html")).toHaveAttribute("data-voice-name", "Local fixture");
  await expect(page.locator("html")).toHaveAttribute("data-voice-text", /Membership count: 1/);
  await answer.getByRole("button", { name: "Stop speaking" }).click();
  await expect(page.locator("html")).toHaveAttribute("data-voice-stopped", "true");

  if (process.platform === "win32") {
    await page.evaluate(() => {
      document.documentElement.dataset.noLocalVoice = "true";
      const fetchReply = window.fetch.bind(window);
      window.fetch = async (input, options) => {
        const response = await fetchReply(input, options);
        if (typeof input === "string" && input.startsWith("/api/voice/reply?")) {
          const bytes = await response.clone().arrayBuffer();
          document.documentElement.dataset.fallbackHeader = new TextDecoder().decode(bytes.slice(0, 4));
        }
        return response;
      };
      const play = HTMLMediaElement.prototype.play;
      HTMLMediaElement.prototype.play = function () {
        return play.call(this).then(() => {
          if (this instanceof HTMLAudioElement && this.src.startsWith("blob:")) {
            document.documentElement.dataset.fallbackPlayed = "true";
          }
        });
      };
    });
    const audioResponse = page.waitForResponse((response) => response.url().includes("/api/voice/reply?"));
    await answer.getByRole("button", { name: "Speak reply" }).click();
    const audio = await audioResponse;
    expect(audio.status()).toBe(200);
    expect(audio.headers()["content-type"]).toContain("audio/wav");
    await expect(page.locator("html")).toHaveAttribute("data-fallback-header", "RIFF");
    const manualPlay = answer.getByRole("button", { name: "Play local audio" });
    const played = page.locator("html[data-fallback-played='true']");
    await expect.poll(async () => await played.count() > 0 || await manualPlay.isVisible()).toBe(true);
    if (await manualPlay.isVisible()) await manualPlay.click();
    await expect(page.locator("html")).toHaveAttribute("data-fallback-played", "true");
  }
});

test("handles microphone permission denial and keeps typed input available", async ({ page }, info) => {
  test.skip(!process.env.PHASE2_BROWSER_PASSWORD, "Use the localhost verifier to provision the account.");
  await page.addInitScript(() => {
    navigator.mediaDevices.getUserMedia = () => Promise.reject(new DOMException("Denied", "NotAllowedError"));
  });
  await openAssistant(page, info.project.name);
  await page.getByRole("button", { name: "Start microphone" }).click();
  await expect(page.getByRole("region", { name: "Microphone recording" }).getByRole("alert"))
    .toHaveText("Allow microphone access in your browser to record.");
  await expect(page.getByRole("textbox", { name: "Message", exact: true })).toBeEnabled();
});
