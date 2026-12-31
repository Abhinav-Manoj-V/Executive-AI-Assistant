import type { ReactNode } from "react";
import Link from "next/link";

export function AccountMessagePage({ title, children }: { title: string; children: ReactNode }) {
  return (
    <main className="mx-auto max-w-lg px-5 py-12 sm:py-20">
      <section className="rounded-2xl border border-border bg-white p-6 sm:p-8">
        <h1 className="text-3xl font-semibold">{title}</h1>
        {children}
        <Link href="/login" className="mt-6 inline-block text-sm font-medium text-accent underline">Back to sign in</Link>
      </section>
    </main>
  );
}
