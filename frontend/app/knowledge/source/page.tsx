import { ArrowLeft } from "lucide-react";
import Link from "next/link";
import { cookies } from "next/headers";
import { backendUrl, sessionCookie, sessionHeaders } from "@/lib/backend";
import { getDashboard } from "@/lib/dashboard";
import { labels, type SourceExcerpt } from "@/lib/knowledge";

const uuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export default async function KnowledgeSourcePage({ searchParams }: {
  searchParams: Promise<{ document?: string; chunk?: string }>;
}) {
  await getDashboard();
  const { document, chunk } = await searchParams;
  let excerpt: SourceExcerpt | null = null;
  if (typeof document === "string" && typeof chunk === "string" && uuid.test(document) && uuid.test(chunk)) {
    const store = await cookies();
    const response = await fetch(backendUrl("/api/v1/documents/" + document + "/chunks/" + chunk), {
      headers: sessionHeaders(store.get(sessionCookie)?.value), cache: "no-store", signal: AbortSignal.timeout(6500),
    }).catch(() => null);
    if (response?.ok) excerpt = await response.json();
  }
  return (
    <main className="mx-auto min-h-screen max-w-4xl px-4 py-6 sm:px-8">
      <Link href="/knowledge" className="inline-flex items-center gap-2 text-sm font-medium text-accent"><ArrowLeft size={16} aria-hidden /> Knowledge</Link>
      <article className="mt-5 rounded-2xl border border-border bg-white p-5 sm:p-7">
        {excerpt ? (
          <>
            <p className="text-sm text-muted-foreground">{labels[excerpt.kind] ?? excerpt.kind} · {excerpt.locator}</p>
            <h1 className="mt-2 break-words text-2xl font-semibold">{excerpt.title}</h1>
            <blockquote className="mt-5 whitespace-pre-wrap break-words border-l-2 border-accent pl-4 leading-relaxed">{excerpt.content}</blockquote>
          </>
        ) : (
          <><h1 className="text-2xl font-semibold">Source unavailable</h1><p className="mt-2 text-sm text-muted-foreground">This citation may have been updated, removed, or restricted.</p></>
        )}
      </article>
    </main>
  );
}
