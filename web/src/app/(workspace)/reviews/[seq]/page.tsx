import Link from "next/link";
import { Suspense } from "react";

import { LinkArrow } from "@/components/icons";
import { ReviewBackLink, ReviewWorkspace } from "@/components/review-workspace";
import { SignForm } from "@/components/sign-form";
import { Card, Citations, EmptyState, ErrorNote, Code, PageHeader, Pill, Skeleton } from "@/components/ui";
import { getQueue, settle } from "@/lib/api";
import { getCurrentPersona } from "@/lib/persona";
import { plainReasons } from "@/lib/plain";

export default function AnswerReviewPage({ params }: { params: Promise<{ seq: string }> }) {
  return (
    <>
      <ReviewBackLink href="/reviews" />
      <Suspense fallback={<Skeleton lines={6} />}>
        <AnswerReview params={params} />
      </Suspense>
    </>
  );
}

async function AnswerReview({ params }: { params: Promise<{ seq: string }> }) {
  const [{ seq }, persona] = await Promise.all([params, settle(getCurrentPersona())]);
  if (!persona.data) return <ErrorNote>Could not load the reviewer: {persona.error}</ErrorNote>;
  const { current, all } = persona.data;
  if (!current.can_sign) return <EmptyState>Switch to a QP reviewer to open this review.</EmptyState>;
  if (!/^\d+$/.test(seq)) return <EmptyState>This answer is unavailable for review.</EmptyState>;

  const queue = await settle(getQueue(current.id));
  if (!queue.data) return <ErrorNote>Could not load the review: {queue.error}</ErrorNote>;
  const item = queue.data.find((candidate) => String(candidate.ask_seq) === seq);
  if (!item) {
    return <EmptyState>This answer is unavailable for review. It may have already been decided.</EmptyState>;
  }

  const requester = all.find((p) => p.id === item.requested_by)?.name ?? item.requested_by;
  const reasons = plainReasons(item.reasons);

  return (
    <>
      <PageHeader eyebrow="Answer review" title={item.question}>Requested by {requester}.</PageHeader>
      <Card title="Why it needs review" aside={<Pill tone="wait">Waiting for QP review</Pill>}>
        {item.standalone_question && (
          <p className="mb-3 text-sm text-body">Read as “{item.standalone_question}”.</p>
        )}
        {reasons.length > 0 && (
          <ul className="list-disc space-y-1 pl-5 text-sm text-body">
            {reasons.map((reason) => <li key={reason}>{reason}</li>)}
          </ul>
        )}
        <Link href={`/c/${item.chat_id}#run-${item.ask_seq}`} className="mt-3 inline-block text-sm font-semibold text-brand-text hover:underline">
          Open the conversation <LinkArrow />
        </Link>
      </Card>
      <ReviewWorkspace
        draft={<Card title="Draft answer"><p className="whitespace-pre-line text-base leading-relaxed text-strong">{item.text}</p></Card>}
        evidence={<Card title={`Source passages (${item.citations.length})`}><Citations citations={item.citations} /></Card>}
        audit={
          <>
            <p>Answer audit #{item.ask_seq} · Content hash <Code mono>{item.content_hash.slice(0, 16)}…</Code></p>
            <Link href={`/runs/${item.ask_seq}`} className="font-semibold text-brand-text hover:underline">Open all checks and run history <LinkArrow /></Link>
          </>
        }
        decision={<SignForm askSeq={item.ask_seq} signerName={current.name} />}
      />
    </>
  );
}
