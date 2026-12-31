"use client";

import { Mic, Square } from "lucide-react";
import { useEffect, useId, useRef, useState } from "react";

import { MAX_RECORDING_BYTES, MAX_RECORDING_MS, transcribeRecording } from "@/lib/voice";

type Phase = "idle" | "permission" | "recording" | "stopping" | "captured" | "transcribing" | "review";
type Capture = { stream: MediaStream; recorder: MediaRecorder; timer?: number };
const formats = ["audio/webm;codecs=opus", "audio/ogg;codecs=opus", "audio/mp4", "audio/webm", "audio/ogg"];
const button = "inline-flex items-center gap-2 rounded-lg border border-border px-3 py-2 text-sm font-medium hover:border-accent disabled:opacity-50";

function release(capture: Capture) {
  if (capture.timer !== undefined) window.clearTimeout(capture.timer);
  capture.stream.getTracks().forEach((track) => track.stop());
}

function cancelCapture(capture: Capture) {
  capture.recorder.onstop = null;
  capture.recorder.ondataavailable = null;
  capture.recorder.onerror = null;
  if (capture.recorder.state !== "inactive") capture.recorder.stop();
  release(capture);
}

function microphoneError(error: unknown) {
  if (error instanceof DOMException) {
    if (error.name === "NotAllowedError" || error.name === "SecurityError") {
      return "Allow microphone access in your browser to record.";
    }
    if (error.name === "NotFoundError") return "Connect a microphone and try again.";
    if (error.name === "NotReadableError") return "The microphone is unavailable. Try again.";
  }
  return error instanceof Error ? error.message : "Microphone recording could not start.";
}

export function VoiceRecorder({
  disabled, onUse, onRecordingStart,
}: {
  disabled: boolean;
  onUse: (transcript: string) => boolean;
  onRecordingStart: () => void;
}) {
  const [phase, setPhase] = useState<Phase>("idle");
  const [recording, setRecording] = useState<Blob | null>(null);
  const [transcript, setTranscript] = useState("");
  const [error, setError] = useState("");
  const session = useRef(0);
  const active = useRef<Capture | null>(null);
  const upload = useRef<AbortController | null>(null);
  const transcriptId = useId();

  useEffect(() => {
    return () => {
      session.current += 1;
      upload.current?.abort();
      if (active.current) cancelCapture(active.current);
    };
  }, []);

  function reset() {
    session.current += 1;
    upload.current?.abort();
    if (active.current) cancelCapture(active.current);
    active.current = null;
    setRecording(null);
    setTranscript("");
    setError("");
    setPhase("idle");
  }

  function stop() {
    const capture = active.current;
    if (capture?.recorder.state !== "recording") return;
    if (capture.timer !== undefined) window.clearTimeout(capture.timer);
    setPhase("stopping");
    capture.recorder.stop();
  }

  async function record() {
    const run = ++session.current;
    let stream: MediaStream | undefined;
    setPhase("permission");
    setError("");
    try {
      if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
        throw new Error("Microphone recording requires a supported browser on localhost.");
      }
      const format = formats.find((mime) => MediaRecorder.isTypeSupported(mime));
      if (!format) throw new Error("This browser has no supported recording format.");
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      if (run !== session.current) {
        stream.getTracks().forEach((track) => track.stop());
        return;
      }
      const recorder = new MediaRecorder(stream, { mimeType: format });
      const capture: Capture = { recorder, stream };
      active.current = capture;
      const chunks: Blob[] = [];
      let bytes = 0;
      recorder.ondataavailable = (event) => {
        if (run !== session.current || event.data.size === 0) return;
        bytes += event.data.size;
        if (bytes <= MAX_RECORDING_BYTES) chunks.push(event.data);
        else stop();
      };
      recorder.onstop = () => {
        release(capture);
        if (run !== session.current) return;
        active.current = null;
        if (bytes === 0 || bytes > MAX_RECORDING_BYTES) {
          setError(bytes === 0 ? "No audio was recorded. Try again." : "The recording is too large. Try a shorter clip.");
          setPhase("idle");
          return;
        }
        setRecording(new Blob(chunks, { type: recorder.mimeType || format }));
        setPhase("captured");
      };
      recorder.onerror = () => {
        if (run !== session.current) return;
        reset();
        setError("Recording stopped unexpectedly. Try again.");
      };
      onRecordingStart();
      recorder.start(250);
      capture.timer = window.setTimeout(stop, MAX_RECORDING_MS);
      setPhase("recording");
    } catch (failure) {
      stream?.getTracks().forEach((track) => track.stop());
      if (run === session.current) {
        reset();
        setError(microphoneError(failure));
      }
    }
  }

  async function transcribe() {
    if (!recording) return;
    const run = session.current;
    const controller = new AbortController();
    upload.current = controller;
    setPhase("transcribing");
    setError("");
    try {
      const result = await transcribeRecording(recording, controller.signal);
      if (run === session.current) {
        setTranscript(result.text);
        setPhase("review");
      }
    } catch (failure) {
      if (run === session.current) {
        setError(failure instanceof Error ? failure.message : "Transcription could not finish.");
        setPhase("captured");
      }
    } finally {
      if (upload.current === controller) upload.current = null;
    }
  }

  return (
    <section aria-label="Microphone recording" className="mt-3 rounded-xl border border-border bg-[#f8fbf9] p-3 text-sm">
      {phase === "idle" && (
        <>
          <p className="mb-2 text-muted-foreground">Record up to 25 seconds. You’ll choose when to transcribe it.</p>
          <button type="button" className={button} disabled={disabled} onClick={() => void record()}>
            <Mic size={16} aria-hidden /> Start microphone
          </button>
        </>
      )}
      {phase === "permission" && <p role="status">Waiting for microphone permission…</p>}
      {phase === "recording" && (
        <>
          <p role="status" className="mb-2 font-medium text-red-700">Recording microphone…</p>
          <button type="button" className={button} onClick={stop}><Square size={14} aria-hidden /> Stop recording</button>
        </>
      )}
      {phase === "stopping" && <p role="status">Preparing recording…</p>}
      {phase === "captured" && (
        <>
          <p role="status" className="mb-2">Recording ready.</p>
          <button type="button" className={button} disabled={disabled} onClick={() => void transcribe()}>Transcribe recording</button>
        </>
      )}
      {phase === "transcribing" && <p role="status">Transcribing locally with Whisper…</p>}
      {phase === "review" && (
        <div className="grid gap-2">
          <label htmlFor={transcriptId} className="font-medium">Transcript</label>
          <textarea
            id={transcriptId} className="w-full rounded-lg border border-border bg-white p-2"
            value={transcript} maxLength={2500} rows={3} onChange={(event) => setTranscript(event.target.value)}
          />
          <button type="button" className={button + " justify-self-start"} disabled={disabled || !transcript.trim()} onClick={() => {
            if (onUse(transcript.trim())) reset();
            else setError("The combined message is too long. Shorten the transcript or the message draft.");
          }}>Add transcript to message</button>
        </div>
      )}
      {phase !== "idle" && <button type="button" className="ml-2 px-3 py-2 font-medium text-muted-foreground hover:text-accent" onClick={reset}>Discard recording</button>}
      {error && <p role="alert" className="mt-2 text-red-700">{error}</p>}
    </section>
  );
}
