import Link from "next/link";
import { Suspense } from "react";

import { viewSopSession } from "@/app/sop-actions";
import { LinkArrow } from "@/components/icons";
import { SopChat } from "@/components/sop-chat";
import { ErrorNote, PageHeader, Skeleton } from "@/components/ui";

// An SOP in progress for one client: its questions, the draft, the client's invitation.
export default function SopSessionPage(props: PageProps<"/drafts/sop/s/[id]">) {
  return (
    <>
      <Link href="/drafts" className="text-sm font-medium text-brand-text hover:underline"><LinkArrow direction="left" /> Drafts</Link>
      <Suspense fallback={<Skeleton lines={8} />}>
        <Session params={props.params} />
      </Suspense>
    </>
  );
}

async function Session({ params }: { params: PageProps<"/drafts/sop/s/[id]">["params"] }) {
  const { id } = await params;
  const opened = await viewSopSession(id);
  if (opened.error !== undefined) return <ErrorNote>{opened.error}</ErrorNote>;
  const { view, layout } = opened;
  return (
    <>
      <PageHeader title={`${view.pack.title} SOP`}>
        From knowledge pack {view.pack.id} · started by {view.session.created_by_name}. The procedure text comes from the
        approved template; AI writes none of it.
      </PageHeader>
      <SopChat key={view.session.id} initial={view} initialLayout={layout} />
    </>
  );
}
