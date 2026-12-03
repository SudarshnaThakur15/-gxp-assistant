import Link from "next/link";
import { redirect } from "next/navigation";
import { Suspense } from "react";

import { LinkArrow } from "@/components/icons";
import { DraftList, draftTitles } from "@/components/draft-list";
import { Card, EmptyState, ErrorNote, Code, PageHeader, Skeleton } from "@/components/ui";
import { getDraftCount, getDrafts, getQueue, getReviewCount, settle } from "@/lib/api";
import { getCurrentPersona } from "@/lib/persona";
import { LinkPending } from "@/components/pending";

export default function ReviewsPage(props: PageProps<"/reviews">) {
  return (
    <>
      <PageHeader title="Review inbox">
        Check the source evidence, then approve or reject with your signing password.
      </PageHeader>
      <Suspense fallback={<Skeleton lines={3} />}>
        <Inbox searchParams={props.searchParams} />
      </Suspense>
    </>
  );
}

async function Inbox({ searchParams }: { searchParams: PageProps<"/reviews">["searchParams"] }) {
  const persona = await settle(getCurrentPersona());
  if (!persona.data) return <ErrorNote>API unreachable: {persona.error}</ErrorNote>;
  const me = persona.data.current;
  const nameOf = (id: string) => persona.data.all.find((p) => p.id === id)?.name ?? id;
  if (!me.can_sign) {
    return <EmptyState>Only a QP reviewer can review and sign. Switch to Damian Larrington (QP reviewer) to see the inbox.</EmptyState>;
  }
  const params = await searchParams;
  if (typeof params.item === "string" && /^\d+$/.test(params.item)) redirect(`/reviews/${params.item}`);

  const [answers, drafts] = await Promise.all([settle(getReviewCount(me.id)), settle(getDraftCount(me.id))]);
  const showDrafts = params.tab === "drafts";

  return (
    <>
      <nav aria-label="Review queues" className="flex flex-wrap gap-2">
        {[
          { label: "Answers", href: "/reviews", active: !showDrafts, count: answers.data?.waiting },
          { label: "Document drafts", href: "/reviews?tab=drafts", active: showDrafts, count: drafts.data?.waiting },
        ].map(({ label, href, active, count }) => (
          <Link key={href} href={href} aria-current={active ? "page" : undefined}
            className={`relative rounded-lg border px-4 py-2 text-sm font-semibold ${active ? "border-brand bg-brand-soft text-brand-text" : "border-line bg-card text-body"}`}>
            <LinkPending />
            {label}{count != null && <span className="ml-2 text-xs text-muted">({count})</span>}
          </Link>
        ))}
      </nav>
      {showDrafts ? <DraftQueue persona={me.id} /> : <AnswerQueue persona={me.id} nameOf={nameOf} />}
    </>
  );
}

async function DraftQueue({ persona }: { persona: string }) {
  const [queue, titles] = await Promise.all([settle(getDrafts(persona)), draftTitles(persona)]);
  if (!queue.data) return <ErrorNote>Could not load document drafts: {queue.error}</ErrorNote>;
  const waiting = queue.data.filter((draft) => draft.can_review);
  return (
    <section aria-label="Document drafts waiting for your signature" className="flex flex-col gap-3">
      <h2>Document drafts waiting for your signature ({waiting.length})</h2>
      {waiting.length ? <DraftList drafts={waiting} titles={titles} status={false} /> : <EmptyState>No document drafts are waiting for your signature.</EmptyState>}
    </section>
  );
}

async function AnswerQueue({ persona, nameOf }: { persona: string; nameOf: (id: string) => string }) {
  const queue = await settle(getQueue(persona));
  if (!queue.data) return <ErrorNote>API unreachable: {queue.error}</ErrorNote>;
  const items = queue.data;
  if (items.length === 0) {
    return <EmptyState>Nothing waiting. Answers appear here when a question requires QP review.</EmptyState>;
  }
  return (
    <Card title={`Answers waiting for review (${items.length})`}>
      <ul className="divide-y divide-line-soft">
        {items.map((item) => (
          <li key={item.ask_seq}>
            <Link href={`/reviews/${item.ask_seq}`}
              className="relative flex flex-wrap items-center justify-between gap-x-6 gap-y-2 rounded-lg px-2 py-3 hover:bg-page">
              <LinkPending />
              <span>
                <span className="block font-medium text-strong">{item.question}</span>
                <span className="text-xs text-muted">Requested by {nameOf(item.requested_by)} · <Code>#{item.ask_seq}</Code></span>
              </span>
              <span className="shrink-0 text-sm font-semibold text-brand-text">Open review <LinkArrow /></span>
            </Link>
          </li>
        ))}
      </ul>
    </Card>
  );
}
