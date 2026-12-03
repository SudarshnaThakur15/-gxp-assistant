import type { Metadata } from "next";
import { Suspense } from "react";

import { InvitationForm } from "@/components/invitation-form";
import { getInvitation } from "@/lib/api";

// The page a client opens from PQP's invitation link. Outside PQP's workspace: no navigation, no
// other client, no draft; only the questions PQP sent for this one SOP, for 24 hours.

export const metadata: Metadata = { title: "Questions from PQP", robots: { index: false, follow: false } };

export default function RespondPage(props: PageProps<"/respond/[token]">) {
  return (
    <div className="min-h-screen bg-canvas">
      <header className="border-b border-line bg-card">
        <div className="mx-auto flex max-w-3xl items-center gap-3 px-4 py-4 sm:px-6">
          <span className="rounded-md bg-ink px-2 py-1 text-sm font-semibold text-white">PQP</span>
          <span className="text-sm text-muted">Standard operating procedure questions</span>
        </div>
      </header>
      <main className="mx-auto flex max-w-3xl flex-col gap-5 px-4 py-6 sm:px-6 sm:py-8">
        <Suspense fallback={<p className="text-sm text-muted">Opening your questions…</p>}>
          <Respond params={props.params} />
        </Suspense>
      </main>
    </div>
  );
}

async function Respond({ params }: { params: PageProps<"/respond/[token]">["params"] }) {
  const { token } = await params;
  const view = await getInvitation(token);
  if (!view) {
    return <Note title="This link is not valid">Check that you opened the full link from PQP&apos;s email, or ask your PQP consultant for a new one.</Note>;
  }
  if (view.status === "closed") {
    return <Note title="PQP has prepared this SOP">The draft was made from the answers PQP already had, so this link is closed. Your PQP consultant will share the SOP with you.</Note>;
  }
  if (view.status === "expired") {
    return <Note title="This link has expired">Links from PQP work for 24 hours. Ask your PQP consultant for a new one; answers you saved are kept.</Note>;
  }
  if (view.status === "submitted") {
    return <Note title="Thank you">Your SOP is being prepared. PQP will present the final SOP.</Note>;
  }
  return <InvitationForm token={token} initial={view} />;
}

function Note({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="rounded-card border border-line bg-card p-6 shadow-card">
      <h1 className="text-strong">{title}</h1>
      <p className="mt-2 text-body">{children}</p>
    </section>
  );
}
