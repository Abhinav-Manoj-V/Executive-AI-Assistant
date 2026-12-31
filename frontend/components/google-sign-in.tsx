"use client";

import { useEffect, useState } from "react";

import { authorize, integrationsApi, type Capability } from "@/lib/integrations";

export function GoogleSignIn({ register }: { register: boolean }) {
  const [enabled, setEnabled] = useState(false);
  const [pending, setPending] = useState(false);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    if (new URLSearchParams(window.location.search).get("oauth") === "failed") {
      queueMicrotask(() => setFailed(true));
    }
    void integrationsApi<Capability>("capabilities")
      .then((value) => setEnabled(value.google_signin))
      .catch(() => undefined);
  }, []);

  async function handleGoogle() {
    setPending(true);
    setFailed(false);
    try {
      await authorize("google", register ? "signup" : "signin");
    } catch {
      setPending(false);
      setFailed(true);
    }
  }

  return (
    <div className="mt-5 space-y-3">
      <div className="flex items-center gap-3 text-xs text-muted-foreground">
        <span className="h-px flex-1 bg-border" aria-hidden />or<span className="h-px flex-1 bg-border" aria-hidden />
      </div>
      <button type="button" disabled={!enabled || pending} aria-describedby="provider-help"
        className="w-full rounded-lg border border-border px-3 py-2 text-sm font-medium hover:bg-muted disabled:opacity-60"
        onClick={() => void handleGoogle()}>
        {pending ? "Opening Google…" : register ? "Sign up with Google" : "Sign in with Google"}
      </button>
      <p id="provider-help" className="text-xs leading-relaxed text-muted-foreground">
        {enabled ? "Use a personal Google or Google Workspace account. Gmail, Calendar, and Microsoft connections are managed separately in Integrations."
          : "Google account access becomes available when Google OAuth is configured for this localhost app."}
      </p>
      {failed && <p role="alert" className="text-sm text-red-700">
        Google could not open your account. Use your application password or link Google from Integrations if you already have an account. New users can choose Sign up.
      </p>}
    </div>
  );
}
