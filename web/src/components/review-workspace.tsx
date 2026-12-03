import Link from "next/link";
import type { ReactNode } from "react";

import { DisclosureSummary, LinkArrow } from "@/components/icons";
import { LinkPending } from "@/components/pending";
import { ReviewDecision } from "@/components/review-decision";

export function ReviewBackLink({ href }: { href: string }) {
  return (
    <Link href={href} className="relative w-fit text-sm font-semibold text-brand-text hover:underline">
      <LinkPending />
      <LinkArrow direction="left" /> Review inbox
    </Link>
  );
}

export function ReviewWorkspace({ draft, evidence, audit, decision }: {
  draft: ReactNode;
  evidence: ReactNode;
  audit: ReactNode;
  decision: ReactNode;
}) {
  return (
    <div className="flex flex-col gap-5">
      <div className="grid items-start gap-5 lg:grid-cols-[minmax(0,1.1fr)_minmax(0,1fr)]">
        <div className="min-w-0">{draft}</div>
        <div className="flex min-w-0 flex-col gap-4">{evidence}</div>
      </div>
      <ReviewAuditDetails>{audit}</ReviewAuditDetails>
      <ReviewDecision>{decision}</ReviewDecision>
    </div>
  );
}

export function ReviewAuditDetails({ children }: { children: ReactNode }) {
  return (
    <details className="rounded-card border border-line bg-card p-4 text-sm">
      <DisclosureSummary className="font-semibold text-strong">Audit details</DisclosureSummary>
      <div className="mt-3 space-y-2 text-body">{children}</div>
    </details>
  );
}
