import Link from "next/link";
import { Suspense } from "react";

import { LinkArrow } from "@/components/icons";
import { Card, ErrorNote, formatTime, Code, PageHeader, Skeleton } from "@/components/ui";
import { getSources, settle } from "@/lib/api";

export default function SourcesPage() {
  return (
    <>
      <PageHeader eyebrow="Connected systems" title="Where the documents come from, and which files were rejected.">
        In this demo, documents arrive by file import rather than a live link to a document system. Each file&apos;s metadata is checked first; incomplete files are rejected and listed here.
      </PageHeader>
      <Suspense fallback={<Skeleton lines={3} />}>
        <SourceCards />
      </Suspense>
    </>
  );
}

const SOURCES = [
  { format: "markdown", name: "PQP documents and converted regulations", path: "corpus/pqp, corpus/public",
    what: "PQP company facts (checked against its website), industry practice for engagements, PQP's quality system and two synthetic client engagements, plus MHRA guidance and 21 CFR 211 converted from web pages, wording unchanged." },
  { format: "pdf", name: "Public regulations and guidelines", path: "corpus/public",
    what: "EU GMP Annexes 1, 11, 13 and 16, the Annex 22 consultation draft, Part IV and ICH texts as published, parsed by page so citations carry page numbers. PQP's own SOPs stay outside the repository and are loaded only on request." },
];

async function SourceCards() {
  const res = await settle(getSources());
  if (!res.data) return <ErrorNote>API unreachable: {res.error}</ErrorNote>;
  const { documents, last_run: run } = res.data;

  return (
    <>
      <div className="grid gap-6 lg:grid-cols-2">
        {SOURCES.map((s) => {
          const rows = documents.filter((d) => d.format === s.format);
          const total = rows.reduce((n, d) => n + d.count, 0);
          return (
            <Card key={s.format} title={s.name}
              aside={<span className="rounded-full bg-page px-2 py-0.5 text-xs text-body ring-1 ring-inset ring-line">File import · demo</span>}>
              <p className="text-sm text-body">{s.what}</p>
              <p className="mt-2 text-xs text-faint"><Code mono>{s.path}</Code> · {s.format}</p>
              <p className="mt-3 text-2xl font-semibold text-strong">{total}</p>
              <p className="text-xs text-faint">document version(s)</p>
              <ul className="mt-2 text-xs text-muted">
                {rows.map((d) => (
                  <li key={`${d.client}-${d.status}`}>
                    {d.count} {d.status}{d.client ? `, ${d.client} only` : d.tenant === "public" ? ", public" : ", shared"}
                  </li>
                ))}
              </ul>
            </Card>
          );
        })}
      </div>
      <Card title="Last import"
        aside={<Link href="/documents" className="text-sm text-muted hover:underline">Document library <LinkArrow /></Link>}>
        {run ? (
          <div className="flex flex-col gap-2 text-sm">
            <p className="text-body">
              {formatTime(run.recorded_at)} · audit <Code>#{run.audit_seq}</Code> · {run.unchanged} unchanged ·{" "}
              {run.ingested.length} new · {run.metadata_updated.length} metadata updated · {run.withdrawn.length} withdrawn
            </p>
            {run.rejected.length > 0 && (
              <div className="rounded-xl border border-wait/40 bg-wait-bg p-3">
                <p className="text-sm font-medium text-wait-text">Rejected ({run.rejected.length}): not loaded until fixed</p>
                <ul className="mt-1 text-xs text-wait-text">
                  {run.rejected.map((r) => <li key={r.source}><Code>{r.source}</Code>: {r.problems.join(", ")}</li>)}
                </ul>
              </div>
            )}
            <p className="text-xs text-faint">
              Re-run with <Code mono>uv run python -m app.ingest</Code>. Unchanged files are skipped; a document removed from its source is withdrawn.
            </p>
          </div>
        ) : (
          <p className="text-sm text-faint">No import has been recorded yet.</p>
        )}
      </Card>
    </>
  );
}
