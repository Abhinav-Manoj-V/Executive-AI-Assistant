"use client";

import { type FormEvent, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";

import { roleLabel, type Visibility, type Workspace } from "@/lib/workspace";

const input = "w-full rounded-lg border border-border bg-white px-3 py-2 text-sm focus-visible:outline-2 focus-visible:outline-accent";
const primary = "rounded-lg bg-accent px-4 py-2 text-sm font-semibold text-white hover:bg-[#0f554c] disabled:opacity-60 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent";

function useFormReady() {
  const [ready, setReady] = useState(false);
  useEffect(() => {
    queueMicrotask(() => setReady(true));
  }, []);
  return ready;
}

function useMutation(action: string) {
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  async function submit(values: Record<string, string>, onSuccess: () => void, success = "") {
    setPending(true);
    setError("");
    setMessage("");
    try {
      const response = await fetch("/api/identity?action=" + encodeURIComponent(action), {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify(values),
      });
      if (!response.ok) {
        const data = await response.json().catch(() => null);
        setError(typeof data?.detail === "string" ? data.detail : "The request failed. Try again.");
        return;
      }
      setMessage(success);
      onSuccess();
    } catch {
      setError("Could not reach the local API.");
    } finally {
      setPending(false);
    }
  }

  return { error, message, pending, submit };
}

function Feedback({ error, message }: { error: string; message?: string }) {
  if (error) return <p role="alert" className="mt-2 text-sm text-red-700">{error}</p>;
  if (message) return <p role="status" className="mt-2 text-sm text-accent">{message}</p>;
  return null;
}

function values(event: FormEvent<HTMLFormElement>) {
  event.preventDefault();
  return new FormData(event.currentTarget);
}

export function LoginForm() {
  const action = useMutation("auth/login");
  const ready = useFormReady();
  return (
    <form method="post" className="mt-6" onSubmit={(event) => {
      const data = values(event);
      void action.submit(
        { email: String(data.get("email")), password: String(data.get("password")) },
        () => window.location.replace("/account/continue"),
      );
    }}>
      <fieldset disabled={!ready} className="space-y-4">
        <label className="block space-y-1.5">
          <span className="text-sm font-medium">Email address</span>
          <input className={input} type="email" name="email" autoComplete="username" maxLength={254} required />
        </label>
        <label className="block space-y-1.5">
          <span className="text-sm font-medium">Password</span>
          <input className={input} type="password" name="password" autoComplete="current-password" maxLength={128} required />
        </label>
        <button className={primary + " w-full"} disabled={action.pending}>
          {action.pending ? "Signing in…" : "Sign in"}
        </button>
        <Feedback error={action.error} />
      </fieldset>
    </form>
  );
}

function NewPasswordFields({ label }: { label: string }) {
  return (
    <>
      <label className="block space-y-1.5">
        <span className="text-sm font-medium">{label}</span>
        <input className={input} type="password" name="password" autoComplete="new-password"
          minLength={15} maxLength={128} required />
      </label>
      <label className="block space-y-1.5">
        <span className="text-sm font-medium">Confirm password</span>
        <input className={input} type="password" name="password_confirmation" autoComplete="new-password"
          minLength={15} maxLength={128} required />
      </label>
      <p className="text-xs text-muted-foreground">Use at least 15 characters. A passphrase works well.</p>
    </>
  );
}

export function RegisterForm() {
  const action = useMutation("auth/register");
  const ready = useFormReady();
  return (
    <form method="post" className="mt-6" onSubmit={(event) => {
      const data = values(event);
      void action.submit(
        {
          full_name: String(data.get("full_name")),
          email: String(data.get("email")),
          password: String(data.get("password")),
          password_confirmation: String(data.get("password_confirmation")),
        },
        () => window.location.replace("/setup"),
      );
    }}>
      <fieldset disabled={!ready} className="space-y-4">
        <label className="block space-y-1.5">
          <span className="text-sm font-medium">Full name</span>
          <input className={input} name="full_name" autoComplete="name" maxLength={160} required />
        </label>
        <label className="block space-y-1.5">
          <span className="text-sm font-medium">Email address</span>
          <input className={input} type="email" name="email" autoComplete="username" maxLength={254} required />
        </label>
        <NewPasswordFields label="Password" />
        <button className={primary + " w-full"} disabled={action.pending}>
          {action.pending ? "Creating account…" : "Create account"}
        </button>
        <Feedback error={action.error} />
      </fieldset>
    </form>
  );
}

export function LogoutButton() {
  const action = useMutation("auth/logout");
  return (
    <div>
      <button
        className="mt-3 rounded-lg border border-white/25 px-3 py-1.5 text-sm hover:bg-white/10 disabled:opacity-60"
        type="button"
        disabled={action.pending}
        onClick={() => void action.submit({}, () => window.location.replace("/login"))}
      >
        Sign out
      </button>
      {action.error && <p role="alert" className="mt-2 text-sm text-red-200">{action.error}</p>}
    </div>
  );
}

export function WorkspaceSwitcher({ active, workspaces }: { active: string; workspaces: Workspace[] }) {
  const router = useRouter();
  const action = useMutation("workspaces/switch");
  if (workspaces.length < 2) return null;
  return (
    <form className="w-full sm:w-auto" onSubmit={(event) => {
      const data = values(event);
      void action.submit({ workspace_id: String(data.get("workspace")) }, () => router.refresh());
    }}>
      <label htmlFor="workspace" className="text-sm font-medium">Workspace</label>
      <div className="mt-1.5 flex gap-2">
        <select id="workspace" name="workspace" className={input} defaultValue={active}>
          {workspaces.map((workspace) => (
            <option value={workspace.id} key={workspace.id}>
              {workspace.name} · {roleLabel(workspace.role)}
            </option>
          ))}
        </select>
        <button className={primary} disabled={action.pending}>Open</button>
      </div>
      <Feedback error={action.error} />
    </form>
  );
}

export function ProfileSettings({ timezone }: { timezone: string }) {
  const router = useRouter();
  const action = useMutation("me/settings");
  return (
    <form className="mt-4" onSubmit={(event) => {
      const data = values(event);
      void action.submit({ timezone: String(data.get("timezone")) }, () => router.refresh(), "Settings saved.");
    }}>
      <label className="block space-y-1.5">
        <span className="text-sm font-medium">Time zone</span>
        <input className={input} name="timezone" defaultValue={timezone} maxLength={64} required />
      </label>
      <p className="mt-1.5 text-sm text-muted-foreground">Use an IANA time zone such as Asia/Kolkata or Europe/London.</p>
      <button className={primary + " mt-3"} disabled={action.pending}>Save settings</button>
      <Feedback error={action.error} message={action.message} />
    </form>
  );
}

export function ProfileName({ name }: { name: string }) {
  const router = useRouter();
  const action = useMutation("me/profile");
  return (
    <form className="mt-4" onSubmit={(event) => {
      const data = values(event);
      void action.submit({ full_name: String(data.get("full_name")) }, () => router.refresh(), "Name saved.");
    }}>
      <label className="block space-y-1.5">
        <span className="text-sm font-medium">Full name</span>
        <input className={input} name="full_name" autoComplete="name" defaultValue={name} maxLength={160} required />
      </label>
      <button className={primary + " mt-3"} disabled={action.pending}>Save name</button>
      <Feedback error={action.error} message={action.message} />
    </form>
  );
}

export function PasswordChange({ hasPassword }: { hasPassword: boolean }) {
  const action = useMutation("me/password");
  const ready = useFormReady();
  if (!hasPassword) return <p className="mt-2 text-sm text-muted-foreground">This application account uses Google sign-in.</p>;

  return (
    <form method="post" className="mt-4" onSubmit={(event) => {
      const form = event.currentTarget;
      const data = values(event);
      void action.submit(
        {
          current_password: String(data.get("current_password")),
          password: String(data.get("password")),
          password_confirmation: String(data.get("password_confirmation")),
        },
        () => form.reset(),
        "Password changed. Other sessions have been signed out.",
      );
    }}>
      <fieldset disabled={!ready} className="space-y-3">
        <label className="block space-y-1.5">
          <span className="text-sm font-medium">Current password</span>
          <input className={input} type="password" name="current_password" autoComplete="current-password" maxLength={128} required />
        </label>
        <NewPasswordFields label="New password" />
        <button className={primary} disabled={action.pending}>Change password</button>
        <Feedback error={action.error} message={action.message} />
      </fieldset>
    </form>
  );
}

export function LocalEmailVerification({ verified }: { verified: boolean }) {
  const action = useMutation("me/email-verification/request");
  if (verified) return <p className="mt-2 text-sm text-accent">Local test inbox verified</p>;
  return (
    <div className="mt-3 space-y-2">
      <p className="text-sm text-muted-foreground">Verify your local test inbox to enable password recovery.</p>
      <button type="button" className={primary} disabled={action.pending}
        onClick={() => void action.submit({}, () => undefined, "Check your local mail catcher for the verification link.")}>
        Send verification link
      </button>
      <Feedback error={action.error} message={action.message} />
    </div>
  );
}

export function ForgotPasswordForm() {
  const action = useMutation("auth/password-reset/request");
  const ready = useFormReady();
  return (
    <form method="post" className="mt-6" onSubmit={(event) => {
      const data = values(event);
      void action.submit({ email: String(data.get("email")) }, () => undefined,
        "If this account has a verified local inbox, you’ll receive a password reset link.");
    }}>
      <fieldset disabled={!ready || action.pending} className="space-y-4">
        <label className="block space-y-1.5">
          <span className="text-sm font-medium">Email address</span>
          <input className={input} type="email" name="email" autoComplete="username" maxLength={254} required />
        </label>
        <button className={primary}>Send reset link</button>
      </fieldset>
      <Feedback error={action.error} message={action.message} />
    </form>
  );
}

export function AccountLinkForm({ verify = false }: { verify?: boolean }) {
  const action = useMutation(verify ? "me/email-verification/confirm" : "auth/password-reset/confirm");
  const [token, setToken] = useState("");
  const [complete, setComplete] = useState(false);
  const [checked, setChecked] = useState(false);
  useEffect(() => {
    queueMicrotask(() => {
      const fragment = new URLSearchParams(window.location.hash.slice(1));
      const value = fragment.get("token");
      if (value && /^[A-Za-z0-9_-]{43}$/.test(value)) setToken(value);
      if (window.location.hash) window.history.replaceState(window.history.state, "", window.location.pathname);
      setChecked(true);
    });
  }, []);

  if (complete) return (
    <p className="mt-4 text-sm text-accent" role="status">
      {verify ? "Local test inbox verified." : "Password reset. Sign in with your new password."}
    </p>
  );
  if (checked && !token) return <p className="mt-4 text-sm text-red-700" role="alert">Open the link from your local email.</p>;

  return (
    <form method="post" className="mt-6" onSubmit={(event) => {
      const data = values(event);
      void action.submit(verify ? { token } : {
        token,
        password: String(data.get("password")),
        password_confirmation: String(data.get("password_confirmation")),
      }, () => {
        setToken("");
        setComplete(true);
      });
    }}>
      <fieldset className="space-y-4" disabled={!token || action.pending}>
        {!verify && <NewPasswordFields label="New password" />}
        <button className={primary}>{verify ? "Verify local email" : "Reset password"}</button>
      </fieldset>
      <Feedback error={action.error} />
      {verify && action.error && <Link href="/login" target="_blank" rel="noreferrer" className="mt-2 inline-block text-sm text-accent underline">
        Sign in in another tab
      </Link>}
    </form>
  );
}

export function WorkspacePolicy({ visibility }: { visibility: Visibility }) {
  const router = useRouter();
  const action = useMutation("workspace/policy");
  return (
    <form className="mt-4" onSubmit={(event) => {
      const data = values(event);
      void action.submit(
        { meeting_visibility: String(data.get("visibility")) },
        () => router.refresh(),
        "Policy saved.",
      );
    }}>
      <label className="block space-y-1.5">
        <span className="text-sm font-medium">Meeting visibility</span>
        <select className={input} name="visibility" defaultValue={visibility}>
          <option value="private">Private</option>
          <option value="workspace">Workspace members</option>
        </select>
      </label>
      <button className={primary + " mt-3"} disabled={action.pending}>Save policy</button>
      <Feedback error={action.error} message={action.message} />
    </form>
  );
}
