import Link from "next/link";

import { LinkPending } from "@/components/pending";
import { formatTime, Code, Pill } from "@/components/ui";
import { getDraftTemplates, getSopTypes, settle, type DraftSummary } from "@/lib/api";
import { DRAFT_STATUS } from "@/lib/drafts";

// The title of each template and SOP type, by id, for naming drafts in a list.
export async function draftTitles(persona: string): Promise<Record<string, string>> {
  const [templates, sop] = await Promise.all([settle(getDraftTemplates(persona)), settle(getSopTypes(persona))]);
  return Object.fromEntries([
    ...(templates.data?.templates ?? []).map((t) => [t.id, t.title]),
    ...(sop.data?.types ?? []).map((t) => [t.id, `${t.title} SOP`]),
  ]);
}

// Drafts as a table: what the document is first (its title, then its number), then the client, version
// and who prepared it. `titles` maps a template or SOP type id to its title. When the list sits under a
// heading that already names the status, `status` is false and the column is left out.
export function DraftList({ drafts, titles = {}, status = true }: {
  drafts: DraftSummary[]; titles?: Record<string, string>; status?: boolean;
}) {
  const cell = "px-4 py-3.5 align-top first:pl-5 last:pr-5";
  return (
    <div className="overflow-x-auto rounded-card border border-line bg-card">
      <table className="w-full min-w-[40rem] border-collapse text-sm">
        <thead>
          <tr className="whitespace-nowrap border-b border-line bg-page text-left text-xs font-semibold text-ink-2">
            <th scope="col" className={`${cell} py-3`}>Document</th>
            <th scope="col" className={`${cell} py-3`}>Client</th>
            <th scope="col" className={`${cell} py-3`}>Version</th>
            <th scope="col" className={`${cell} py-3`}>Prepared</th>
            {status && <th scope="col" className={`${cell} py-3`}>Status</th>}
            <th scope="col" className={`${cell} py-3`}><span className="sr-only">Action</span></th>
          </tr>
        </thead>
        <tbody className="divide-y divide-line-soft">
          {drafts.map((d) => (
            <tr key={d.seq} className="hover:bg-page">
              <td className={cell}>
                <Link href={`/drafts/${d.seq}`} className="relative font-semibold text-strong hover:text-brand-text hover:underline">
                  <LinkPending />
                  {titles[d.template] ?? d.template}
                </Link>
                <span className="block text-faint"><Code className="text-xs">{d.number}</Code></span>
              </td>
              <td className={`${cell} text-body`}>{d.client_name}</td>
              <td className={`${cell} text-body`}>{d.version}</td>
              <td className={`${cell} text-muted`}>{d.author_name}<span className="block text-xs">{formatTime(d.recorded_at)}</span></td>
              {status && <td className={cell}><Pill tone={DRAFT_STATUS[d.status].tone}>{DRAFT_STATUS[d.status].label}</Pill></td>}
              <td className={`${cell} text-right`}>
                <span className="inline-flex flex-wrap items-center justify-end gap-2">
                  {d.update && <Pill tone="wait">Pack version {d.update.to_version} approved: update needed</Pill>}
                  {d.can_review && (
                    <Link href={`/drafts/${d.seq}`} className="inline-flex h-9 items-center rounded-full action-primary px-3 text-sm font-semibold">
                      Review
                    </Link>
                  )}
                </span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
