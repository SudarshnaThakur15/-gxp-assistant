"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState, useTransition } from "react";

import { createDraft, evaluateDraft, readBrief } from "@/app/actions";
import { Actions, Assistant, primary, reveal, secondary, Typing, User } from "@/components/draft-chat-ui";
import { FieldRow, Input, type Setter, type Typer } from "@/components/draft-editor";
import { DraftPreview } from "@/components/draft-preview";
import { EstimatePanel } from "@/components/estimate-editor";
import type { DraftEvaluation, DraftField, DraftInputs, EstimateInput } from "@/lib/api";

// The statement of work as a conversation: the template's own questions (its `ask` prompts), one at a
// time. What the client register already holds is shown once to confirm, the fees and dates the
// template's rules work out are shown at the end. The locked template wording never changes; the Word
// preview beside the conversation fills in as the answers come. A pasted client request can fill
// several answers at once: those values are read by AI, so each is shown for checking.

type Client = { id: string; name: string; short_name: string };
type Kind = "client" | "ask" | "estimate" | "derived" | "skip";
type Step = { key: string; kind: Kind; names: string[] };

function estimateLine(est: NonNullable<DraftEvaluation["estimate"]>): string {
  const t = est.totals;
  const cur = est.currency === "USD" ? "$" : `${est.currency} `;
  return `Fee ${cur}${t.price.toLocaleString("en-US")} for ${t.days.toLocaleString("en-US")} days · margin ${(t.margin_pct * 100).toFixed(1)}%`;
}

// what a value reads as: an option's label rather than its code
function shown(f: DraftField): string {
  if (f.value === null) return "";
  return f.options?.[String(f.value)] ?? (f.display || String(f.value));
}

function kindOf(f: DraftField): Kind {
  if (!f.applies || f.source === "fixed" || f.name === "sow_number") return "skip";
  if (f.source === "calculated" || f.source === "library" || f.source === "override") return "derived";
  if (f.source === "register" && !f.issue) return f.group === "Client" ? "client" : "derived";
  return "ask";
}

export function SowChat({ template, client, initial, opening }: {
  template: { id: string; title: string };
  client: Client;
  initial: DraftEvaluation;
  opening: React.ReactNode;
}) {
  const [evaluation, setEvaluation] = useState(initial);
  const [inputs, setInputs] = useState<DraftInputs>({});
  const current = useRef<DraftInputs>({});
  const estimateInput = useRef<EstimateInput | null>(null);   // null: the template's own work breakdown
  const [kinds, setKinds] = useState<Record<string, Kind>>(() => Object.fromEntries(initial.fields.map((f) => [f.name, kindOf(f)])));
  const [done, setDone] = useState<string[]>([]);
  const [order, setOrder] = useState<string[]>([]);
  const [editing, setEditing] = useState<string | null>(null);
  const [opened, setOpened] = useState<string[]>([]);
  const [checking, setChecking] = useState(false);
  const [advancing, setAdvancing] = useState(false);
  const pending = useRef(false);
  const [error, setError] = useState<string | null>(null);
  const [brief, setBrief] = useState<{ open: boolean; text: string; summary: string | null }>({ open: false, text: "", summary: null });
  const [reading, startReading] = useTransition();
  const [generating, startGenerate] = useTransition();
  const latest = useRef(0);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const router = useRouter();

  useEffect(() => () => {
    latest.current += 1;
    if (timer.current) clearTimeout(timer.current);
  }, []);

  function evaluate(next: DraftInputs, estimate: EstimateInput | null = estimateInput.current) {
    current.current = next;
    setInputs(next);
    pending.current = true;
    setChecking(true);
    setError(null);
    const request = ++latest.current;
    if (timer.current) clearTimeout(timer.current);
    timer.current = setTimeout(async () => {
      try {
        const res = await evaluateDraft(template.id, client.id, next, undefined, estimate);
        if (request !== latest.current) return;
        if (res.error !== undefined) { setError(res.error); return; }
        setEvaluation(res.evaluation);
        setKinds((prev) => {
          const add = { ...prev };
          for (const f of res.evaluation.fields) if (!(f.name in add) || (add[f.name] === "skip" && kindOf(f) !== "skip")) add[f.name] = kindOf(f);
          return add;
        });
      } catch {
        if (request === latest.current) setError("The fields could not be checked. Try again.");
      } finally {
        if (request === latest.current) {
          pending.current = false;
          setChecking(false);
          setAdvancing(false);
        }
      }
    }, 250);
  }

  // the same rules as the full form: choosing another site clears what came from the old one
  const set: Setter = (name, change) => {
    const next = { ...current.current };
    if (change === null) delete next[name];
    else next[name] = { ...next[name], ...change };
    if (name === "site" && change?.value !== undefined && change.value !== current.current.site?.value) {
      delete next.site_name;
      delete next.site_address;
      delete next.previous_audit;
    }
    evaluate(next);
  };
  const type: Typer = (name, value) => set(name, { value, source: undefined, dismissed: undefined });

  const fields = new Map(evaluation.fields.map((f) => [f.name, f]));
  const applies = (name: string) => fields.get(name)?.applies ?? false;
  // a question the register has answered since (the site's name and address, once the site is chosen)
  // is confirmed with the worked-out values instead of being asked
  const kindNow = (f: DraftField): Kind =>
    kinds[f.name] === "ask" && f.source === "register" && !f.issue && !done.includes(f.name) ? "derived" : kinds[f.name];
  const steps: Step[] = [];
  const byKind = (k: Kind) => evaluation.fields.filter((f) => applies(f.name) && kindNow(f) === k).map((f) => f.name);
  if (byKind("client").length) steps.push({ key: "confirm:client", kind: "client", names: byKind("client") });
  for (const name of byKind("ask")) steps.push({ key: name, kind: "ask", names: [name] });
  if (evaluation.estimate) steps.push({ key: "estimate", kind: "estimate", names: ["__estimate"] });
  if (byKind("derived").length) steps.push({ key: "confirm:derived", kind: "derived", names: byKind("derived") });
  const settled = (s: Step) => s.names.every((n) => done.includes(n));
  const next = steps.find((s) => !settled(s));
  const history = order.map((k) => steps.find((s) => s.key === k)).filter((s): s is Step => !!s && settled(s));

  function settle(step: Step) {
    setAdvancing(pending.current);
    setDone((prev) => [...new Set([...prev, ...step.names])]);
    setOrder((prev) => (prev.includes(step.key) ? prev : [...prev, step.key]));
    setEditing(null);
    reveal("sow-chat-end");
  }

  function read() {
    const text = brief.text.trim();
    startReading(async () => {
      try {
        const res = await readBrief(template.id, client.id, text);
        if (res.error !== undefined) { setError(res.error); return; }
        const next = { ...current.current };
        const applied: string[] = [];
        for (const [name, value] of Object.entries(res.reading.inputs)) {
          if (next[name]?.value !== undefined) continue;
          next[name] = value;
          applied.push(name);
        }
        const labels = applied.map((n) => fields.get(n)?.label ?? n);
        const dropped = res.reading.dropped.map((d) => `${d.label} (“${d.value}”)`);
        setBrief({ open: false, text, summary: (labels.length ? `I took these from the request: ${labels.join(", ")}. Check each one below.` : "I found nothing I could use in the request.")
          + (dropped.length ? ` I left out what the request does not say: ${dropped.join(", ")}.` : "") });
        if (applied.length) {
          evaluate(next);
          const keys = steps.filter((s) => s.kind === "ask" && applied.includes(s.key)).map((s) => s.key);
          setDone((prev) => [...new Set([...prev, ...keys])]);
          setOrder((prev) => [...prev, ...keys.filter((k) => !prev.includes(k))]);
          setAdvancing(true);
        }
      } catch {
        setError("The request could not be read. Answer the questions instead.");
      }
    });
  }

  function generate() {
    startGenerate(async () => {
      try {
        const res = await createDraft(template.id, client.id, current.current, undefined, estimateInput.current);
        if (res.error !== undefined) setError(res.error);
        else router.push(`/drafts/${res.seq}`);
      } catch {
        setError("The draft could not be generated. Check the drafts list before trying again.");
      }
    });
  }

  function changeEstimate(next: EstimateInput) {
    estimateInput.current = next;
    evaluate(current.current, next);
  }

  function turn(step: Step, live: boolean) {
    const fs = step.names.map((n) => fields.get(n)).filter((f): f is DraftField => !!f);
    const open = editing === step.key || (live && opened.includes(step.key));
    if (step.kind === "estimate") {
      const est = evaluation.estimate;
      if (!est) return null;
      return (
        <Assistant id="turn-estimate">
          <p className="font-medium text-strong">
            Now the work breakdown: who does each part, where, and for how many hours. It starts from the
            template&apos;s usual effort{evaluation.fields.some((f) => f.name === "audit_days") ? ", scaled to the audit days" : ""}.
            Change it to fit this job.
          </p>
          {(live || open) && (
            <>
              <EstimatePanel estimate={est} onChange={changeEstimate} busy={checking}
                download={{ template: template.id, client: client.id, inputs }} />
              <Actions>
                <button type="button" className={primary} disabled={checking || est.issues.length > 0} onClick={() => settle(step)}>
                  {open ? "Done" : "Use this breakdown"}
                </button>
              </Actions>
            </>
          )}
        </Assistant>
      );
    }
    if (step.kind !== "ask") {
      return (
        <Assistant id={`turn-${step.key}`}>
          <p className="font-medium text-strong">
            {step.kind === "client" ? `This is what the client register holds for ${client.short_name}.` : "This is what the template's rules work out from your answers."}
            {live && !open ? (step.kind === "client" ? " Is it right?" : " Does it look right?") : ""}
          </p>
          {open ? (
            <>
              <div className="flex flex-col divide-y divide-line-soft rounded-lg border border-line-soft px-3">
                {fs.map((f) => <FieldRow key={f.name} f={f} input={inputs[f.name]} set={set} type={type} />)}
              </div>
              <Actions>
                <button type="button" className={primary} disabled={checking || fs.some((f) => f.issue && !f.optional)} onClick={() => settle(step)}>Done</button>
              </Actions>
            </>
          ) : (
            <>
              <dl className="grid gap-x-4 gap-y-1 text-sm sm:grid-cols-[minmax(0,12rem)_minmax(0,1fr)]">
                {fs.map((f) => (
                  <div key={f.name} className="contents">
                    <dt className="text-muted">{f.label}</dt>
                    <dd className="text-strong">{shown(f) || <span className="text-faint">{f.optional ? "None" : "Not set"}</span>}</dd>
                  </div>
                ))}
              </dl>
              {live && (
                <Actions>
                  <button type="button" className={primary} disabled={checking || fs.some((f) => f.issue && !f.optional)} onClick={() => settle(step)}>
                    Confirmed
                  </button>
                  <button type="button" className={secondary} onClick={() => setOpened((p) => [...p, step.key])}>Change something</button>
                </Actions>
              )}
              {live && fs.some((f) => f.issue && !f.optional) && (
                <p className="text-sm text-fail-text">{fs.filter((f) => f.issue && !f.optional).map((f) => `${f.label}: ${f.issue}`).join(" ")}</p>
              )}
            </>
          )}
        </Assistant>
      );
    }
    const f = fs[0];
    if (!f) return null;
    const raw = String((inputs[f.name]?.value === undefined ? f.value : inputs[f.name].value) ?? "");
    const typed = inputs[f.name]?.value !== undefined;
    const issue = f.issue === "Missing." && !typed ? undefined : f.issue;
    return (
      <Assistant id={`turn-${step.key}`}>
        <label htmlFor={`chat-${f.name}`} className="font-medium text-strong">
          {f.ask ?? f.label}{f.optional && <span className="font-normal text-muted"> (optional)</span>}
        </label>
        {(live || open) && (
          <>
            {f.hint && <p className="text-sm text-muted">{f.hint}</p>}
            <Input id={`chat-${f.name}`} f={f} raw={raw} issue={issue} invalid={!!issue && (f.value !== null || typed)}
              onChange={(value) => type(f.name, value)} />
            {issue && <p className="text-sm font-medium text-fail-text">{issue}</p>}
            {f.rule && <p className="text-xs text-faint">{f.rule}</p>}
            <Actions>
              <button type="button" className={primary} disabled={checking || f.value === null || !!f.issue} onClick={() => settle(step)}>
                {open ? "Done" : "Continue"}
              </button>
              {f.optional && f.value === null && !open && <button type="button" className={secondary} onClick={() => settle(step)}>Skip</button>}
            </Actions>
          </>
        )}
      </Assistant>
    );
  }

  const started = order.length > 0 || brief.summary !== null;
  return (
    <div className="grid items-start gap-6 xl:grid-cols-[minmax(0,0.9fr)_minmax(0,1.1fr)]">
      <section aria-label="Questions" className="flex min-w-0 flex-col gap-3">
        {opening}
        {!started && (
        <Assistant>
          <p className="font-semibold text-strong">Start from the client&apos;s request, or answer the questions.</p>
          {brief.open ? (
            <div className="flex flex-col gap-2">
              <label htmlFor="chat-brief" className="text-sm font-semibold text-strong">The client&apos;s request</label>
              <textarea id="chat-brief" rows={4} maxLength={2000} value={brief.text} disabled={reading}
                onChange={(e) => setBrief({ ...brief, text: e.target.value })}
                placeholder={template.id === "audit-sow"
                  ? `e.g. ${client.short_name} requests an onsite audit of its Bluefield site on 3 to 4 March, reference PO-1182…`
                  : `e.g. ${client.short_name} wants help closing the gaps from its March inspection, starting mid-February, fixed price…`}
                className="w-full rounded-lg border border-line-strong bg-card px-3 py-2 text-base text-strong placeholder:text-faint focus:border-brand" />
              <Actions>
                <button type="button" className={primary} disabled={reading || brief.text.trim().length < 10} onClick={read}>
                  {reading ? "Reading…" : "Read the request"}
                </button>
                <button type="button" className={secondary} disabled={reading} onClick={() => setBrief({ ...brief, open: false })}>Answer the questions instead</button>
              </Actions>
              <p className="text-xs text-muted">AI fills the fields from the request. You confirm each one.</p>
            </div>
          ) : (
            <Actions>
              <button type="button" className={secondary} onClick={() => setBrief({ ...brief, open: true })}>Paste the client&apos;s request</button>
              <span className="text-xs text-muted">or answer the questions below</span>
            </Actions>
          )}
        </Assistant>
        )}
        {brief.summary && (
          <>
            <User>{brief.text.length > 220 ? `${brief.text.slice(0, 220)}…` : brief.text}</User>
            <Assistant><p className="text-sm">{brief.summary}</p></Assistant>
          </>
        )}
        {history.map((step) => {
          const f = fields.get(step.names[0]);
          return (
            <div key={step.key} className="flex flex-col gap-2">
              {turn(step, false)}
              {editing !== step.key && (
                step.kind === "estimate" && evaluation.estimate
                  ? <User onChange={() => setEditing(step.key)}>{estimateLine(evaluation.estimate)}</User>
                  : step.kind === "ask"
                  ? <User onChange={() => setEditing(step.key)}>{!f || f.value === null ? "Skipped" : shown(f)}{inputs[step.key]?.source === "brief" ? "\n(from the request)" : ""}</User>
                  : <User onChange={() => setEditing(step.key)}>Confirmed</User>
              )}
            </div>
          );
        })}
        {advancing || reading ? <Typing text={reading ? "Reading the request" : "Checking the draft"} /> : next ? <div key={next.key}>{turn(next, true)}</div> : (
          <Assistant id="turn-finish">
            {evaluation.ready ? (
              <>
                <p className="font-medium text-strong">Every field is complete.</p>
                <Actions>
                  <button type="button" className={primary} disabled={generating || checking} onClick={generate}>
                    {generating ? "Generating…" : "Generate Word draft"}
                  </button>
                </Actions>
              </>
            ) : (
              <>
                <p className="font-medium text-strong">These stop the draft:</p>
                <ul className="list-disc space-y-1 pl-5 text-sm">
                  {evaluation.issues.map((i) => <li key={i.field}><span className="font-semibold text-strong">{i.label}</span>: {i.issue}</li>)}
                </ul>
              </>
            )}
          </Assistant>
        )}
        {error && <p role="alert" className="rounded-lg bg-fail-bg px-3 py-2 text-sm text-fail-text">{error}</p>}
        <p id="sow-chat-end" className="text-xs text-muted">
          Prefer a form? <Link href={`/drafts/new?template=${template.id}&client=${client.id}`} className="font-semibold text-brand-text hover:underline">Open the full form</Link> (starts again).
        </p>
      </section>

      <aside aria-label="Word preview" className="min-w-0 rounded-card border border-line-soft bg-sunken/50 p-3 sm:p-4 xl:sticky xl:top-4 xl:max-h-[calc(100dvh-2rem)] xl:overflow-y-auto">
        <p className="mb-2 flex items-center justify-between text-xs text-muted">
          <span className="font-semibold text-strong">Word preview</span>
          <span aria-live="polite">{checking ? "Checking…" : evaluation.ready ? "Ready to generate" : `${evaluation.issues.length} to complete`}</span>
        </p>
        <DraftPreview blocks={evaluation.preview} stamp="PREVIEW · UNSUBMITTED" />
        <p className="mt-3 text-xs text-muted">{evaluation.template.notice}</p>
      </aside>
    </div>
  );
}
