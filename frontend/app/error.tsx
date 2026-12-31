"use client";

import Link from "next/link";

export default function WorkspaceError({ reset }: { reset: () => void }) {
  return (
    <main className="mx-auto max-w-xl px-6 py-20">
      <h1 className="text-3xl font-semibold">Workspace unavailable</h1>
      <p className="mt-3 text-muted-foreground">Check the local services and try again.</p>
      <button className="mt-5 rounded-lg bg-accent px-4 py-2 text-white" onClick={reset}>Try again</button>
      <Link className="ml-4 text-accent underline" href="/status">System status</Link>
    </main>
  );
}
