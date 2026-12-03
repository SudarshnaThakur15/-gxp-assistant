"use client";

import { ChevronDown, MessageSquare, Search, SlidersHorizontal } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { btn, when } from "@/components/library-ui";
import { REGION_NAME, STATE_TEXT, typeLabel, type LibraryEntry, type RegionState } from "@/lib/library";

// The library: search by words in a pack's title, summary and content (LIB-03), and filter by document
// type, area, approval status, region and date of last review, combined (LIB-04). Search and type are
// always in view; the other filters open from the Filters button, which counts the ones in use.

const select = "h-10 w-full appearance-none rounded-lg border border-line-strong bg-card pl-3 pr-9 text-sm text-strong focus:border-brand";

function Select({ label, value, onChange, children }: { label: string; value: string; onChange: (v: string) => void; children: React.ReactNode }) {
  return (
    <label className="flex min-w-[12rem] flex-1 flex-col gap-1.5 text-xs font-semibold text-muted">
      {label}
      <span className="relative">
        <select value={value} onChange={(e) => onChange(e.target.value)} className={select}>{children}</select>
        <ChevronDown aria-hidden="true" className="pointer-events-none absolute right-3 top-1/2 size-4 -translate-y-1/2 text-muted" />
      </span>
    </label>
  );
}

const DOT: Record<RegionState, string> = { in_review: "bg-wait", approved: "bg-ok", changes_requested: "bg-fail" };
const TEXT: Record<RegionState, string> = { in_review: "text-wait-text", approved: "text-ok-text", changes_requested: "text-fail-text" };

// Each status once, with the regions in it: "In SME review · EU, GB, US".
export function RegionStatus({ entry }: { entry: Pick<LibraryEntry, "regions" | "status"> }) {
  const states = [...new Set(entry.regions.map((r) => entry.status[r]))];
  return (
    <ul className="flex flex-col gap-1">
      {states.map((s) => {
        const regions = entry.regions.filter((r) => entry.status[r] === s);
        return (
          <li key={s} className="flex items-center gap-2 text-sm">
            <span aria-hidden="true" className={`size-2 shrink-0 rounded-full ${DOT[s]}`} />
            <span><strong className={`font-semibold ${TEXT[s]}`}>{STATE_TEXT[s]}</strong>
              <span className="text-muted"> · {regions.includes("ALL") ? "one sign-off for all regions" : regions.join(", ")}</span></span>
          </li>
        );
      })}
    </ul>
  );
}

export function LibraryList({ entries }: { entries: LibraryEntry[] }) {
  const [text, setText] = useState("");
  const [type, setType] = useState("");
  const [area, setArea] = useState("");
  const [state, setState] = useState<RegionState | "">("");
  const [region, setRegion] = useState("");
  const [reviewed, setReviewed] = useState("");   // "never" | "30" | "365"
  const [cutoff, setCutoff] = useState(0);         // set when the filter is chosen, not while rendering
  const [open, setOpen] = useState(false);
  const types = [...new Set(entries.map((e) => e.doc_type))];
  const areas = [...new Set(entries.map((e) => e.area))];
  const regions = [...new Set(entries.flatMap((e) => e.regions))];
  const words = text.toLowerCase().split(/\s+/).filter(Boolean);
  const inUse = [area, state, region, reviewed].filter(Boolean).length;
  const filtered = !!(text || inUse);
  const shown = entries.filter((e) => {
    const haystack = `${e.title} ${e.summary} ${e.code} ${e.search}`.toLowerCase();
    if (words.some((w) => !haystack.includes(w))) return false;
    if (type && e.doc_type !== type) return false;
    if (area && e.area !== area) return false;
    if (region && !e.regions.includes(region)) return false;
    if (state && !Object.entries(e.status).some(([r, s]) => s === state && (!region || r === region))) return false;
    if (reviewed === "never" && e.last_decision) return false;
    if (reviewed && reviewed !== "never" && (!e.last_decision || new Date(e.last_decision).getTime() < cutoff)) return false;
    return true;
  });
  const clear = () => { setText(""); setArea(""); setState(""); setRegion(""); setReviewed(""); };
  const tabs = [["", "All"] as const, ...types.map((t) => [t, typeLabel(t, true)] as const)];
  const cell = "px-4 py-4 align-top first:pl-5 last:pr-5";

  return (
    <section aria-labelledby="packs-title" className="flex flex-col gap-4">
      <h2 id="packs-title" className="sr-only">Packs</h2>
      <div className="flex flex-wrap items-center gap-3">
        <label className="relative min-w-[16rem] flex-1">
          <span className="sr-only">Search the knowledge packs</span>
          <Search aria-hidden="true" className="pointer-events-none absolute left-3.5 top-1/2 size-[18px] -translate-y-1/2 text-muted" strokeWidth={1.75} />
          <input type="search" value={text} onChange={(e) => setText(e.target.value)} placeholder="Search titles, wording, questions and requirements"
            className="h-11 w-full rounded-lg border border-line-strong bg-card pl-11 pr-3 text-base text-strong placeholder:text-faint focus:border-brand" />
        </label>
        {types.length > 1 && (
          <div role="group" aria-label="Document type" className="inline-flex gap-1 rounded-lg border border-line bg-card p-1">
            {tabs.map(([id, label]) => (
              <button key={id || "all"} type="button" aria-pressed={type === id} onClick={() => setType(id)}
                className={`inline-flex h-9 items-center rounded-md px-3 text-sm ${type === id ? "bg-nav font-semibold text-nav-text" : "font-medium text-muted hover:text-strong"}`}>
                {label}
              </button>
            ))}
          </div>
        )}
        <button type="button" aria-expanded={open} aria-controls="pack-filters" onClick={() => setOpen(!open)} className={btn.secondary}>
          <SlidersHorizontal aria-hidden="true" className="size-[18px]" strokeWidth={1.75} />
          Filters
          {inUse > 0 && <span className="inline-flex h-5 items-center rounded-full bg-brand px-2 text-xs text-white">{inUse}</span>}
        </button>
      </div>

      {open && (
        <div id="pack-filters" className="flex flex-wrap gap-4 rounded-card border border-line bg-card p-4">
          <Select label="Approval status" value={state} onChange={(v) => setState(v as RegionState | "")}>
            <option value="">Any status</option>
            {(Object.keys(STATE_TEXT) as RegionState[]).map((s) => <option key={s} value={s}>{STATE_TEXT[s]}</option>)}
          </Select>
          <Select label="Region" value={region} onChange={setRegion}>
            <option value="">All regions</option>
            {regions.map((r) => <option key={r} value={r}>{r === "ALL" ? "One sign-off for all regions" : REGION_NAME[r] ?? r}</option>)}
          </Select>
          <Select label="Last review" value={reviewed} onChange={(v) => { setReviewed(v); setCutoff(Date.now() - Number(v || 0) * 86400000); }}>
            <option value="">Any date</option>
            <option value="30">Last 30 days</option>
            <option value="365">Last year</option>
            <option value="never">Never reviewed</option>
          </Select>
          <Select label="Area" value={area} onChange={setArea}>
            <option value="">All areas</option>
            {areas.map((a) => <option key={a}>{a}</option>)}
          </Select>
        </div>
      )}

      {filtered && (
        <p className="flex items-center gap-3 text-sm text-muted" aria-live="polite">
          {shown.length} of {entries.length} packs
          <button type="button" onClick={clear} className="font-semibold text-brand-text hover:underline">Clear filters</button>
        </p>
      )}

      {!shown.length ? (
        <div className="flex flex-col items-center gap-2 rounded-card border border-dashed border-line bg-card px-6 py-10 text-center">
          <p className="text-sm text-muted">No pack matches. Clear a filter or search for other words.</p>
          <button type="button" onClick={() => { clear(); setType(""); }} className="text-sm font-semibold text-brand-text hover:underline">Show every pack</button>
        </div>
      ) : (
        <div className="overflow-x-auto rounded-card border border-line bg-card">
          <table className="w-full min-w-[48rem] border-collapse text-sm">
            <thead>
              <tr className="whitespace-nowrap border-b border-line bg-page text-left text-xs font-semibold text-ink-2">
                <th scope="col" className={`${cell} py-3`}>Pack</th>
                <th scope="col" className={`${cell} py-3`}>Type</th>
                <th scope="col" className={`${cell} py-3`}>Sign-off by region</th>
                <th scope="col" className={`${cell} py-3`}>Last review</th>
                <th scope="col" className={`${cell} py-3`}><span className="sr-only">Action</span></th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line-soft">
              {shown.map((e) => (
                <tr key={e.id} className="hover:bg-page">
                  <td className={`${cell} max-w-md`}>
                    <Link href={`/library/${e.id}`} className="font-semibold text-strong hover:text-brand-text hover:underline">{e.title}</Link>
                    <p className="mt-1 line-clamp-2 text-sm leading-5 text-muted">{e.summary}</p>
                    <p className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-faint">
                      <span className="tabular-nums">{e.kind === "sop" || e.kind === "trn" ? `${e.code} · ` : ""}version {e.version}</span>
                      {e.open_feedback > 0 && (
                        <span className="inline-flex items-center gap-1 font-semibold text-wait-text">
                          <MessageSquare aria-hidden="true" className="size-3.5" />{e.open_feedback} open comment{e.open_feedback === 1 ? "" : "s"}
                        </span>
                      )}
                    </p>
                  </td>
                  <td className={`${cell} text-body`}>{typeLabel(e.doc_type)}<span className="block text-xs text-muted">{e.area}</span></td>
                  <td className={cell}><RegionStatus entry={e} /></td>
                  <td className={`${cell} text-muted`}>{e.last_decision ? when(e.last_decision) : "Never"}</td>
                  <td className={`${cell} text-right`}>
                    <Link href={`/library/${e.id}`} className={btn.small}>Review</Link>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
