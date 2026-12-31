"use client";

import Link from "next/link";
import { Bot, MessageSquarePlus, Mic, Send, UserRound, Volume2 } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { ApprovalCard } from "@/components/approval-card";
import { VoiceRecorder } from "@/components/voice-recorder";
import { CitationList } from "@/components/knowledge/citations";
import { useReplySpeech } from "@/lib/use-reply-speech";
import {
  type Approval, assistantApi, type Conversation, type ConversationItem,
} from "@/lib/assistant";

type Usage = {
  providers: { provider: string; requests: number; input_tokens: number; output_tokens: number; unconfirmed_requests: number }[];
};

function displayError(error: unknown) {
  return error instanceof Error ? error.message : "The local assistant is unavailable.";
}

export function AssistantWorkspace({ workspace, timezone, provider }: { workspace: string; timezone: string; provider?: string }) {
  const [conversations, setConversations] = useState<ConversationItem[]>([]);
  const [current, setCurrent] = useState<Conversation | null>(null);
  const [draft, setDraft] = useState("");
  const [source, setSource] = useState("mock");
  const [voiceOpen, setVoiceOpen] = useState(false);
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState("");
  const [usage, setUsage] = useState<Usage | null>(null);
  const modelEnabled = provider === "ollama" || provider === "openai";
  const retry = useRef<{ thread: string; content: string; source: string; id: string } | null>(null);
  const transcript = useRef<HTMLDivElement>(null);
  const messageInput = useRef<HTMLTextAreaElement>(null);
  const currentId = current?.id;
  const speech = useReplySpeech(currentId);
  const messageCount = current?.messages.length;

  useEffect(() => {
    let active = true;
    async function initialize() {
      try {
        const rows = await assistantApi<ConversationItem[]>();
        if (!active) return;
        setConversations(rows);
        const selected = new URLSearchParams(window.location.search).get("conversation");
        const entry = rows.find((row) => row.id === selected) ?? rows[0];
        if (entry) {
          const detail = await assistantApi<Conversation>({ conversation: entry.id });
          if (active) setCurrent(detail);
        }
      } catch (failure) {
        if (active) setError(displayError(failure));
      } finally {
        if (active) setBusy(false);
      }
    }
    void initialize();
    return () => { active = false; };
  }, []);

  useEffect(() => {
    if (modelEnabled && !busy) {
      let active = true;
      void assistantApi<Usage>({ usage: "1" }).then(data => { if (active) setUsage(data); }).catch(() => undefined);
      return () => { active = false; };
    }
  }, [modelEnabled, busy]);

  useEffect(() => {
    if (transcript.current) transcript.current.scrollTop = transcript.current.scrollHeight;
  }, [currentId, messageCount]);

  function remember(conversation: Conversation) {
    setCurrent(conversation);
    setConversations((items) => [
      { id: conversation.id, title: conversation.title, updated_at: conversation.updated_at },
      ...items.filter((item) => item.id !== conversation.id),
    ].sort((left, right) => Date.parse(right.updated_at) - Date.parse(left.updated_at)));
    const currentUrl = new URL(window.location.href);
    currentUrl.searchParams.set("conversation", conversation.id);
    window.history.replaceState(null, "", currentUrl);
  }

  async function perform(action: () => Promise<Conversation>) {
    setBusy(true);
    setError("");
    try {
      remember(await action());
    } catch (failure) {
      setError(displayError(failure));
    } finally {
      setBusy(false);
    }
  }

  async function send() {
    if (!current || !draft.trim()) return;
    const thread = current.id;
    const content = draft.trim();
    if (retry.current?.content !== content || retry.current?.thread !== thread || retry.current?.source !== source) {
      retry.current = { thread, content, source, id: crypto.randomUUID() };
    }
    const id = retry.current.id;
    await perform(async () => {
      const updated = await assistantApi<Conversation>(
        { action: "send", conversation: thread }, { content, request_id: id, provider: source },
      );
      retry.current = null;
      setDraft("");
      return updated;
    });
  }

  function review(approval: Approval, action: "decision" | "edit", payload: object) {
    if (!current) return;
    const conversation = current.id;
    void perform(async () => {
      await assistantApi<Approval>({ action, conversation, approval: approval.id }, payload);
      return assistantApi<Conversation>({ conversation });
    });
  }

  return (
    <>
      <div className="mb-5 flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-3xl font-semibold tracking-tight">Assistant</h1>
          <p className="mt-1 text-sm text-muted-foreground">Read your workspace data or prepare an email or calendar action for review.</p>
        </div>
        <span className="rounded-lg border border-[#c7ddd4] bg-[#ecf5f0] px-3 py-1 text-sm font-medium text-[#245a4d]">
          {provider === "openai" ? "OpenAI provider" : provider === "ollama" ? "Local Ollama provider" : provider === "disabled" ? "Assistant disabled" : "Mock provider"}
        </span>
      </div>
      {modelEnabled && usage && (
        <details className="mb-4 rounded-lg border bg-background px-3 py-2 text-sm">
          <summary className="cursor-pointer font-medium">Model usage today (UTC)</summary>
          {usage.providers.length ? (
            <ul className="mt-2 space-y-1 text-muted-foreground">
              {usage.providers.map(item => <li key={item.provider}>
                {item.provider} · {item.requests} requests · {item.input_tokens} input and {item.output_tokens} output tokens
                {item.unconfirmed_requests ? " · " + item.unconfirmed_requests + " without reported usage" : ""}
              </li>)}
            </ul>
          ) : <p className="mt-2 text-muted-foreground">No model requests recorded today.</p>}
        </details>
      )}
      <div className="grid items-start gap-4 lg:grid-cols-[16rem_minmax(0,1fr)]">
        <aside aria-label="Conversations" className="rounded-2xl border border-border bg-white p-4">
          <button
            className="inline-flex w-full items-center justify-center gap-2 rounded-lg bg-accent px-3 py-2 text-sm font-semibold text-white hover:bg-[#0f554c] disabled:opacity-50"
            type="button"
            disabled={busy}
            onClick={() => void perform(async () => {
              const conversation = await assistantApi<Conversation>({ action: "create" }, {});
              setDraft("");
              retry.current = null;
              return conversation;
            })}
          >
            <MessageSquarePlus size={17} aria-hidden /> New conversation
          </button>
          {conversations.length === 0 ? (
            <p className="mt-4 text-sm text-muted-foreground">No conversations yet.</p>
          ) : (
            <ul className="mt-3 max-h-72 space-y-1 overflow-y-auto lg:max-h-[32rem]">
              {conversations.map((item) => (
                <li key={item.id}>
                  <button
                    className={"w-full break-words rounded-lg px-3 py-2 text-left text-sm hover:bg-[#edf5f0] " +
                      (current?.id === item.id ? "bg-[#e5f1eb] font-semibold text-accent" : "")}
                    type="button"
                    aria-current={current?.id === item.id ? "true" : undefined}
                    disabled={busy}
                    onClick={() => void perform(async () => {
                      const conversation = await assistantApi<Conversation>({ conversation: item.id });
                      setDraft("");
                      retry.current = null;
                      return conversation;
                    })}
                  >
                    {item.title}
                  </button>
                </li>
              ))}
            </ul>
          )}
        </aside>

        <section aria-label="Conversation" className="min-w-0 rounded-2xl border border-border bg-white">
          <header className="border-b border-border px-5 py-4">
            <h2 className="break-words font-semibold">{current?.title ?? "Conversation"}</h2>
            {busy && <p role="status" className="mt-1 text-sm text-muted-foreground">Working…</p>}
            {error && <p role="alert" className="mt-1 text-sm text-red-700">{error}</p>}
          </header>
          <div ref={transcript} className="max-h-[38rem] min-h-52 overflow-y-auto p-5">
            {current && current.messages.length > 0 ? (
              <ul aria-label="Messages" className="space-y-4">
                {current.messages.map((message) => {
                  const fromUser = message.kind === "user";
                  const Icon = fromUser ? UserRound : Bot;
                  const playback = speech.playback?.messageId === message.id ? speech.playback : null;
                  const canStop = playback?.state === "playing" || playback?.state === "loading";
                  return (
                    <li key={message.id} className={"flex gap-2 " + (fromUser ? "justify-end" : "")}>
                      <span className="mt-1 rounded-full bg-[#eef5f1] p-2 text-accent self-start"><Icon size={16} aria-hidden /></span>
                      <div className={"max-w-[90%] rounded-xl px-4 py-2.5 sm:max-w-[80%] " + (fromUser ? "bg-[#e8f3ee]" : "bg-[#f2f5f4]")}>
                        <p className="text-xs font-semibold text-[#356157]">{fromUser ? "You" : "Assistant"}</p>
                        <p className="mt-1 whitespace-pre-wrap break-words text-sm">{message.content}</p>
                        {message.citations && <CitationList citations={message.citations} />}
                        {!fromUser && (
                          <>
                            <button
                              type="button"
                              className="mt-2 inline-flex items-center gap-1 text-sm font-medium text-accent"
                              onClick={() => canStop ? speech.stop() : speech.speak(message.id, message.content)}
                            >
                              <Volume2 size={14} aria-hidden />
                              {playback?.state === "loading" ? "Cancel playback"
                                : canStop ? "Stop speaking"
                                  : playback?.state === "ready" ? "Play local audio" : "Speak reply"}
                            </button>
                            {playback?.error && <p role="alert" className="mt-1 text-sm text-red-700">{playback.error}</p>}
                          </>
                        )}
                      </div>
                    </li>
                  );
                })}
              </ul>
            ) : (
              <p className="text-sm text-muted-foreground">
                {current ? 'Try “Show workspace summary” or “Set meeting privacy to private”.' : "Start a conversation to use the assistant."}
              </p>
            )}
            {current && current.approvals.length > 0 && (
              <section aria-label="Action approvals" className="mt-6 grid gap-3">
                <h2 className="text-sm font-semibold text-muted-foreground">Action approvals</h2>
                {current.approvals.map((approval) => (
                  <ApprovalCard
                    key={approval.id}
                    approval={approval}
                    workspace={workspace}
                    timezone={timezone}
                    busy={busy}
                    onDecision={(decision) => review(approval, "decision", { decision })}
                    onEdit={(proposal) => review(approval, "edit", proposal)}
                  />
                ))}
              </section>
            )}
          </div>
          {current && (
            <div className="border-t border-border px-4 py-3">
              <button
                type="button"
                aria-expanded={voiceOpen}
                className="inline-flex items-center gap-2 rounded-lg border border-border px-3 py-2 text-sm font-medium hover:border-accent"
                onClick={() => setVoiceOpen((open) => !open)}
              >
                <Mic size={16} aria-hidden /> {voiceOpen ? "Close voice input" : "Voice input"}
              </button>
              {voiceOpen && <VoiceRecorder
                key={current.id}
                disabled={busy}
                onRecordingStart={speech.stop}
                onUse={(text) => {
                  const next = draft.trim() ? draft.trimEnd() + "\n" + text : text;
                  if (next.length > 2500) return false;
                  setDraft(next);
                  messageInput.current?.focus();
                  return true;
                }}
              />}
            </div>
          )}
          <form className="border-t border-border p-4" onSubmit={(event) => { event.preventDefault(); void send(); }}>
            <div className="mb-3 flex flex-wrap items-center gap-3 text-sm">
              <label className="flex items-center gap-2 font-medium">Email and calendar source
                <select className="rounded-lg border border-border px-2 py-1" value={source}
                  onChange={(event) => setSource(event.target.value)} disabled={busy}>
                  <option value="mock">Mock</option>
                  <option value="google">Google Workspace</option>
                  <option value="microsoft">Microsoft Graph</option>
                </select>
              </label>
              {source !== "mock" && <>
                <Link className="text-accent underline" href="/integrations">View connected records</Link>
                <Link className="text-accent underline" href="/approval-centre">Approval Centre</Link>
              </>}
            </div>
            <label htmlFor="assistant-message" className="text-sm font-medium">Message</label>
            <div className="mt-2 flex flex-wrap items-end gap-2 sm:flex-nowrap">
              <textarea
                id="assistant-message"
                ref={messageInput}
                className="min-h-16 w-full flex-1 basis-full resize-y rounded-lg border border-border px-3 py-2 text-sm focus-visible:outline-2 focus-visible:outline-accent sm:basis-auto"
                maxLength={2500}
                disabled={busy || !current}
                value={draft}
                onChange={(event) => setDraft(event.target.value)}
                rows={2}
              />
              <button
                className="inline-flex items-center gap-2 rounded-lg bg-accent px-4 py-2 text-sm font-semibold text-white hover:bg-[#0f554c] disabled:opacity-50"
                disabled={busy || !draft.trim() || !current}
              >
                <Send size={16} aria-hidden /> Send
              </button>
            </div>
          </form>
        </section>
      </div>
    </>
  );
}
