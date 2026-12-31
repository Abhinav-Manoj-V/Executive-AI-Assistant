import { ArrowUpRight, FileText } from "lucide-react";
import Link from "next/link";
import { labels, sourceUrl, type Citation } from "@/lib/knowledge";

export function CitationList({ citations }: { citations: Citation[] }) {
  if (!citations.length) return null;
  return (
    <ol className="mt-3 grid gap-2" aria-label="Source citations">
      {citations.map((source) => (
        <li key={source.chunk_id} className="min-w-0 rounded-xl border border-[#dbe8df] bg-[#f2f7f4] px-4 py-3">
          <blockquote className="break-words text-sm leading-relaxed">{source.quote}</blockquote>
          <Link href={sourceUrl(source)} className="mt-2 inline-flex items-start gap-1.5 break-words text-xs font-semibold leading-relaxed text-accent underline underline-offset-2">
            <FileText className="mt-0.5 shrink-0" size={14} aria-hidden />
            <span>{source.title} · {source.locator}</span>
            <ArrowUpRight className="mt-0.5 shrink-0" size={13} aria-hidden />
          </Link>
          <p className="mt-1 text-xs text-muted-foreground">{labels[source.kind] ?? source.kind}</p>
        </li>
      ))}
    </ol>
  );
}
