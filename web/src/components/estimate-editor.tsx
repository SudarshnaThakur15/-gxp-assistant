"use client";

import { CircleAlert, CircleCheck, Download, Link2Off, Plus, Sparkles, Table2, Trash2, Upload } from "lucide-react";
import { useRef, useState } from "react";

import type { DraftInputs, Estimate, EstimateInput, EstimateLine, EstimateLineInput } from "@/lib/api";

// The work breakdown behind a statement of work: buckets of work, line items, who does each part, where,
// for how many hours, and what that costs and earns. The server recomputes every number from the rate
// card; this component only edits the input. Cost and margin are internal: they never reach the
// client's document, only this panel and PQP's workbook.

const cell = "h-8 w-full min-w-0 rounded-md border border-line-control bg-card px-2 text-sm text-strong placeholder:text-faint focus:border-brand disabled:bg-sunken disabled:text-muted";
const num = `${cell} text-right tabular-nums`;
const btn = "inline-flex h-9 items-center justify-center gap-1.5 rounded-lg px-3 text-sm font-semibold disabled:cursor-not-allowed disabled:opacity-50";
const secondary = `${btn} border border-line-control bg-card text-strong hover:bg-page`;

const money = (n: number, cur: string) => `${cur === "USD" ? "$" : `${cur} `}${Math.round(n).toLocaleString("en-US")}`;
const pct = (n: number) => `${(n * 100).toFixed(1)}%`;
const fmt = (n: number) => n.toLocaleString("en-US", { maximumFractionDigits: 2 });
const newId = (p: string) => `${p}${Date.now().toString(36)}${Math.random().toString(36).slice(2, 6)}`;
const toNum = (v: string) => (v.trim() === "" ? 0 : Number(v.replace(",", ".")) || 0);

function confirmAll(input: EstimateInput): EstimateInput {
  return { ...input, buckets: input.buckets.map((b) => ({ ...b, lines: b.lines.map((l) => ({ ...l, suggested: false })) })) };
}

function blankLine(): EstimateLineInput {
  return { id: newId("l"), name: "", deliverable: "", dependency: "", where: "remote", qty: 1, unit: "", optional: false,
    effort: {}, fixed_price: 0, fixed_cost: 0, comment: "" };
}

export function EstimatePanel({ estimate, onChange, download, busy = false, onImported }: {
  estimate: Estimate;
  onChange: (next: EstimateInput) => void;
  download: { template: string; client: string; inputs: DraftInputs; revises?: number };
  busy?: boolean;
  onImported?: (changes: string[]) => void;   // told what an Excel import changed (the chat says it)
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [draft, setDraft] = useState<EstimateInput | null>(null);   // only while the editor is open
  const [extraRoles, setExtraRoles] = useState<string[]>([]);
  const [downloading, setDownloading] = useState(false);
  const [importing, setImporting] = useState(false);
  const [imported, setImported] = useState<string[] | null>(null);
  const upload = useRef<HTMLInputElement>(null);

  // the workbook edited in Excel comes back: hours, quantities, lines and wording; the app prices it again
  async function importWorkbook(file: File | undefined) {
    if (!file) return;
    setImporting(true);
    setError(null);
    try {
      const form = new FormData();
      form.append("file", file);
      form.append("state", JSON.stringify({ ...download, estimate: estimate.input }));
      const res = await fetch("/drafts/workbook/import", { method: "POST", body: form });
      const data = await res.json();
      if (!res.ok) { setError(data.error ?? "The workbook could not be read."); return; }
      onChange(data.estimate as EstimateInput);
      if (onImported) onImported(data.changes); else setImported(data.changes);
    } catch {
      setError("The workbook could not be read. Try again.");
    } finally {
      setImporting(false);
      if (upload.current) upload.current.value = "";
    }
  }
  const [error, setError] = useState<string | null>(null);
  const t = estimate.totals;
  const cur = estimate.currency;

  function open() {
    setDraft(structuredClone(estimate.input));
    dialog.current?.showModal();
  }
  function change(next: EstimateInput) {
    setDraft(next);
    onChange(next);
  }

  async function downloadWorkbook() {
    setDownloading(true);
    setError(null);
    try {
      const res = await fetch("/drafts/workbook", {
        method: "POST", headers: { "content-type": "application/json" },
        body: JSON.stringify({ ...download, estimate: draft ?? estimate.input }),
      });
      if (!res.ok) throw new Error(String(res.status));
      const name = /filename="([^"]+)"/.exec(res.headers.get("content-disposition") ?? "")?.[1] ?? "estimate.xlsx";
      const url = URL.createObjectURL(await res.blob());
      const a = Object.assign(document.createElement("a"), { href: url, download: name });
      a.click();
      URL.revokeObjectURL(url);
    } catch {
      setError("The workbook could not be built. Try again.");
    } finally {
      setDownloading(false);
    }
  }

  return (
    <div className="flex flex-col gap-3">
      <Summary estimate={estimate} />
      {estimate.to_confirm.length > 0 && (
        <div className="flex flex-wrap items-center gap-3 rounded-lg bg-accent-soft px-3 py-2 text-sm">
          <Sparkles aria-hidden="true" className="size-4 text-accent" />
          <span className="flex-1 text-strong">
            {estimate.to_confirm.length} line{estimate.to_confirm.length === 1 ? " has" : "s have"} hours the assistant suggested.
            Check them in the breakdown, then confirm.
          </span>
          <button type="button" className={secondary} disabled={busy} onClick={() => onChange(confirmAll(draft ?? estimate.input))}>
            Confirm all hours
          </button>
        </div>
      )}
      {estimate.issues.filter((i) => !i.issue.includes("suggested hours")).length > 0 && (
        <ul className="space-y-1 rounded-lg bg-fail-bg px-3 py-2 text-sm text-fail-text">
          {estimate.issues.filter((i) => !i.issue.includes("suggested hours")).map((i, n) => <li key={n}>{i.issue}</li>)}
        </ul>
      )}
      <div className="flex flex-wrap items-center gap-2">
        <button type="button" className={secondary} onClick={open}>
          <Table2 aria-hidden="true" className="size-4" /> Edit the work breakdown
        </button>
        <button type="button" className={secondary} disabled={downloading || busy} onClick={downloadWorkbook}>
          <Download aria-hidden="true" className="size-4" /> {downloading ? "Building…" : "Open in Excel"}
        </button>
        <input ref={upload} type="file" accept=".xlsx" className="sr-only" id="estimate-import" onChange={(e) => importWorkbook(e.target.files?.[0])} />
        <label htmlFor="estimate-import" className={`${secondary} cursor-pointer ${importing || busy ? "pointer-events-none opacity-50" : ""}`}>
          <Upload aria-hidden="true" className="size-4" /> {importing ? "Reading…" : "Import from Excel"}
        </label>
      </div>
      {imported && (
        <div role="status" className="rounded-lg bg-ok-bg px-3 py-2 text-sm text-ok-text">
          <p className="font-semibold">From your workbook:</p>
          <ul className="list-disc pl-5">{imported.map((c) => <li key={c}>{c}</li>)}</ul>
        </div>
      )}
      {error && <p role="alert" className="text-sm text-fail-text">{error}</p>}
      <p className="text-xs text-muted">
        Edit the workbook in Excel and import it back: hours, quantities, lines and wording are read; prices are always
        recalculated from PQP&apos;s rates. Cost and margin are internal. {estimate.rate_label}
      </p>

      <dialog ref={dialog} onClose={() => setDraft(null)} aria-labelledby="estimate-title"
        className="m-0 h-dvh max-h-none w-screen max-w-none bg-canvas p-0 text-body backdrop:bg-ink/50">
        {draft && (
          <Editor estimate={estimate} draft={draft} change={change} extraRoles={extraRoles} setExtraRoles={setExtraRoles}
            busy={busy} onDownload={downloadWorkbook} downloading={downloading} onClose={() => dialog.current?.close()} />
        )}
      </dialog>
      <span className="sr-only" aria-live="polite">{busy ? "Recalculating" : `Fee ${money(t.price, cur)}, margin ${pct(t.margin_pct)}`}</span>
    </div>
  );
}

function Summary({ estimate }: { estimate: Estimate }) {
  const t = estimate.totals;
  const cur = estimate.currency;
  const low = estimate.below_minimum;
  const stats: [string, string, string?][] = [
    [estimate.pricing === "tm" ? "Estimated fee" : "Fee", money(t.price, cur), t.discount ? `after ${pct(t.discount_rate)} discount` : undefined],
    ["Effort", `${fmt(t.days)} days`, `${fmt(t.hours)} hours`],
    ["Margin", pct(t.margin_pct), `${money(t.margin, cur)} on ${money(t.cost, cur)} cost`],
    ["Optional extras", money(t.optional_price, cur), "not in the fee"],
  ];
  return (
    <div className="flex flex-col gap-2">
      <dl className="grid grid-cols-2 gap-2 sm:grid-cols-4">
        {stats.map(([label, value, note]) => (
          <div key={label} className="rounded-lg border border-line bg-card px-3 py-2">
            <dt className="text-xs font-medium text-muted">{label}</dt>
            <dd className={`text-lg font-semibold tabular-nums ${label === "Margin" ? (low ? "text-fail-text" : "text-ok-text") : "text-strong"}`}>{value}</dd>
            {note && <dd className="text-xs text-muted">{note}</dd>}
          </div>
        ))}
      </dl>
      <p className={`flex items-center gap-1.5 text-sm ${low ? "text-fail-text" : "text-ok-text"}`}>
        {low ? <CircleAlert aria-hidden="true" className="size-4" /> : <CircleCheck aria-hidden="true" className="size-4" />}
        {low
          ? `Below the ${pct(estimate.minimum_margin)} minimum margin: the reviewer is asked to approve the price.`
          : `At or above the ${pct(estimate.minimum_margin)} minimum margin.`}
        <span className="text-muted">· {estimate.profile.label}</span>
      </p>
    </div>
  );
}

function Editor({ estimate, draft, change, extraRoles, setExtraRoles, busy, onDownload, downloading, onClose }: {
  estimate: Estimate;
  draft: EstimateInput;
  change: (next: EstimateInput) => void;
  extraRoles: string[];
  setExtraRoles: (r: string[]) => void;
  busy: boolean;
  onDownload: () => void;
  downloading: boolean;
  onClose: () => void;
}) {
  const cur = estimate.currency;
  const roles = new Map(estimate.roles.map((r) => [r.code, r]));
  const inDraft = draft.buckets.flatMap((b) => b.lines.flatMap((l) => Object.keys(l.effort)));
  const columns = estimate.roles.map((r) => r.code)
    .filter((c) => estimate.used_roles.includes(c) || inDraft.includes(c) || extraRoles.includes(c));
  const spare = estimate.roles.filter((r) => !columns.includes(r.code));
  const computed = new Map<string, EstimateLine>(estimate.buckets.flatMap((b) => b.lines.map((l) => [l.id, l] as const)));
  const bucketTotals = new Map(estimate.buckets.map((b) => [b.id, b]));
  const monthly = estimate.payments.kind === "monthly";
  const t = estimate.totals;

  // a person who changes the hours or the quantity has decided them: they are no longer a suggestion
  const setLine = (bi: number, li: number, patch: Partial<EstimateLineInput>) => change({
    ...draft, buckets: draft.buckets.map((b, i) => i !== bi ? b : { ...b, lines: b.lines.map((l, j) => j !== li ? l
      : { ...l, ...patch, ...("effort" in patch || "qty" in patch ? { suggested: false } : {}) }) }),
  });
  const setBucket = (bi: number, patch: Partial<EstimateInput["buckets"][number]>) =>
    change({ ...draft, buckets: draft.buckets.map((b, i) => i !== bi ? b : { ...b, ...patch }) });
  const removeLine = (bi: number, li: number) => setBucket(bi, { lines: draft.buckets[bi].lines.filter((_, j) => j !== li) });
  const addLine = (bi: number) => setBucket(bi, { lines: [...draft.buckets[bi].lines, blankLine()] });
  const addBucket = () => {
    const last = draft.buckets.at(-1);
    change({ ...draft, buckets: [...draft.buckets, {
      id: newId("b"), name: "New bucket of work", start_week: last ? last.start_week + last.weeks : 0, weeks: 2, lines: [blankLine()],
    }] });
  };
  const width = 13 + columns.length;

  return (
    <div className="flex h-full flex-col">
      <header className="flex flex-wrap items-center gap-x-6 gap-y-3 border-b border-line bg-card px-4 py-3 sm:px-6">
        <div className="min-w-0 flex-1">
          <h2 id="estimate-title">Work breakdown</h2>
          <p className="text-sm text-muted">Hours are per unit of each line. Every number below is recalculated from the rate card.</p>
        </div>
        <dl className="flex flex-wrap gap-x-5 gap-y-1 text-sm">
          <div><dt className="text-xs text-muted">{estimate.pricing === "tm" ? "Estimated fee" : "Fee"}</dt><dd className="font-semibold tabular-nums text-strong">{money(t.price, cur)}</dd></div>
          <div><dt className="text-xs text-muted">Cost</dt><dd className="font-semibold tabular-nums text-strong">{money(t.cost, cur)}</dd></div>
          <div><dt className="text-xs text-muted">Margin</dt><dd className={`font-semibold tabular-nums ${estimate.below_minimum ? "text-fail-text" : "text-ok-text"}`}>{pct(t.margin_pct)}</dd></div>
          <div><dt className="text-xs text-muted">Effort</dt><dd className="font-semibold tabular-nums text-strong">{fmt(t.days)} days</dd></div>
        </dl>
        <div className="flex items-center gap-2">
          <span aria-live="polite" className="text-xs text-muted">{busy ? "Recalculating…" : ""}</span>
          <button type="button" className={secondary} disabled={downloading} onClick={onDownload}>
            <Download aria-hidden="true" className="size-4" /> Workbook
          </button>
          <button type="button" className={`${btn} action-primary px-4`} onClick={onClose}>Done</button>
        </div>
      </header>

      <div className="flex flex-wrap items-end gap-4 border-b border-line-soft bg-page px-4 py-3 text-sm sm:px-6">
        <label className="flex flex-col gap-1">
          <span className="text-xs font-medium text-muted">Rate profile</span>
          <select className={`${cell} w-60`} value={draft.profile ?? ""} onChange={(e) => change({ ...draft, profile: e.target.value || null })}>
            <option value="">From the client&apos;s agreement ({estimate.profile.label})</option>
            {estimate.profiles.map((p) => <option key={p.id} value={p.id}>{p.label}</option>)}
          </select>
        </label>
        <label className="flex flex-col gap-1">
          <span className="text-xs font-medium text-muted">Project management (% of hours)</span>
          <input type="number" min={0} max={30} step={1} className={`${num} w-28`} value={Math.round(draft.pm_share * 1000) / 10}
            onChange={(e) => change({ ...draft, pm_share: Math.min(Math.max(toNum(e.target.value), 0), 30) / 100 })} />
        </label>
        <label className="flex flex-col gap-1">
          <span className="text-xs font-medium text-muted">Discount (%, up to {Math.round(estimate.max_discount * 100)})</span>
          <input type="number" min={0} max={estimate.max_discount * 100} step={1} className={`${num} w-28`} value={Math.round(draft.discount * 1000) / 10}
            onChange={(e) => change({ ...draft, discount: Math.min(Math.max(toNum(e.target.value), 0), estimate.max_discount * 100) / 100 })} />
        </label>
        {spare.length > 0 && (
          <label className="flex flex-col gap-1">
            <span className="text-xs font-medium text-muted">Add a role column</span>
            <select className={`${cell} w-60`} value="" onChange={(e) => e.target.value && setExtraRoles([...extraRoles, e.target.value])}>
              <option value="">Choose a role…</option>
              {spare.map((r) => <option key={r.code} value={r.code}>{r.name} ({r.code}) · {money(r.day_rate, cur)}/day</option>)}
            </select>
          </label>
        )}
      </div>

      <div className="min-h-0 flex-1 overflow-auto px-4 py-4 sm:px-6">
        <table className="w-max min-w-full border-separate border-spacing-0 text-sm">
          <thead className="sticky top-0 z-10">
            <tr className="bg-nav text-left text-xs font-semibold text-nav-text">
              <th scope="col" className="sticky left-0 z-10 w-64 bg-nav px-2 py-2">Work item</th>
              <th scope="col" className="w-56 px-2 py-2">Deliverable</th>
              <th scope="col" className="w-52 px-2 py-2">Client provides</th>
              <th scope="col" className="w-28 px-2 py-2">Where</th>
              <th scope="col" className="w-20 px-2 py-2">Qty</th>
              <th scope="col" className="w-24 px-2 py-2">Unit</th>
              <th scope="col" className="w-16 px-2 py-2">Optional</th>
              {columns.map((c) => (
                <th key={c} scope="col" className="w-24 px-2 py-2" title={`${roles.get(c)?.name}: ${money(roles.get(c)?.rate ?? 0, cur)} an hour, costs ${money(roles.get(c)?.cost ?? 0, cur)}`}>
                  {roles.get(c)?.name} <span className="font-normal opacity-80">({c})</span>
                </th>
              ))}
              <th scope="col" className="w-24 px-2 py-2">Fixed fee</th>
              <th scope="col" className="w-24 px-2 py-2">Fixed cost</th>
              <th scope="col" className="w-20 px-2 py-2 text-right">Hours</th>
              <th scope="col" className="w-24 px-2 py-2 text-right">Fee</th>
              <th scope="col" className="w-20 px-2 py-2 text-right">Margin</th>
              <th scope="col" className="w-10 px-2 py-2"><span className="sr-only">Remove</span></th>
            </tr>
          </thead>
          {draft.buckets.map((b, bi) => {
            const total = bucketTotals.get(b.id);
            return (
              <tbody key={b.id}>
                <tr className="bg-sunken">
                  <td colSpan={width} className="px-2 py-2">
                    <div className="flex flex-wrap items-center gap-3">
                      <input aria-label="Bucket name" className={`${cell} w-72 font-semibold`} value={b.name}
                        onChange={(e) => setBucket(bi, { name: e.target.value })} />
                      {monthly && (
                        <>
                          <label className="flex items-center gap-1.5 text-xs text-muted">Starts in week
                            <input type="number" min={1} className={`${num} w-16`} value={b.start_week + 1}
                              onChange={(e) => setBucket(bi, { start_week: Math.max(toNum(e.target.value) - 1, 0) })} />
                          </label>
                          <label className="flex items-center gap-1.5 text-xs text-muted">for
                            <input type="number" min={1} className={`${num} w-16`} value={b.weeks}
                              onChange={(e) => setBucket(bi, { weeks: Math.max(toNum(e.target.value), 1) })} /> weeks
                          </label>
                        </>
                      )}
                      <button type="button" className={`${btn} h-8 text-brand-text hover:bg-brand-soft`} onClick={() => addLine(bi)}>
                        <Plus aria-hidden="true" className="size-4" /> Line
                      </button>
                      <button type="button" className={`${btn} h-8 text-muted hover:bg-card hover:text-fail-text`}
                        onClick={() => change({ ...draft, buckets: draft.buckets.filter((_, i) => i !== bi) })}>
                        <Trash2 aria-hidden="true" className="size-4" /> Remove bucket
                      </button>
                    </div>
                  </td>
                </tr>
                {b.lines.map((l, li) => {
                  const c = computed.get(l.id);
                  const off = c && !c.active;
                  const label = l.name || "New line";
                  return (
                    <tr key={l.id} className={`align-top ${off ? "opacity-50" : ""}`}>
                      <td className="sticky left-0 z-[1] border-b border-line-soft bg-canvas px-1 py-1">
                        <input aria-label="Work item" className={cell} value={l.name} placeholder="Work item"
                          onChange={(e) => setLine(bi, li, { name: e.target.value })} />
                        {off && l.when && <p className="px-1 pt-0.5 text-xs text-muted">Only when {Object.entries(l.when).map(([k, v]) => `${k.replace(/_/g, " ")} is ${v}`).join(" and ")}</p>}
                        {l.suggested && (
                          <p className="flex items-start gap-1 px-1 pt-1 text-xs text-accent">
                            <Sparkles aria-hidden="true" className="mt-0.5 size-3 shrink-0" />
                            <span className="flex-1"><span className="font-semibold">Suggested hours.</span> {l.basis}</span>
                            <button type="button" className="font-semibold text-brand-text hover:underline" onClick={() => setLine(bi, li, { suggested: false })}>Confirm</button>
                          </p>
                        )}
                      </td>
                      <td className="border-b border-line-soft px-1 py-1">
                        <input aria-label={`${label}: deliverable`} className={cell} value={l.deliverable} placeholder="What the client gets"
                          aria-invalid={!l.deliverable && !l.optional && !off} onChange={(e) => setLine(bi, li, { deliverable: e.target.value })} />
                      </td>
                      <td className="border-b border-line-soft px-1 py-1">
                        <input aria-label={`${label}: client provides`} className={cell} value={l.dependency} placeholder="Nothing"
                          onChange={(e) => setLine(bi, li, { dependency: e.target.value })} />
                      </td>
                      <td className="border-b border-line-soft px-1 py-1">
                        <div className="flex items-center gap-1">
                          <select aria-label={`${label}: where`} className={cell} disabled={!!l.where_from}
                            value={l.where_from ? (c?.where ?? l.where) : l.where}
                            onChange={(e) => setLine(bi, li, { where: e.target.value as EstimateLineInput["where"] })}>
                            <option value="remote">Remote</option>
                            <option value="onsite">On site</option>
                          </select>
                          {l.where_from && <Unlink title="Follows the audit mode. Set it by hand instead"
                            onClick={() => setLine(bi, li, { where: c?.where ?? l.where, where_from: undefined })} />}
                        </div>
                      </td>
                      <td className="border-b border-line-soft px-1 py-1">
                        <div className="flex items-center gap-1">
                          <input type="number" min={0} step="any" aria-label={`${label}: quantity`} className={num} disabled={!!l.qty_from}
                            value={l.qty_from ? (c?.qty ?? l.qty) : l.qty} onChange={(e) => setLine(bi, li, { qty: toNum(e.target.value) })} />
                          {l.qty_from && <Unlink title={`Follows the ${l.qty_from.replace(/_/g, " ")}. Set it by hand instead`}
                            onClick={() => setLine(bi, li, { qty: c?.qty ?? l.qty, qty_from: undefined })} />}
                        </div>
                      </td>
                      <td className="border-b border-line-soft px-1 py-1">
                        <input aria-label={`${label}: unit`} className={cell} value={l.unit} placeholder="—"
                          onChange={(e) => setLine(bi, li, { unit: e.target.value })} />
                      </td>
                      <td className="border-b border-line-soft px-1 py-1 text-center">
                        <input type="checkbox" aria-label={`${label}: optional extra`} className="mt-2 size-4 accent-brand" checked={l.optional}
                          onChange={(e) => setLine(bi, li, { optional: e.target.checked })} />
                      </td>
                      {columns.map((code) => (
                        <td key={code} className="border-b border-line-soft px-1 py-1">
                          <input type="number" min={0} step="any" aria-label={`${label}: hours for ${roles.get(code)?.name}`} className={num}
                            value={l.effort[code] ?? ""} placeholder="0"
                            onChange={(e) => {
                              const effort = { ...l.effort };
                              const h = toNum(e.target.value);
                              if (h > 0) effort[code] = h; else delete effort[code];
                              setLine(bi, li, { effort });
                            }} />
                        </td>
                      ))}
                      <td className="border-b border-line-soft px-1 py-1">
                        <input type="number" min={0} step={1} aria-label={`${label}: fixed fee`} className={num} value={l.fixed_price || ""} placeholder="0"
                          onChange={(e) => setLine(bi, li, { fixed_price: Math.round(toNum(e.target.value)) })} />
                      </td>
                      <td className="border-b border-line-soft px-1 py-1">
                        <input type="number" min={0} step={1} aria-label={`${label}: fixed cost`} className={num} value={l.fixed_cost || ""} placeholder="0"
                          onChange={(e) => setLine(bi, li, { fixed_cost: Math.round(toNum(e.target.value)) })} />
                      </td>
                      <td className="border-b border-line-soft px-2 py-2 text-right tabular-nums text-muted">{c ? fmt(c.hours) : "…"}</td>
                      <td className="border-b border-line-soft px-2 py-2 text-right font-medium tabular-nums text-strong">{c ? money(c.price, cur) : "…"}</td>
                      <td className="border-b border-line-soft px-2 py-2 text-right tabular-nums text-muted">{c && c.price ? pct(c.margin / c.price) : "—"}</td>
                      <td className="border-b border-line-soft px-1 py-1">
                        <button type="button" aria-label={`Remove ${label}`} onClick={() => removeLine(bi, li)}
                          className="inline-flex size-8 items-center justify-center rounded-md text-muted hover:bg-fail-bg hover:text-fail-text">
                          <Trash2 aria-hidden="true" className="size-4" />
                        </button>
                      </td>
                    </tr>
                  );
                })}
                {total && (
                  <>
                    <tr className="text-muted">
                      <td className="sticky left-0 z-[1] bg-canvas px-2 py-1.5">Project management ({Math.round(draft.pm_share * 100)}% of hours)</td>
                      <td colSpan={width - 5} />
                      <td className="px-2 py-1.5 text-right tabular-nums">{fmt(total.pm.hours)}</td>
                      <td className="px-2 py-1.5 text-right tabular-nums">{money(total.pm.price, cur)}</td>
                      <td colSpan={2} />
                    </tr>
                    <tr className="bg-page font-semibold text-strong">
                      <td className="sticky left-0 z-[1] bg-page px-2 py-2">Total: {b.name}</td>
                      <td colSpan={width - 5} />
                      <td className="px-2 py-2 text-right tabular-nums">{fmt(total.hours)}</td>
                      <td className="px-2 py-2 text-right tabular-nums">{money(total.price, cur)}</td>
                      <td className="px-2 py-2 text-right tabular-nums">{total.price ? pct(total.margin / total.price) : "—"}</td>
                      <td />
                    </tr>
                  </>
                )}
              </tbody>
            );
          })}
        </table>
        <button type="button" className={`${secondary} mt-4`} onClick={addBucket}>
          <Plus aria-hidden="true" className="size-4" /> Add a bucket of work
        </button>

        <dl className="mt-6 grid max-w-xl grid-cols-[1fr_auto] gap-x-6 gap-y-1 text-sm">
          <dt className="text-muted">List price</dt><dd className="text-right tabular-nums">{money(t.list_price, cur)}</dd>
          {t.discount > 0 && <><dt className="text-muted">Discount ({pct(t.discount_rate)})</dt><dd className="text-right tabular-nums">−{money(t.discount, cur)}</dd></>}
          <dt className="font-semibold text-strong">{estimate.pricing === "tm" ? "Estimated fee" : "Fee"}</dt><dd className="text-right font-semibold tabular-nums text-strong">{money(t.price, cur)}</dd>
          <dt className="text-muted">Internal cost</dt><dd className="text-right tabular-nums">{money(t.cost, cur)}</dd>
          <dt className="text-muted">Margin</dt>
          <dd className={`text-right font-semibold tabular-nums ${estimate.below_minimum ? "text-fail-text" : "text-ok-text"}`}>{money(t.margin, cur)} · {pct(t.margin_pct)}</dd>
          <dt className="text-muted">Optional extras (priced separately)</dt><dd className="text-right tabular-nums">{money(t.optional_price, cur)}</dd>
          {t.onsite_days > 0 && <><dt className="text-muted">Travel budget ({fmt(t.onsite_days)} days on site, billed at cost)</dt><dd className="text-right tabular-nums">{money(t.travel_budget, cur)}</dd></>}
        </dl>
        {estimate.issues.length > 0 && (
          <ul className="mt-4 max-w-xl space-y-1 rounded-lg bg-fail-bg px-3 py-2 text-sm text-fail-text">
            {estimate.issues.map((i, n) => <li key={n}>{i.issue}</li>)}
          </ul>
        )}
      </div>
    </div>
  );
}

function Unlink({ title, onClick }: { title: string; onClick: () => void }) {
  return (
    <button type="button" title={title} aria-label={title} onClick={onClick}
      className="inline-flex size-7 shrink-0 items-center justify-center rounded-md text-muted hover:bg-sunken hover:text-strong">
      <Link2Off aria-hidden="true" className="size-3.5" />
    </button>
  );
}
