"use client";

import { ClipboardPaste, FileText } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useId, useRef, useState, useSyncExternalStore, useTransition } from "react";

import { DisclosureSummary, LinkArrow } from "@/components/icons";
import { createDraft, evaluateDraft, readBrief } from "@/app/actions";
import { DraftPreview } from "@/components/draft-preview";
import { EstimatePanel } from "@/components/estimate-editor";
import { Spinner } from "@/components/pending";
import { citationHref } from "@/components/ui";
import type { BriefReading, DraftEvaluation, DraftField, DraftInput, DraftInputs, DraftSource, EstimateInput } from "@/lib/api";

const SOURCE: Record<DraftSource, string> = {
  fixed: "Template",
  register: "Client register",
  entered: "Entered",
  brief: "From your brief",
  calculated: "Calculated",
  override: "Edited calculation",
  library: "Library",
};

const field = "w-full rounded-lg border border-line-strong bg-card px-3 py-2.5 text-base text-strong placeholder:text-faint focus:border-brand aria-invalid:border-fail";
const button = "rounded-lg px-3 py-2 text-sm font-semibold disabled:cursor-not-allowed disabled:opacity-50";
const VIEWS = [{ guided: false, label: "Sections" }, { guided: true, label: "One at a time" }] as const;

// Each person's last chosen view, kept in their browser: a convenience only. Without storage the choice
// lasts until the page is left, and the form is the fallback.
const VIEW_KEY = "draft-view";
const viewListeners = new Set<() => void>();
let chosenView: boolean | null = null;

function savedGuided(): boolean {
  if (chosenView !== null) return chosenView;
  try { return localStorage.getItem(VIEW_KEY) === "guided"; } catch { return false; }
}

function saveGuided(guided: boolean) {
  chosenView = guided;
  try { localStorage.setItem(VIEW_KEY, guided ? "guided" : "form"); } catch { /* not remembered */ }
  viewListeners.forEach((notify) => notify());
}

function onViewChange(notify: () => void) {
  viewListeners.add(notify);
  return () => { viewListeners.delete(notify); };
}

function focusDraftField(name: string) {
  const row = document.getElementById(`field-${name}`);
  const panel = row?.closest("details");
  if (panel) panel.open = true;
  row?.scrollIntoView({ block: "center" });
  const target = row?.querySelector<HTMLElement>("input, textarea, select")
    ?? row;
  target?.focus({ preventScroll: true });
}

export function DraftEditor({ template, client, initial, initialInputs, initialEstimate = null, revises }: {
  template: { id: string; title: string };
  client: { id: string; name: string };
  initial: DraftEvaluation;
  initialInputs: DraftInputs;
  initialEstimate?: EstimateInput | null;   // a revision starts from the rejected version's work breakdown
  revises?: number;
}) {
  const [inputs, setInputs] = useState(initialInputs);
  const currentInputs = useRef(initialInputs);
  const estimateInput = useRef<EstimateInput | null>(initialEstimate);
  const [evaluation, setEvaluation] = useState(initial);
  const [showBrief, setShowBrief] = useState(false);
  const [readingBrief, setReadingBrief] = useState(false);
  const guided = useSyncExternalStore(onViewChange, savedGuided, () => false);
  const [guidedField, setGuidedField] = useState<string | null>(null);
  const [focusField, setFocusField] = useState<string | null>(null);
  const [checking, setChecking] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [checkError, setCheckError] = useState<string | null>(null);
  const [generating, startGenerate] = useTransition();
  const latest = useRef(0);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const router = useRouter();

  useEffect(() => () => {
    latest.current += 1;
    if (timer.current) clearTimeout(timer.current);
  }, []);

  function chooseView(next: boolean) {
    setFocusField(null);
    setGuidedField(null);
    saveGuided(next);
  }

  function update(next: DraftInputs, estimate: EstimateInput | null = estimateInput.current) {
    currentInputs.current = next;
    setInputs(next);
    setChecking(true);
    setCheckError(null);
    setError(null);
    const request = ++latest.current;
    if (timer.current) clearTimeout(timer.current);
    timer.current = setTimeout(async () => {
      try {
        const res = await evaluateDraft(template.id, client.id, next, revises, estimate);
        if (request !== latest.current) return;
        if (res.error !== undefined) setCheckError(res.error);
        else setEvaluation(res.evaluation);
      } catch {
        if (request === latest.current) setCheckError("The fields could not be checked. Try again.");
      } finally {
        if (request === latest.current) setChecking(false);
      }
    }, 250);
  }

  const set: Setter = (name, change) => {
    const next = { ...currentInputs.current };
    if (change === null) delete next[name];
    else next[name] = { ...next[name], ...change };
    if (name === "site" && change?.value !== undefined && change.value !== currentInputs.current.site?.value) {
      delete next.site_name;
      delete next.site_address;
      delete next.previous_audit;
    }
    update(next);
  };
  const type = (name: string, value: string) => set(name, { value, source: undefined, dismissed: undefined });

  function applyBrief(reading: BriefReading) {
    const next = { ...currentInputs.current };
    let applied = 0;
    for (const [name, value] of Object.entries(reading.inputs)) {
      const existing = next[name];
      if (existing?.value !== undefined) continue;
      if (name === "site" && value.value !== existing?.value) {
        delete next.site_name;
        delete next.site_address;
        delete next.previous_audit;
      }
      next[name] = value;
      applied += 1;
    }
    if (applied) update(next);
    return applied;
  }

  const fields = evaluation.fields.filter((f) => f.applies);
  const editable = fields.filter((f) => f.source !== "fixed");
  const open = editable.filter((f) => f.issue);
  const done = editable.length - open.length;

  // One at a time stays on the field being answered: a date that becomes valid mid-typing must not jump ahead.
  const firstOpen = open.find((f) => f.source !== "calculated" || f.value !== null) ?? open[0];
  if (guided && guidedField === null && firstOpen) setGuidedField(firstOpen.name);

  const busy = checking || !!checkError || generating;

  useEffect(() => {
    if (focusField && !guided) focusDraftField(focusField);
  }, [focusField, guided]);

  function pick(name: string) {  // go to a field in the view the person chose
    if (guided) {
      setGuidedField(name);
      return;
    }
    if (focusField === name) focusDraftField(name);
    setFocusField(name);
  }

  function generate() {
    startGenerate(async () => {
      try {
        const res = await createDraft(template.id, client.id, currentInputs.current, revises, estimateInput.current);
        if (res.error !== undefined) setError(res.error);
        else router.push(`/drafts/${res.seq}`);
      } catch {
        setError("The draft could not be generated. Check your documents before trying again.");
      }
    });
  }

  return (
    <div className="grid items-start gap-6 xl:grid-cols-[minmax(0,1.1fr)_minmax(0,1fr)]">
      <section aria-labelledby="draft-fields-heading" className="min-w-0 rounded-card border border-line bg-card shadow-card">
        <header className="space-y-4 rounded-t-card border-b border-line-soft bg-page p-4 sm:p-5">
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <h2 id="draft-fields-heading" className="text-strong">Document fields</h2>
            <a href="#document-preview" className="text-sm font-medium text-brand-text hover:underline xl:hidden">
              Preview <LinkArrow direction="down" />
            </a>
          </div>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div role="group" aria-label="Field view" className="inline-flex rounded-lg bg-sunken p-1">
              {VIEWS.map((view) => (
                <button key={view.label} type="button" aria-pressed={guided === view.guided} onClick={() => chooseView(view.guided)}
                  className={`${button} ${guided === view.guided ? "bg-nav text-nav-text" : "text-muted hover:text-strong"}`}>
                  {view.label}
                </button>
              ))}
            </div>
            <button type="button" aria-expanded={showBrief} aria-controls="brief-tools"
              onClick={() => setShowBrief(!showBrief)}
              className={`${button} inline-flex items-center gap-1.5 text-brand-text hover:bg-brand-soft`}>
              <ClipboardPaste aria-hidden="true" className="size-4" />
              {showBrief ? "Hide brief" : "Paste a brief"}
            </button>
          </div>
          <p className="text-sm text-muted">Edit any prefilled value here. Generate the draft when the fields are ready.</p>
          <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
            <Progress done={done} total={editable.length} checking={checking} />
            {!guided && firstOpen && (
              <button type="button" disabled={busy} onClick={() => pick(firstOpen.name)}
                className="text-xs font-semibold text-brand-text hover:underline disabled:opacity-50">
                Go to next field <LinkArrow />
              </button>
            )}
          </div>
        </header>

        <div id="brief-tools" hidden={!showBrief} className="border-b border-line-soft p-4 sm:p-5">
          <QuickMode template={template.id} client={client} onRead={applyBrief} onBusy={setReadingBrief} />
        </div>

        {guided
          ? <GuidedMode fields={fields} open={open} inputs={inputs} checking={busy}
              active={guidedField} onNext={() => setGuidedField(null)} set={set} type={type} />
          : <FormMode fields={fields} inputs={inputs} set={set} type={type} />}

        {evaluation.estimate && (
          <section aria-labelledby="estimate-heading" className="space-y-3 border-t border-line-soft p-4 sm:p-5">
            <h3 id="estimate-heading">Work breakdown</h3>
            <p className="text-sm text-muted">Who does each part, where, and for how many hours. The fee, invoices and team days in the document come from here.</p>
            <EstimatePanel estimate={evaluation.estimate} busy={checking}
              onChange={(next) => { estimateInput.current = next; update(currentInputs.current, next); }}
              download={{ template: template.id, client: client.id, inputs, revises }} />
          </section>
        )}

        <footer className="sticky bottom-0 z-10 space-y-2 rounded-b-card border-t border-line bg-card p-4 sm:p-5">
          {error && <p role="alert" className="rounded-lg bg-fail-bg px-3 py-2 text-sm text-fail-text">{error}</p>}
          {checkError && (
            <div role="alert" className="flex flex-wrap items-center gap-2 rounded-lg bg-fail-bg px-3 py-2 text-sm text-fail-text">
              {checkError}
              <button type="button" className="font-semibold underline" onClick={() => update(currentInputs.current)}>Retry checks</button>
            </div>
          )}
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className={`text-sm ${evaluation.ready && !busy && !readingBrief ? "font-semibold text-ok-text" : "text-muted"}`} role="status">
              {readingBrief ? "Reading brief…" : checking ? "Checking fields…"
                : checkError ? "Checks need to be retried."
                : evaluation.ready ? "Ready for QP review."
                : "Complete the fields to generate."}
            </p>
            <button type="button" onClick={generate} disabled={!evaluation.ready || busy || readingBrief}
              className={`${button} action-primary px-4`}>
              {generating ? "Generating…" : "Generate Word draft"}
            </button>
          </div>
        </footer>
      </section>

      <aside id="document-preview" aria-labelledby="document-preview-heading"
        className="min-w-0 scroll-mt-6 rounded-card border border-line-soft bg-sunken/50 p-3 sm:p-4 xl:sticky xl:top-6 xl:max-h-[calc(100dvh-3rem)] xl:overflow-y-auto">
        <div className="mb-3 flex items-center gap-2">
          <FileText aria-hidden="true" className="size-5 text-brand-text" />
          <h2 id="document-preview-heading" className="text-strong">Word preview</h2>
        </div>
        <p className="mb-3 text-xs text-muted">Select highlighted text to edit its field.</p>
        <DraftPreview blocks={evaluation.preview} stamp="PREVIEW · UNSUBMITTED" onPick={pick} />
        <p className="mt-3 text-xs text-muted">{evaluation.template.notice}</p>
      </aside>
    </div>
  );
}

function Progress({ done, total, checking }: { done: number; total: number; checking: boolean }) {
  const percent = Math.round((done / Math.max(total, 1)) * 100);

  return (
    <div className="flex min-w-40 flex-1 items-center gap-2">
      <div role="progressbar" aria-label="Document fields ready" aria-valuenow={percent}
        className="h-1.5 min-w-12 flex-1 overflow-hidden rounded-full bg-sunken">
        <div className="h-full rounded-full bg-brand motion-safe:transition-[width]" style={{ width: `${percent}%` }} />
      </div>
      <span className="flex items-center gap-1 whitespace-nowrap text-xs font-medium text-muted">
        {checking && <Spinner className="size-3.5" />} {done} of {total} ready
      </span>
    </div>
  );
}

// --- quick mode ------------------------------------------------------------------------

function QuickMode({ template, client, onRead, onBusy }: {
  template: string;
  client: { id: string; name: string };
  onRead: (r: BriefReading) => number;
  onBusy: (busy: boolean) => void;
}) {
  const [brief, setBrief] = useState("");
  const [result, setResult] = useState<{ reading: BriefReading; applied: number } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, start] = useTransition();

  function read() {
    setError(null);
    setResult(null);
    onBusy(true);
    start(async () => {
      try {
        const res = await readBrief(template, client.id, brief);
        if (res.error !== undefined) setError(res.error);
        else setResult({ reading: res.reading, applied: onRead(res.reading) });
      } catch {
        setError("The brief could not be read. You can try again or fill in the fields.");
      } finally {
        onBusy(false);
      }
    });
  }

  return (
    <div className="space-y-3">
      <label className="flex flex-col gap-1.5 text-sm">
        <span className="font-semibold text-strong">Your brief</span>
        <textarea disabled={busy} value={brief} onChange={(e) => setBrief(e.target.value)} rows={3} maxLength={2000} className={field}
          placeholder={`e.g. ${client.name} requests an onsite supplier audit. Include the site, audit dates, reference, scope and signing deadline.`} />
      </label>
      <div className="mt-2 flex flex-wrap items-center gap-3">
        <button type="button" onClick={read} disabled={busy || brief.trim().length < 10} className={`${button} bg-brand-soft text-brand-text hover:bg-brand-tint`}>
          {busy ? "Reading…" : "Read my brief"}
        </button>
        <p className="text-xs text-muted">The AI checks proposed values against your brief and fills them in for you to edit.</p>
      </div>
      {error && <p className="mt-3 rounded-lg bg-fail-bg px-3 py-2 text-sm text-fail-text">{error}</p>}
      {result && (
        <div className="mt-3 rounded-lg bg-page p-3 text-sm">
          <p className="text-strong">
            Added {result.applied} field{result.applied === 1 ? "" : "s"} from your brief. Check proposed values below (marked{" "}
            <span className="font-semibold">{SOURCE.brief}</span>).
          </p>
          {result.applied < result.reading.read.length && <p className="mt-1 text-muted">Existing entries were kept.</p>}
          {result.reading.dropped.length > 0 && (
            <p className="mt-1 text-muted">
              Left out because your brief does not say it: {result.reading.dropped.map((d) => `${d.label} (“${d.value}”)`).join(", ")}.
            </p>
          )}
        </div>
      )}
    </div>
  );
}

// --- guided mode -----------------------------------------------------------------------

function GuidedMode({ fields, open, inputs, checking, active, onNext, set, type }: {
  fields: DraftField[]; open: DraftField[]; inputs: DraftInputs; checking: boolean;
  active: string | null; onNext: () => void; set: Setter; type: Typer;
}) {
  const nextOpen = open.find((f) => f.source !== "calculated" || f.value !== null) ?? open[0];
  const next = fields.find((f) => f.name === active) ?? nextOpen;
  const fieldName = next?.name;

  useEffect(() => {
    if (!fieldName) return;
    const target = document.getElementById(`input-${fieldName}`) ?? document.getElementById(`field-${fieldName}`);
    target?.focus({ preventScroll: true });
  }, [fieldName]);

  if (!next) {
    return <p className="m-4 rounded-lg bg-ok-bg px-4 py-3 text-sm text-ok-text sm:m-5">All checks passed. Review the preview before generating the draft.</p>;
  }
  return (
    <div className="min-h-44 p-4 sm:p-5">
      <p className="mb-3 text-xs font-semibold text-brand-text">{sectionTitle(next.group ?? "Other")}</p>
      <FieldRow key={next.name} f={next} input={inputs[next.name]} set={set} type={type} compact />
      <div className="mt-4 flex justify-end">
        <button type="button" disabled={checking || !!next.issue}
          onClick={onNext} className={`${button} action-primary`}>
          Next <LinkArrow />
        </button>
      </div>
    </div>
  );
}

// --- form mode -------------------------------------------------------------------------

export type Setter = (name: string, change: DraftInput | null) => void;
export type Typer = (name: string, value: string) => void;

const SECTION_TITLES: Record<string, string> = {
  Audit: "Audit details",
  Client: "Client information",
  Terms: "Fees and dates",
};

function sectionTitle(group: string) {
  return SECTION_TITLES[group] ?? group;
}

function FormMode({ fields, inputs, set, type }: {
  fields: DraftField[]; inputs: DraftInputs; set: Setter; type: Typer;
}) {
  const accordion = useId();
  const fixed = fields.filter((f) => f.source === "fixed");
  const editable = fields.filter((f) => f.source !== "fixed");
  const groups = [...new Set(editable.map((f) => f.group ?? "Other"))];
  const ordered = ["Audit", ...groups.filter((group) => group !== "Audit")].filter((group) => groups.includes(group));

  return (
    <div className="divide-y divide-line-soft">
      {ordered.map((group, index) => {
        const section = editable.filter((f) => (f.group ?? "Other") === group);
        const remaining = section.filter((f) => f.issue && !(f.source === "calculated" && f.value === null)).length;
        return (
          <details key={group} name={accordion} open={index === 0}>
            <DisclosureSummary className="px-4 py-4 text-base font-semibold text-strong hover:bg-page sm:px-5">
              <span>{sectionTitle(group)}</span>
              <span className={`ml-3 rounded-full px-2 py-0.5 text-xs font-medium ${remaining ? "bg-sunken text-muted" : "bg-ok-bg text-ok-text"}`}>
                {remaining ? `${remaining} to do` : "Ready"}
              </span>
            </DisclosureSummary>
            <div className="border-t border-line-soft px-4 pb-4 sm:px-5">
              <div className="divide-y divide-line-soft">
                {section.map((f) => <FieldRow key={f.name} f={f} input={inputs[f.name]} set={set} type={type} />)}
              </div>
            </div>
          </details>
        );
      })}
      {fixed.length > 0 && (
        <details name={accordion}>
          <DisclosureSummary className="px-4 py-4 text-sm font-medium text-muted hover:bg-page sm:px-5">Fixed template values</DisclosureSummary>
          <div className="divide-y divide-line-soft border-t border-line-soft px-4 sm:px-5">
            {fixed.map((f) => <FieldRow key={f.name} f={f} set={set} type={type} />)}
          </div>
        </details>
      )}
    </div>
  );
}

export function FieldRow({ f, input, set, type, compact = false }: {
  f: DraftField; input?: DraftInput; set: Setter; type: Typer; compact?: boolean;
}) {
  const raw = String((input?.value === undefined ? f.value : input.value) ?? "");
  const readOnly = f.source === "fixed" || f.name === "sow_number";
  const id = `input-${f.name}`;
  const issue = f.issue === "Missing." && input?.value === undefined ? undefined : f.issue;
  const invalid = !!issue && (f.value !== null || input?.value !== undefined);
  const label = <>{f.label}{f.optional && <span className="font-normal text-faint"> (optional)</span>}</>;
  const labelClass = compact ? "text-lg font-semibold text-strong" : "text-sm font-medium text-strong";

  return (
    <div id={`field-${f.name}`} tabIndex={-1} className={`flex flex-col gap-1.5 ${compact ? "" : "py-4"}`}>
      <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
        {readOnly ? <span className={labelClass}>{label}</span> : <label htmlFor={id} className={labelClass}>{label}</label>}
        {f.source !== "entered" && <span className="text-xs text-faint">{SOURCE[f.source]}</span>}
      </div>

      {readOnly ? (
        <p className="text-base text-body">{f.display || <span className="text-faint">Assigned when the draft is generated</span>}</p>
      ) : (
        <Input id={id} f={f} raw={raw} issue={issue} invalid={invalid} onChange={(value) => type(f.name, value)} />
      )}

      {f.rule && <p id={`${id}-rule`} className="text-xs text-faint">{f.rule}</p>}
      {f.citation && (
        <Link href={citationHref(f.citation)} className="self-start text-xs font-medium text-brand-text hover:underline">
          Source: {f.citation.doc} v{f.citation.version} <LinkArrow />
        </Link>
      )}
      {f.dismissed && (
        <button type="button" className="self-start text-xs font-medium text-brand-text hover:underline"
          onClick={() => set(f.name, null)}>Restore library value</button>
      )}
      {f.source === "override" && f.calculated_value !== null && f.calculated_value !== undefined && (
        <p className="text-xs text-muted">
          The rule gives {String(f.calculated_value)}.{" "}
          <button type="button" className="font-medium text-brand-text hover:underline"
            onClick={() => set(f.name, null)}>Use the calculated value</button>
        </p>
      )}
      {f.register_value && f.source !== "register" && (
        <p className="text-xs text-muted">
          The register says “{f.register_value}”.{" "}
          <button type="button" className="font-medium text-brand-text hover:underline"
            onClick={() => set(f.name, null)}>Use the register value</button>
        </p>
      )}
      {issue && <p id={`${id}-issue`} className={`text-xs ${invalid ? "font-medium text-fail-text" : "text-muted"}`}>{issue}</p>}
    </div>
  );
}

export function Input({ id, f, raw, issue, invalid, onChange }: {
  id: string; f: DraftField; raw: string; issue?: string; invalid: boolean; onChange: (v: string) => void;
}) {
  const control = {
    id,
    "aria-invalid": invalid,
    "aria-required": !f.optional,
    "aria-describedby": [f.rule && `${id}-rule`, issue && `${id}-issue`].filter(Boolean).join(" ") || undefined,
  };
  if (f.options) {
    return (
      <select {...control} value={raw} onChange={(e) => onChange(e.target.value)} className={field}>
        <option value="">Choose…</option>
        {Object.entries(f.options).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
      </select>
    );
  }
  if (f.long) return <textarea {...control} value={raw} onChange={(e) => onChange(e.target.value)} rows={3} className={field} />;
  const kind = f.type === "date" ? "date" : f.type === "email" ? "email" : "text";
  return (
    <input {...control} type={kind} value={raw} onChange={(e) => onChange(e.target.value)} placeholder={f.hint ?? undefined}
      inputMode={f.type === "money" || f.type === "count" ? "numeric" : undefined} className={field} />
  );
}
