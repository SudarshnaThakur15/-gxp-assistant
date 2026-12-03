import { ChevronRight, MapPin, Minus, Pencil, Plus } from "lucide-react";

import { REGION_SHORT, type DiffRun, type PackChange } from "@/lib/library";

// The changes between two knowledge pack versions (wording, questions, rules, procedure,
// requirements), each with the regions it applies to and its differences word by word: inline, or
// the two versions side by side.

const CHANGE = {
  added: { text: "Added", icon: Plus, cls: "bg-ok-bg text-ok-text" },
  removed: { text: "Removed", icon: Minus, cls: "bg-fail-bg text-fail-text" },
  changed: { text: "Changed", icon: Pencil, cls: "bg-brand-soft text-brand-text" },
} as const;

const DEL = "rounded-sm bg-fail-bg px-0.5 text-fail-text";
const INS = "rounded-sm bg-ok-bg px-0.5 text-ok-text no-underline";

function Runs({ runs, show }: { runs: DiffRun[]; show: "both" | "before" | "after" }) {
  return (
    <span>
      {runs.map((r, i) => {
        if (r.op === "same") return <span key={i}>{r.text} </span>;
        if (r.op === "added") return show === "before" ? null : <ins key={i} className={INS}>{r.text} </ins>;
        return show === "after" ? null : <del key={i} className={DEL}>{r.text} </del>;
      })}
    </span>
  );
}

function Side({ before, after, from, to }: { before: React.ReactNode; after: React.ReactNode; from: string; to: string }) {
  return (
    <div className="grid gap-px overflow-hidden rounded-lg border border-line-soft bg-line-soft sm:grid-cols-2">
      <div className="bg-card">
        <p className="flex items-center gap-2 bg-fail-bg/60 px-4 py-2 text-xs font-semibold text-fail-text"><Minus aria-hidden="true" className="size-3.5" />{from}</p>
        <p className="px-4 py-3 text-sm leading-6 text-body">{before ?? <span className="text-faint">Not in this version</span>}</p>
      </div>
      <div className="bg-card">
        <p className="flex items-center gap-2 bg-ok-bg/60 px-4 py-2 text-xs font-semibold text-ok-text"><Plus aria-hidden="true" className="size-3.5" />{to}</p>
        <p className="px-4 py-3 text-sm leading-6 text-body">{after ?? <span className="text-faint">Not in this version</span>}</p>
      </div>
    </div>
  );
}

export function PackChanges({ changes, layout = "inline", from, to }: {
  changes: PackChange[]; layout?: "inline" | "side"; from?: number; to?: number;
}) {
  if (!changes.length) return <p className="rounded-lg bg-page p-4 text-sm text-muted">No differences.</p>;
  const fromLabel = from ? `Version ${from}` : "Before";
  const toLabel = to ? `Version ${to}` : "After";
  return (
    <ul className="flex flex-col gap-6">
      {changes.map((c) => {
        const kind = CHANGE[c.change];
        const named = c.fields.length > 1 || c.fields.some((f) => f.field !== "text");
        return (
          <li key={`${c.kind}:${c.id}`} className="flex flex-col gap-3">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-xs font-semibold text-faint">{c.group}</span>
              <ChevronRight aria-hidden="true" className="size-3.5 text-line-strong" />
              <h3 className="text-strong">{c.label}</h3>
              <span className={`inline-flex h-6 items-center gap-1 rounded-full px-2 text-xs font-semibold ${kind.cls}`}>
                <kind.icon aria-hidden="true" className="size-3.5" />{kind.text}
              </span>
              <span className="ml-auto inline-flex h-6 items-center gap-1 rounded-full bg-sunken px-2 text-xs font-semibold text-strong">
                <MapPin aria-hidden="true" className="size-3" />
                {c.regions ? `${c.regions.map((r) => REGION_SHORT[r] ?? r).join(", ")} only` : "All regions"}
              </span>
            </div>
            {c.text && (layout === "side"
              ? <Side from={fromLabel} to={toLabel}
                  before={c.change === "removed" ? <del className={DEL}>{c.text}</del> : null}
                  after={c.change === "added" ? <ins className={INS}>{c.text}</ins> : null} />
              : <p className={`rounded-lg border border-line-soft px-4 py-3 text-sm leading-6 ${c.change === "removed" ? "text-fail-text line-through" : "text-body"}`}>{c.text}</p>)}
            {c.fields.map((f) => (
              <div key={f.field} className="flex flex-col gap-1.5">
                {named && <p className="font-mono text-xs text-faint">{f.field}</p>}
                {layout === "side" ? (
                  <Side from={fromLabel} to={toLabel}
                    before={f.diff.length ? <Runs runs={f.diff} show="before" /> : f.before}
                    after={f.diff.length ? <Runs runs={f.diff} show="after" /> : f.after} />
                ) : (
                  <p className="rounded-lg border border-line-soft px-4 py-3 text-sm leading-6 text-body">
                    {f.diff.length ? <Runs runs={f.diff} show="both" /> : `${f.before ?? "none"} → ${f.after ?? "none"}`}
                  </p>
                )}
              </div>
            ))}
          </li>
        );
      })}
    </ul>
  );
}
