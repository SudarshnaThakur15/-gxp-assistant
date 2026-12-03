"use client";

import { ArrowRight, GitCompare } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";

import { panel } from "@/components/library-ui";
import { PackChanges } from "@/components/pack-changes";
import type { PackComparison } from "@/lib/library";

// The two versions being compared; changing either reloads the page with the new pair.
export function VersionPicker({ id, versions, from, to }: { id: string; versions: number[]; from: number; to: number }) {
  const router = useRouter();
  const [pending, start] = useTransition();
  const go = (a: number, b: number) => start(() => router.push(`/library/${id}/history?from=${a}&to=${b}`));
  const latest = versions.at(-1);
  const select = "h-8 rounded-md bg-sunken px-2 text-sm font-semibold text-strong";
  return (
    <div role="group" aria-label="Versions to compare" aria-busy={pending}
      className={`inline-flex items-center gap-1 rounded-[10px] border border-line-strong bg-card p-1 shadow-card ${pending ? "opacity-70" : ""}`}>
      <GitCompare aria-hidden="true" className="mx-2 size-[18px] text-muted" strokeWidth={1.75} />
      <label className="sr-only" htmlFor="compare-from">From version</label>
      <select id="compare-from" value={from} onChange={(e) => go(Number(e.target.value), to)} className={select}>
        {versions.map((n) => <option key={n} value={n}>Version {n}</option>)}
      </select>
      <ArrowRight aria-hidden="true" className="size-4 text-faint" />
      <label className="sr-only" htmlFor="compare-to">To version</label>
      <select id="compare-to" value={to} onChange={(e) => go(from, Number(e.target.value))} className={select}>
        {versions.map((n) => <option key={n} value={n}>Version {n}{n === latest ? " (current)" : ""}</option>)}
      </select>
    </div>
  );
}

// The changes, filtered by group, inline or side by side.
export function ComparisonView({ comparison }: { comparison: PackComparison }) {
  const [group, setGroup] = useState("");
  const [layout, setLayout] = useState<"side" | "inline">("side");
  const groups = [...new Set(comparison.changes.map((c) => c.group))];
  const shown = comparison.changes.filter((c) => !group || c.group === group);
  const chip = (on: boolean) => `inline-flex h-8 items-center gap-1.5 rounded-full border px-3 text-sm ${on
    ? "border-nav bg-nav font-semibold text-nav-text" : "border-line bg-card font-medium text-strong hover:bg-page"}`;
  return (
    <section aria-labelledby="changes-title" className={`overflow-hidden ${panel}`}>
      <div className="flex flex-wrap items-center justify-between gap-4 border-b border-line px-6 py-5">
        <div className="flex items-center gap-3">
          <h2 id="changes-title">Changes</h2>
          <span className="inline-flex h-6 items-center rounded-full bg-sunken px-2 text-xs font-semibold text-strong">{comparison.changes.length}</span>
        </div>
        {comparison.changes.length > 0 && (
          <div className="flex flex-wrap items-center gap-3">
            {groups.length > 1 && (
              <div role="group" aria-label="Show" className="flex flex-wrap gap-2">
                <button type="button" aria-pressed={!group} onClick={() => setGroup("")} className={chip(!group)}>All {comparison.changes.length}</button>
                {groups.map((g) => (
                  <button key={g} type="button" aria-pressed={group === g} onClick={() => setGroup(g)} className={chip(group === g)}>
                    {g} {comparison.changes.filter((c) => c.group === g).length}
                  </button>
                ))}
              </div>
            )}
            <div role="group" aria-label="Layout" className="inline-flex gap-0.5 rounded-lg bg-sunken p-0.5">
              {([["side", "Side by side"], ["inline", "Inline"]] as const).map(([id, label]) => (
                <button key={id} type="button" aria-pressed={layout === id} onClick={() => setLayout(id)}
                  className={`h-7 rounded-md px-2.5 text-xs ${layout === id ? "bg-nav font-semibold text-nav-text" : "font-medium text-muted hover:text-strong"}`}>{label}</button>
              ))}
            </div>
          </div>
        )}
      </div>
      <div className="p-6">
        <PackChanges changes={shown} layout={layout} from={comparison.from} to={comparison.to} />
      </div>
    </section>
  );
}
