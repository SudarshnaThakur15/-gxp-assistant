import Link from "next/link";
import { redirect } from "next/navigation";
import { Suspense } from "react";

import { LinkArrow } from "@/components/icons";
import { evaluateDraft } from "@/app/actions";
import { DraftEditor } from "@/components/draft-editor";
import { ErrorNote, PageHeader, Skeleton } from "@/components/ui";
import { getDraft, getDraftTemplates, settle, type DraftInputs } from "@/lib/api";
import { getCurrentPersona } from "@/lib/persona";

export default function NewDraftPage(props: PageProps<"/drafts/new">) {
  return (
    <>
      <Link href="/drafts" className="text-sm font-medium text-brand-text hover:underline"><LinkArrow direction="left" /> Drafts</Link>
      <Suspense fallback={<Skeleton lines={6} />}>
        <NewDraft searchParams={props.searchParams} />
      </Suspense>
    </>
  );
}

async function NewDraft({ searchParams }: { searchParams: PageProps<"/drafts/new">["searchParams"] }) {
  const sp = await searchParams;
  const revisionId = typeof sp.revise === "string" && /^\d+$/.test(sp.revise) ? Number(sp.revise) : null;
  const persona = await settle(getCurrentPersona());
  if (!persona.data) return <ErrorNote>API unreachable: {persona.error}</ErrorNote>;
  const me = persona.data.current;
  const [list, previous] = await Promise.all([
    settle(getDraftTemplates(me.id)),
    revisionId !== null ? settle(getDraft(me.id, revisionId)) : null,
  ]);
  const original = previous?.data;
  if (sp.revise !== undefined && !original) return <ErrorNote>This draft is unavailable for revision.</ErrorNote>;
  if (original?.revised_by) redirect(`/drafts/${original.revised_by}`);
  if (original && !original.can_revise) return <ErrorNote>Only the author can revise a rejected draft.</ErrorNote>;
  const templateId = original?.template.id ?? String(sp.template ?? "");
  const clientId = original?.client ?? String(sp.client ?? "");
  if (!list.data) return <ErrorNote>API unreachable: {list.error}</ErrorNote>;
  const template = list.data.templates.find((t) => t.id === templateId);
  const client = list.data.clients.find((c) => c.id === clientId);
  if (!template || !client) {
    return <ErrorNote>{me.name} cannot draft this document for this client. Drafting is open to the people on the client&apos;s engagement.</ErrorNote>;
  }
  const inputs: DraftInputs = {};
  for (const field of original?.fields ?? []) {
    if (field.dismissed) inputs[field.name] = { dismissed: true };
    else if (field.value !== null && ["entered", "brief", "override"].includes(field.source)) {
      inputs[field.name] = field.source === "brief"
        ? { value: field.value, source: "brief" }
        : { value: field.value };
    }
  }
  const first = await evaluateDraft(template.id, client.id, inputs, original?.seq, original?.estimate?.input ?? null);
  if (first.error !== undefined) return <ErrorNote>{first.error}</ErrorNote>;

  return (
    <>
      <PageHeader eyebrow={client.name} title={original ? `Revise ${original.number}` : template.title}>
        {original
          ? `Review and edit the fields for version ${original.version + 1}.`
          : "Complete the fields and the work breakdown, and check the Word preview before sending the draft for review."}
      </PageHeader>
      {original && (
        <div className="rounded-xl border border-line bg-card p-4 text-sm text-body">
          <p className="font-semibold text-strong">Reviewer’s reason</p>
          <p>{original.review?.reason}</p>
          <Link href={`/drafts/${original.seq}`} className="mt-2 inline-block font-semibold text-brand-text hover:underline">Open rejected version</Link>
        </div>
      )}
      <DraftEditor key={original?.seq ?? `${template.id}:${client.id}`} template={{ id: template.id, title: template.title }}
        client={{ id: client.id, name: client.name }} initial={first.evaluation} initialInputs={inputs}
        initialEstimate={original?.estimate?.input ?? null} revises={original?.seq} />
    </>
  );
}
