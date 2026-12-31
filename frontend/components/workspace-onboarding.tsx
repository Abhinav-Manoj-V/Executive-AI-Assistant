"use client";

import { useCallback, useEffect, useState } from "react";

import { ConnectedApplications } from "@/components/connected-applications";

const steps = ["Welcome", "Applications", "Permission review"] as const;
const primary = "rounded-lg bg-accent px-4 py-2 text-sm font-semibold text-white disabled:opacity-60";
const secondary = "rounded-lg border border-border px-4 py-2 text-sm font-medium disabled:opacity-60";

export function WorkspaceOnboarding({
  workspaceId, initialStep, oauthStatus,
}: { workspaceId: string; initialStep: number; oauthStatus?: string }) {
  const [step, setStep] = useState(initialStep);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  const [reviewReady, setReviewReady] = useState(false);
  const [ready, setReady] = useState(false);
  useEffect(() => { queueMicrotask(() => setReady(true)); }, []);
  const showFinish = useCallback(() => setReviewReady(true), []);

  async function move(next: number) {
    setPending(true);
    setError("");
    try {
      const response = await fetch("/api/identity?action=onboarding/step", {
        method: "POST", headers: { "content-type": "application/json" },
        body: JSON.stringify({ step: next }),
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.detail || "Could not save onboarding.");
      if (!result.pending) window.location.replace("/");
      else {
        setReviewReady(false);
        setStep(result.step);
      }
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Could not save onboarding.");
    } finally {
      setPending(false);
    }
  }

  return (
    <div className="space-y-5">
      <ol aria-label="Onboarding progress" className="flex flex-wrap gap-2 text-sm">
        {steps.map((label, index) => (
          <li key={label} aria-current={index === step ? "step" : undefined}
            className={index === step ? "rounded-lg bg-[#e5f2ee] px-3 py-1.5 font-semibold text-accent" : "px-3 py-1.5 text-muted-foreground"}>
            {label}
          </li>
        ))}
      </ol>
      {step === 0 && <section className="rounded-xl border border-border bg-white p-5">
        <h2 className="text-xl font-semibold">Welcome to Executive AI Assistant</h2>
        <p className="mt-2 max-w-xl text-sm leading-relaxed text-muted-foreground">
          Use your workspace to organize email, meetings, tasks, and briefings. You can connect your own accounts or try sample data. Sensitive live actions require your approval.
        </p>
      </section>}
      {step === 1 && <section className="space-y-4">
        <h2 className="text-xl font-semibold">Connect applications</h2>
        <p className="text-sm text-muted-foreground">Connections are optional. Google and Microsoft handle consent on their own pages.</p>
        <ConnectedApplications workspaceId={workspaceId} setup oauthStatus={oauthStatus} />
      </section>}
      {step === 2 && <section className="space-y-4">
        <h2 className="text-xl font-semibold">Review permissions</h2>
        <p className="text-sm text-muted-foreground">Review the access granted for this workspace. You can manage or disconnect applications from Settings.</p>
        <ConnectedApplications workspaceId={workspaceId} setup review onReady={showFinish} />
      </section>}
      <div className="flex flex-wrap gap-2">
        {step > 0 && <button className={secondary} disabled={!ready || pending} onClick={() => void move(step - 1)}>Back</button>}
        <button className={primary} disabled={!ready || pending || (step === 2 && !reviewReady)} onClick={() => void move(step + 1)}>
          {step === 0 ? "Get started" : step === 1 ? "Continue to permissions" : "Finish setup"}
        </button>
        {step === 1 && <button className={secondary} disabled={!ready || pending} onClick={() => void move(2)}>Skip for now</button>}
      </div>
      {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
    </div>
  );
}
