"use client";

import { useCallback, useEffect, useRef, useState } from "react";

type Playback = {
  messageId: string;
  scope?: string;
  state: "loading" | "playing" | "ready" | "error";
  error?: string;
};
type Job = {
  messageId: string;
  controller: AbortController;
  utterance?: SpeechSynthesisUtterance;
  audio?: HTMLAudioElement;
  url?: string;
};

export function useReplySpeech(scope?: string) {
  const current = useRef<Job | null>(null);
  const [playback, setPlayback] = useState<Playback | null>(null);

  const release = useCallback(() => {
    const job = current.current;
    if (!job) return;
    current.current = null;
    job.controller.abort();
    if (job.utterance) window.speechSynthesis.cancel();
    if (job.audio) {
      job.audio.pause();
      job.audio.removeAttribute("src");
      job.audio.load();
    }
    if (job.url) URL.revokeObjectURL(job.url);
  }, []);

  useEffect(() => () => release(), [scope, release]);

  function stop() {
    release();
    setPlayback(null);
  }

  function finish(job: Job) {
    if (current.current === job) stop();
  }

  function fail(job: Job, error: string) {
    if (current.current !== job) return;
    release();
    setPlayback({ scope, messageId: job.messageId, state: "error", error });
  }

  async function play(job: Job) {
    if (!job.audio || current.current !== job) return;
    try {
      await job.audio.play();
      if (current.current === job) setPlayback({ scope, messageId: job.messageId, state: "playing" });
    } catch (error) {
      if (current.current !== job) return;
      if (error instanceof DOMException && error.name === "NotAllowedError") {
        setPlayback({ scope, messageId: job.messageId, state: "ready" });
      } else {
        fail(job, "The browser could not play this reply.");
      }
    }
  }

  async function fallback(job: Job) {
    if (!scope || current.current !== job) return;
    job.utterance = undefined;
    setPlayback({ scope, messageId: job.messageId, state: "loading" });
    try {
      const params = new URLSearchParams({ conversation: scope, message: job.messageId });
      const response = await fetch("/api/voice/reply?" + params, {
        method: "POST", signal: job.controller.signal,
      });
      if (!response.ok) {
        const result = await response.json().catch(() => null);
        throw new Error(typeof result?.detail === "string" ? result.detail : "Local playback is unavailable.");
      }
      const clip = await response.blob();
      if (current.current !== job) return;
      job.url = URL.createObjectURL(clip);
      job.audio = new Audio(job.url);
      job.audio.onended = () => finish(job);
      job.audio.onerror = () => fail(job, "The browser could not play this reply.");
      await play(job);
    } catch (error) {
      fail(job, error instanceof Error ? error.message : "Local playback is unavailable.");
    }
  }

  function speak(messageId: string, text: string) {
    const existing = current.current;
    if (existing?.messageId === messageId && playback?.state === "ready") {
      void play(existing);
      return;
    }
    stop();
    const job: Job = { messageId, controller: new AbortController() };
    current.current = job;
    if (!("speechSynthesis" in window) || typeof SpeechSynthesisUtterance === "undefined") {
      void fallback(job);
      return;
    }

    const voices = window.speechSynthesis.getVoices().filter((voice) => voice.localService);
    const locale = navigator.language.toLowerCase();
    const voice = voices.find((item) => item.lang.toLowerCase() === locale)
      ?? voices.find((item) => item.lang.toLowerCase().split("-")[0] === locale.split("-")[0])
      ?? voices.find((item) => item.default)
      ?? voices[0];
    if (!voice) {
      void fallback(job);
      return;
    }

    try {
      const utterance = new SpeechSynthesisUtterance(text);
      utterance.voice = voice;
      utterance.lang = voice.lang;
      utterance.onend = () => finish(job);
      utterance.onerror = () => void fallback(job);
      job.utterance = utterance;
      setPlayback({ scope, messageId, state: "playing" });
      window.speechSynthesis.speak(utterance);
    } catch {
      void fallback(job);
    }
  }

  return { playback: playback?.scope === scope ? playback : null, speak, stop };
}
