"use client";

import { Mic, Square } from "lucide-react";
import { useEffect, useRef, useState } from "react";

const cap = 24 * 1024 * 1024;
const maximumMs = 20 * 60 * 1000;
const mimeTypes = ["audio/webm;codecs=opus", "audio/ogg;codecs=opus", "audio/mp4"];
const button = "inline-flex items-center gap-2 rounded-lg border border-border px-3 py-2 text-sm disabled:opacity-50";

export function MeetingRecording({ consent, upload }: { consent: boolean; upload: (audio: Blob) => Promise<boolean> }) {
  const [mode, setMode] = useState<"idle" | "starting" | "recording" | "finishing">("idle");
  const [clip, setClip] = useState<Blob | null>(null);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");
  const active = useRef<{ recorder: MediaRecorder; stream: MediaStream; timer: number } | null>(null);
  const generation = useRef(0);
  const hasConsent = useRef(consent);

  useEffect(() => () => {
    generation.current += 1;
    const job = active.current;
    if (job) {
      window.clearTimeout(job.timer);
      job.recorder.onstop = null;
      job.recorder.ondataavailable = null;
      job.recorder.onerror = null;
      if (job.recorder.state !== "inactive") job.recorder.stop();
      job.stream.getTracks().forEach((track) => track.stop());
    }
  }, []);

  function stop() {
    if (active.current?.recorder.state === "recording") {
      setMode("finishing");
      active.current.recorder.stop();
    }
  }

  useEffect(() => {
    hasConsent.current = consent;
  }, [consent]);

  async function start() {
    if (!consent) return;
    const token = ++generation.current;
    setError("");
    setMode("starting");
    let stream: MediaStream | undefined;
    try {
      if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
        throw new Error("Microphone recording requires a supported browser on localhost.");
      }
      const format = mimeTypes.find((type) => MediaRecorder.isTypeSupported(type));
      if (!format) throw new Error("This browser has no supported audio recording format.");
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      if (token !== generation.current || !hasConsent.current) {
        stream.getTracks().forEach((track) => track.stop());
        if (token === generation.current) setMode("idle");
        return;
      }
      const input = stream;
      const recorder = new MediaRecorder(input, { mimeType: format, audioBitsPerSecond: 64000 });
      const chunks: Blob[] = [];
      let size = 0;
      let failed = false;
      recorder.ondataavailable = ({ data }) => {
        size += data.size;
        if (size <= cap) chunks.push(data);
        else stop();
      };
      recorder.onerror = () => { failed = true; stop(); };
      recorder.onstop = () => {
        if (active.current) window.clearTimeout(active.current.timer);
        input.getTracks().forEach((track) => track.stop());
        active.current = null;
        if (token !== generation.current) return;
        setMode("idle");
        if (failed || !size || size > cap) {
          setError("The recording could not be prepared. Try a shorter recording.");
          return;
        }
        setClip(new Blob(chunks, { type: recorder.mimeType || format }));
      };
      recorder.start(500);
      active.current = { recorder, stream: input, timer: window.setTimeout(stop, maximumMs) };
      setMode("recording");
    } catch (failure) {
      stream?.getTracks().forEach((track) => track.stop());
      if (token !== generation.current) return;
      setMode("idle");
      setError(failure instanceof DOMException && failure.name === "NotAllowedError"
        ? "Allow microphone access in your browser to record."
        : failure instanceof Error ? failure.message : "The microphone is unavailable.");
    }
  }

  async function send() {
    if (!clip || !consent) return;
    setSending(true);
    try {
      if (await upload(clip)) setClip(null);
    } finally {
      setSending(false);
    }
  }

  return (
    <div className="flex flex-wrap items-center gap-2">
      {mode === "idle" && !clip && <button type="button" className={button} disabled={!consent} onClick={() => void start()}><Mic size={16} aria-hidden /> Record meeting</button>}
      {mode === "starting" && <span role="status">Waiting for microphone permission…</span>}
      {mode === "recording" && <><span role="status" className="text-red-700">Recording meeting…</span><button type="button" className={button} onClick={stop}><Square size={14} aria-hidden /> Stop recording</button></>}
      {mode === "finishing" && <span role="status">Preparing recording…</span>}
      {clip && <><button type="button" className={button} disabled={!consent || sending} onClick={() => void send()}>Upload recording</button><button type="button" className={button} disabled={sending} onClick={() => setClip(null)}>Discard</button></>}
      {error && <p role="alert" className="w-full text-red-700">{error}</p>}
    </div>
  );
}
