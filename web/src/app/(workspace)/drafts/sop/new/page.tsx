import Link from "next/link";
import { redirect } from "next/navigation";
import { Suspense } from "react";

import { evaluateSop } from "@/app/sop-actions";
import { LinkArrow } from "@/components/icons";
import { SopEditor } from "@/components/sop-editor";
import { ErrorNote, PageHeader, Skeleton } from "@/components/ui";
import { getDraft, getSopTypes, settle } from "@/lib/api";
import { getCurrentPersona } from "@/lib/persona";
import type { SopAnswers, SopValue } from "@/lib/sop";

export default function NewSopDraftPage(props: PageProps<"/drafts/sop/new">) {
  return (
    <>
      <Link href="/drafts" className="text-sm font-medium text-brand-text hover:underline"><LinkArrow direction="left" /> Drafts</Link>
      <Suspense fallback={<Skeleton lines={8} />}>
        <NewSopDraft searchParams={props.searchParams} />
      </Suspense>
    </>
  );
}

async function NewSopDraft({ searchParams }: { searchParams: PageProps<"/drafts/sop/new">["searchParams"] }) {
  const sp = await searchParams;
  const revisionId = typeof sp.revise === "string" && /^\d+$/.test(sp.revise) ? Number(sp.revise) : null;
  const persona = await settle(getCurrentPersona());
  if (!persona.data) return <ErrorNote>API unreachable: {persona.error}</ErrorNote>;
  const me = persona.data.current;
  const [types, previous] = await Promise.all([
    settle(getSopTypes(me.id)),
    revisionId !== null ? settle(getDraft(me.id, revisionId)) : null,
  ]);
  const original = previous?.data;
  if (sp.revise !== undefined && (!original || original.kind !== "sop")) return <ErrorNote>This SOP draft is unavailable for revision.</ErrorNote>;
  if (original?.revised_by) redirect(`/drafts/${original.revised_by}`);
  if (original && !original.can_revise) return <ErrorNote>Only the author can revise a rejected draft.</ErrorNote>;
  if (!types.data) return <ErrorNote>API unreachable: {types.error}</ErrorNote>;
  const typeId = original?.template.id ?? String(sp.type ?? "");
  const clientId = original?.client ?? String(sp.client ?? "");
  const sopType = types.data.types.find((t) => t.id === typeId);
  const client = types.data.clients.find((c) => c.id === clientId);
  if (!sopType || !client) {
    return <ErrorNote>{me.name} cannot draft this SOP for this client. SOPs are drafted by PQP consultants, for clients in the client library.</ErrorNote>;
  }
  // a revision starts from the answers the rejected version recorded, and who gave them; values that came
  // from the client's profile or the pack are derived again, so they keep their source
  const answers: SopAnswers = {};
  for (const f of original?.fields ?? []) {
    if ((f.source as string) !== "answer") continue;
    answers[f.name] = { value: f.value as SopValue, by: f.by ?? "consultant", note: f.note ?? null };
  }
  const first = await evaluateSop(sopType.id, client.id, answers, original?.seq);
  if (first.error !== undefined) return <ErrorNote>{first.error}</ErrorNote>;

  return (
    <>
      <PageHeader eyebrow={client.name} title={original ? `Revise ${original.number}` : `${sopType.title} SOP`}>
        {original
          ? `Change the answers for version ${original.version + 1}; the reviewer's reason is shown below.`
          : <>Answer with the client&apos;s facts and decisions. The procedure text comes from the approved template; AI writes none of it.{" "}
            <Link href="/how-it-works?tab=sop" className="font-medium text-brand-text underline underline-offset-2">How an SOP is made <LinkArrow /></Link></>}
      </PageHeader>
      {original?.review?.reason && (
        <div className="rounded-xl border border-line bg-card p-4 text-sm text-body">
          <p className="font-semibold text-strong">Reviewer’s reason</p>
          <p>{original.review.reason}</p>
        </div>
      )}
      <SopEditor key={original?.seq ?? `${sopType.id}:${client.id}`} type={sopType.id} client={{ id: client.id, name: client.short_name }}
        initial={first.evaluation} initialLayout={first.layout} initialAnswers={answers} revises={original?.seq} />
    </>
  );
}
