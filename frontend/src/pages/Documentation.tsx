import { useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";
import { marked } from "marked";
import { api } from "../services/api";
import { Card, EmptyState, ErrorState, Loading, PageHeader } from "../components/ui";

const escape = (s: string) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");

export default function Documentation() {
  const { slug = "README" } = useParams();
  const index = useQuery({ queryKey: ["docs"], queryFn: () => api.get<{ slug: string; title: string }[]>("/documentation") });
  const page = useQuery({ queryKey: ["doc", slug], queryFn: () => api.get<string>(`/documentation/${slug}`) });
  // Docs come from this repository; raw HTML is escaped before Markdown rendering as defence in depth.
  const html = useMemo(() => (page.data ? (marked.parse(escape(page.data), { async: false }) as string) : ""), [page.data]);
  return (
    <div className="space-y-4">
      <PageHeader title="Documentation" subtitle="Architecture, rules, data model, security and evaluation documentation served from the repository's docs folder." />
      <div className="grid gap-4 lg:grid-cols-[240px_1fr]">
        <Card bodyClass="p-2">
          {index.data?.length ? (
            <ul className="space-y-0.5">
              {index.data.map((d) => (
                <li key={d.slug}><Link to={`/documentation/${d.slug}`} className={`block rounded px-2 py-1.5 text-sm ${d.slug === slug ? "bg-accent-soft font-medium text-accent" : "text-ink-2 hover:bg-surface-2"}`}>{d.title}</Link></li>
              ))}
              <li className="mt-2 border-t border-line pt-2"><a className="block rounded px-2 py-1.5 text-sm text-ink-2 hover:bg-surface-2" href="/docs" target="_blank" rel="noreferrer">OpenAPI (Swagger) ↗</a></li>
            </ul>
          ) : index.isLoading ? <Loading /> : <EmptyState title="No documentation found" />}
        </Card>
        <Card>
          {page.error ? <ErrorState error={page.error} /> : !page.data ? <Loading /> : (
            <article className="doc max-w-none text-[14.5px] leading-relaxed" dangerouslySetInnerHTML={{ __html: html }} />
          )}
        </Card>
      </div>
    </div>
  );
}
