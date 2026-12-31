export const MAX_RECORDING_BYTES = 8 * 1024 * 1024;
export const MAX_RECORDING_MS = 25_000;

type Transcript = { text: string; language: string; duration_seconds: number };

export async function transcribeRecording(recording: Blob, signal: AbortSignal): Promise<Transcript> {
  const response = await fetch("/api/voice", {
    method: "POST",
    headers: { "content-type": recording.type },
    body: recording,
    signal,
  });
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    throw new Error(typeof data?.detail === "string" ? data.detail : "Could not transcribe the recording.");
  }
  if (typeof data?.text !== "string" || !data.text.trim()) {
    throw new Error("No clear speech was detected. Try another recording.");
  }
  return data;
}
