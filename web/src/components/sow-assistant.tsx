"use client";

import { ArrowUp, Check, FileText, Paperclip, Sparkles, Table2, X } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState, useTransition } from "react";

import { assistantTurn, createDraft, evaluateDraft } from "@/app/actions";
import { primary, Typing } from "@/components/draft-chat-ui";
import { FieldRow, type Setter, type Typer } from "@/components/draft-editor";
import { DraftPreview } from "@/components/draft-preview";
import { EstimatePanel } from "@/components/estimate-editor";
import type { AssistantDoc, DraftEvaluation, DraftInputs, Estimate, EstimateInput } from "@/lib/api";

// The statement of work as a conversation with the assistant. The consultant says what the client asked
// (and attaches their files); the assistant proposes the whole statement of work at once: template, fields
// and a work breakdown with suggested hours. The consultant then changes it by chatting ("drop the training",
// "add a second auditor") or by editing the breakdown and the details directly. The engine prices every line
// from PQP's rates and checks everything; the assistant never sets a rate or a price.

type Msg = {
  role: "consultant" | "assistant";
  text: string;
  files?: string[];
  changes?: string[];
  questions?: string[];
  dropped?: string[];
  plan?: boolean;            // this answer changed the breakdown: show the plan card under it
};
type Tab = "document" | "breakdown" | "details";

const money = (n: number, cur: string) => `${cur === "USD" ? "$" : `${cur} `}${Math.round(n).toLocaleString("en-US")}`;
const days = (d: number) => (Math.round(d * 2) / 2).toLocaleString("en-US");

function confirmLines(input: EstimateInput, ids: string[] | null): EstimateInput {
  return { ...input, buckets: input.buckets.map((b) => ({ ...b, lines: b.lines.map((l) => (
    ids === null || ids.includes(l.id) ? { ...l, suggested: false } : l)) })) };
}

export function SowAssistant({ template, client, templates, opening }: {
  template: { id: string; title: string };
  client: { id: string; name: string; short_name: string };
  templates: { id: string; title: string }[];
  opening: React.ReactNode;
}) {
  const [templateId, setTemplateId] = useState(template.id);
  const [inputs, setInputs] = useState<DraftInputs>({});
  const [estimate, setEstimate] = useState<EstimateInput | null>(null);
  const [evaluation, setEvaluation] = useState<DraftEvaluation | null>(null);
  const [messages, setMessages] = useState<Msg[]>([]);
  const [text, setText] = useState("");
  const [docs, setDocs] = useState<AssistantDoc[]>([]);       // attached, not yet sent
  const [uploading, setUploading] = useState(false);
  const [thinking, startThinking] = useTransition();
  const [checking, setChecking] = useState(false);
  const [generating, startGenerate] = useTransition();
  const [error, setError] = useState<string | null>(null);
  const [tab, setTab] = useState<Tab>("breakdown");
  const fileInput = useRef<HTMLInputElement>(null);
  const box = useRef<HTMLTextAreaElement>(null);
  const end = useRef<HTMLDivElement>(null);
  const latest = useRef(0);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const router = useRouter();
  const title = templates.find((t) => t.id === templateId)?.title ?? template.title;

  useEffect(() => () => { if (timer.current) clearTimeout(timer.current); }, []);
  useEffect(() => { end.current?.scrollIntoView({ block: "nearest", behavior: "smooth" }); }, [messages.length, thinking]);

  async function attach(files: FileList | null) {
    if (!files?.length) return;
    setUploading(true);
    setError(null);
    try {
      const form = new FormData();
      Array.from(files).slice(0, 5).forEach((f) => form.append("file", f));
      const res = await fetch("/drafts/files", { method: "POST", body: form });
      const data = await res.json();
      if (!res.ok) setError(data.error ?? "The files could not be read.");
      else setDocs((prev) => [...prev, ...data.files].slice(0, 5));
    } catch {
      setError("The files could not be read. Try again.");
    } finally {
      setUploading(false);
      if (fileInput.current) fileInput.current.value = "";
    }
  }

  function send(override?: string) {
    const message = (override ?? text).trim();
    if ((!message && !docs.length) || thinking) return;
    const sent: Msg = { role: "consultant", text: message || "(see the attached files)", files: docs.map((d) => d.name) };
    const history = messages.map((m) => ({ role: m.role, text: m.text }));
    setMessages((prev) => [...prev, sent]);
    setText("");
    const attached = docs;
    setDocs([]);
    setError(null);
    startThinking(async () => {
      try {
        const res = await assistantTurn({ template: templateId, client: client.id, message, documents: attached, history, inputs, estimate });
        if (res.error !== undefined) {
          setMessages((prev) => [...prev, { role: "assistant", text: res.error }]);
          return;
        }
        const t = res.turn;
        const first = estimate === null;
        setTemplateId(t.template);
        setInputs(t.inputs);
        setEstimate(t.evaluation.estimate?.input ?? null);
        setEvaluation(t.evaluation);
        setMessages((prev) => [...prev, { role: "assistant", text: t.reply, changes: t.changes, questions: t.questions,
          dropped: t.dropped, plan: first || t.changes.length > 0 }]);
      } catch {
        setMessages((prev) => [...prev, { role: "assistant", text: "Something went wrong. Try again, or edit the breakdown yourself." }]);
      }
    });
  }

  // edits made by hand (fields or breakdown): the engine checks and prices them, no assistant involved
  function recheck(nextInputs: DraftInputs, nextEstimate: EstimateInput | null) {
    setInputs(nextInputs);
    setEstimate(nextEstimate);
    setChecking(true);
    const request = ++latest.current;
    if (timer.current) clearTimeout(timer.current);
    timer.current = setTimeout(async () => {
      try {
        const res = await evaluateDraft(templateId, client.id, nextInputs, undefined, nextEstimate);
        if (request !== latest.current) return;
        if (res.error !== undefined) setError(res.error);
        else setEvaluation(res.evaluation);
      } finally {
        if (request === latest.current) setChecking(false);
      }
    }, 250);
  }
  const set: Setter = (name, change) => {
    const next = { ...inputs };
    if (change === null) delete next[name];
    else next[name] = { ...next[name], ...change };
    recheck(next, estimate);
  };
  const type: Typer = (name, value) => set(name, { value, source: undefined, dismissed: undefined });
  const confirm = (ids: string[] | null) => estimate && recheck(inputs, confirmLines(estimate, ids));

  function generate() {
    startGenerate(async () => {
      const res = await createDraft(templateId, client.id, inputs, undefined, estimate);
      if (res.error !== undefined) setError(res.error);
      else router.push(`/drafts/${res.seq}`);
    });
  }

  const est = evaluation?.estimate ?? null;
  const blocking = evaluation?.issues ?? [];
  const toConfirm = est?.to_confirm.length ?? 0;
  const started = messages.length > 0;
  const lastPlan = messages.map((m, i) => (m.plan ? i : -1)).filter((i) => i >= 0).at(-1);
  const suggestions = !est ? [] : [
    ...(toConfirm ? ["The hours look right, confirm them"] : []),
    est.pricing === "tm" ? "Make it a fixed price" : "Make it time and materials",
    "Add a mock inspection as an optional extra",
    "What did you assume?",
  ];

  return (
    <div className="grid items-start gap-6 xl:grid-cols-[minmax(0,0.8fr)_minmax(0,1.2fr)]">
      <section aria-label="Conversation" className="flex min-w-0 flex-col gap-4">
        {opening}
        <Bubble>
          <p className="font-semibold text-strong">What does {client.short_name} need?</p>
          <p className="text-sm text-muted">
            Paste their email or your meeting notes, or attach their request. I&apos;ll draft the whole statement of work in
            one go: the stages, the work and deliverables, who does what and suggested hours. Then tell me what to change.
          </p>
        </Bubble>
        {messages.map((m, i) => m.role === "consultant" ? (
          <div key={i} className="ml-auto max-w-[36rem] rounded-2xl rounded-br-md border border-line bg-card px-4 py-2.5 text-[15px] text-strong shadow-card">
            <p className="whitespace-pre-line">{m.text.length > 700 ? `${m.text.slice(0, 700)}…` : m.text}</p>
            {m.files && m.files.length > 0 && (
              <p className="mt-2 flex flex-wrap gap-1.5 text-xs">{m.files.map((f) => (
                <span key={f} className="inline-flex items-center gap-1 rounded-full bg-sunken px-2 py-0.5 text-muted"><FileText className="size-3" />{f}</span>
              ))}</p>
            )}
          </div>
        ) : (
          <Bubble key={i} assistant>
            <p>{m.text}</p>
            {m.changes && m.changes.length > 0 && (
              <ul className="space-y-0.5 text-sm text-muted">{m.changes.map((c, j) => (
                <li key={j} className="flex items-start gap-1.5"><Check aria-hidden="true" className="mt-0.5 size-3.5 shrink-0 text-ok" />{c}</li>
              ))}</ul>
            )}
            {i === lastPlan && est && <PlanCard est={est} onReview={() => setTab("breakdown")} />}
            {m.questions && m.questions.length > 0 && (
              <div className="rounded-lg border border-line bg-page px-3 py-2 text-sm">
                <p className="font-semibold text-strong">To size it properly I need to know:</p>
                <ul className="mt-0.5 list-disc space-y-0.5 pl-5">{m.questions.map((q, j) => <li key={j}>{q}</li>)}</ul>
              </div>
            )}
            {m.dropped && m.dropped.length > 0 && (
              <p className="text-xs text-muted">Left out because your words do not say it: {m.dropped.join(", ")}.</p>
            )}
          </Bubble>
        ))}
        {thinking && <Typing text={estimate ? "Making the changes" : "Drafting the statement of work (about 10 seconds)"} />}
        <div ref={end} />

        <div className="sticky bottom-3 flex flex-col gap-2">
          {suggestions.length > 0 && !thinking && (
            <div className="flex flex-wrap gap-1.5">
              {suggestions.map((s) => (
                <button key={s} type="button" onClick={() => send(s)}
                  className="rounded-full border border-line-control bg-card px-3 py-1 text-xs font-medium text-strong hover:bg-page">{s}</button>
              ))}
            </div>
          )}
          <form className="rounded-2xl border border-line-strong bg-card p-2 shadow-lift focus-within:border-brand"
            onSubmit={(e) => { e.preventDefault(); send(); }}>
            {docs.length > 0 && (
              <ul className="flex flex-wrap gap-1.5 px-1 pb-2">
                {docs.map((d) => (
                  <li key={d.name} className="inline-flex items-center gap-1 rounded-full bg-sunken px-2.5 py-1 text-xs text-strong">
                    <FileText aria-hidden="true" className="size-3.5" /> {d.name}
                    <button type="button" aria-label={`Remove ${d.name}`} onClick={() => setDocs(docs.filter((x) => x !== d))}><X className="size-3.5" /></button>
                  </li>
                ))}
              </ul>
            )}
            <div className="flex items-end gap-2">
              <input ref={fileInput} type="file" multiple accept=".pdf,.docx,.txt,.md,.eml" className="sr-only" id="sow-files"
                onChange={(e) => attach(e.target.files)} />
              <label htmlFor="sow-files" title="Attach the client's request (PDF, Word or text)"
                className={`inline-flex size-10 shrink-0 cursor-pointer items-center justify-center rounded-xl text-muted hover:bg-sunken hover:text-strong ${uploading ? "pointer-events-none animate-pulse" : ""}`}>
                <Paperclip aria-hidden="true" className="size-5" /><span className="sr-only">Attach files</span>
              </label>
              <label htmlFor="sow-message" className="sr-only">Message to the assistant</label>
              <textarea id="sow-message" ref={box} rows={started ? 1 : 4} maxLength={8000} value={text} disabled={thinking}
                onChange={(e) => { setText(e.target.value); e.target.style.height = "auto"; e.target.style.height = `${Math.min(e.target.scrollHeight, 240)}px`; }}
                onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(); } }}
                placeholder={started ? "Tell me what to change…" : `Paste ${client.short_name}'s email or your call notes…`}
                className="max-h-60 min-h-10 flex-1 resize-none bg-transparent px-1 py-2 text-[15px] text-strong placeholder:text-faint focus:outline-none" />
              <button type="submit" aria-label={estimate ? "Send" : "Draft the statement of work"} disabled={thinking || uploading || (!text.trim() && !docs.length)}
                className="inline-flex size-10 shrink-0 items-center justify-center rounded-full action-primary">
                <ArrowUp aria-hidden="true" className="size-5" />
              </button>
            </div>
          </form>
          <p className="px-2 text-xs text-faint">Enter to send, Shift+Enter for a new line. What you send, files included, is read by AI.</p>
        </div>
        {error && <p role="alert" className="rounded-lg bg-fail-bg px-3 py-2 text-sm text-fail-text">{error}</p>}
      </section>

      <aside aria-label="Statement of work" className="min-w-0 rounded-card border border-line-soft bg-sunken/50 p-3 sm:p-4 xl:sticky xl:top-4 xl:max-h-[calc(100dvh-2rem)] xl:overflow-y-auto">
        {!evaluation ? (
          <div className="flex min-h-80 flex-col items-center justify-center gap-2 rounded-card border border-dashed border-line bg-card p-8 text-center">
            <Table2 aria-hidden="true" className="size-8 text-faint" />
            <p className="font-semibold text-strong">The statement of work appears here</p>
            <p className="max-w-sm text-sm text-muted">Its stages and work, the Word document and its details, updated as we talk.</p>
          </div>
        ) : (
          <div className="flex flex-col gap-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div role="tablist" aria-label="Statement of work views" className="inline-flex rounded-lg bg-card p-1">
                {([["breakdown", "Work and fees"], ["document", "Document"], ["details", "Details"]] as const).map(([id, label]) => (
                  <button key={id} type="button" role="tab" aria-selected={tab === id} onClick={() => setTab(id)}
                    className={`h-8 rounded-md px-3 text-sm ${tab === id ? "bg-nav font-semibold text-nav-text" : "font-medium text-muted hover:text-strong"}`}>
                    {label}
                    {id === "breakdown" && toConfirm > 0 && <span className="ml-1.5 rounded-full bg-accent-soft px-1.5 text-xs text-accent">{toConfirm}</span>}
                    {id === "details" && blocking.some((x) => x.field !== "total_fee") && (
                      <span className="ml-1.5 rounded-full bg-fail-bg px-1.5 text-xs text-fail-text">{blocking.filter((x) => x.field !== "total_fee").length}</span>
                    )}
                  </button>
                ))}
              </div>
              <span className="text-xs text-muted" aria-live="polite">{checking ? "Checking…" : title}</span>
            </div>

            {tab === "breakdown" && est && (
              <>
                <EstimatePanel estimate={est} busy={checking || thinking} onChange={(next) => recheck(inputs, next)}
                  download={{ template: templateId, client: client.id, inputs }}
                  onImported={(changes) => setMessages((prev) => [...prev, { role: "assistant", plan: true, changes,
                    text: "I read your workbook back. Prices are recalculated from PQP's rates." }])} />
                <Outline est={est} onConfirm={confirm} />
              </>
            )}
            {tab === "document" && <DraftPreview blocks={evaluation.preview} stamp="PREVIEW · UNSUBMITTED" onPick={() => setTab("details")} />}
            {tab === "details" && (
              <div className="flex flex-col divide-y divide-line-soft rounded-card border border-line bg-card px-4">
                {evaluation.fields.filter((f) => f.applies && f.source !== "fixed" && f.name !== "sow_number").map((f) => (
                  <FieldRow key={f.name} f={f} input={inputs[f.name]} set={set} type={type} />
                ))}
              </div>
            )}

            <div className="sticky bottom-0 flex flex-wrap items-center justify-between gap-3 rounded-card border border-line bg-card px-4 py-3 shadow-card">
              <p className={`text-sm ${evaluation.ready ? "font-semibold text-ok-text" : "text-muted"}`} role="status">
                {evaluation.ready ? "Ready to generate."
                  : toConfirm ? `Confirm the suggested hours on ${toConfirm} line${toConfirm === 1 ? "" : "s"} first.`
                  : `To finish: ${blocking.slice(0, 2).map((i) => i.label).join(", ")}${blocking.length > 2 ? ` and ${blocking.length - 2} more` : ""}.`}
              </p>
              <button type="button" className={primary} disabled={!evaluation.ready || generating || checking || thinking} onClick={generate}>
                {generating ? "Generating…" : "Generate Word draft"}
              </button>
            </div>
            <p className="text-xs text-muted">{evaluation.template.notice}</p>
          </div>
        )}
      </aside>
    </div>
  );
}

function Bubble({ children, assistant = false }: { children: React.ReactNode; assistant?: boolean }) {
  return (
    <div className="flex max-w-[44rem] gap-3 motion-safe:animate-fade-in">
      <span aria-hidden="true" className="mt-1 inline-flex size-7 shrink-0 items-center justify-center rounded-full bg-nav text-nav-text">
        <Sparkles className="size-3.5" />
      </span>
      <div className={`flex min-w-0 flex-1 flex-col gap-2.5 text-[15px] text-body ${assistant ? "" : "rounded-card border border-line bg-card px-4 py-3"}`}>
        {children}
      </div>
    </div>
  );
}

// The plan at a glance, under the answer that made it: stages with days and fees, the total and the margin.
function PlanCard({ est, onReview }: { est: Estimate; onReview: () => void }) {
  const t = est.totals;
  const cur = est.currency;
  const stages = est.buckets.filter((b) => b.lines.some((l) => l.active && !l.optional));
  return (
    <div className="overflow-hidden rounded-card border border-line bg-card">
      <ol className="divide-y divide-line-soft">
        {stages.map((b, n) => (
          <li key={b.id} className="flex items-baseline gap-3 px-3 py-2 text-sm">
            <span className="w-5 shrink-0 text-xs font-semibold text-faint">{n + 1}</span>
            <span className="min-w-0 flex-1">
              <span className="font-semibold text-strong">{b.name}</span>
              <span className="block truncate text-xs text-muted">{b.lines.filter((l) => l.active && !l.optional).map((l) => l.name).join(" · ")}</span>
            </span>
            <span className="shrink-0 tabular-nums text-muted">{days(b.days)} d</span>
            <span className="w-20 shrink-0 text-right font-medium tabular-nums text-strong">{money(b.price, cur)}</span>
          </li>
        ))}
      </ol>
      <div className="flex flex-wrap items-center justify-between gap-2 border-t border-line bg-page px-3 py-2 text-sm">
        <span className="font-semibold text-strong">{money(t.price, cur)} · {days(t.days)} days</span>
        <span className={est.below_minimum ? "text-fail-text" : "text-ok-text"}>Margin {(t.margin_pct * 100).toFixed(0)}%</span>
        {est.to_confirm.length > 0 && (
          <button type="button" onClick={onReview} className="text-xs font-semibold text-brand-text hover:underline">
            Review {est.to_confirm.length} suggested hours
          </button>
        )}
      </div>
    </div>
  );
}

// Every stage and its work, readable at a glance: what each line is, its hours, and whether they are confirmed.
function Outline({ est, onConfirm }: { est: Estimate; onConfirm: (ids: string[] | null) => void }) {
  const cur = est.currency;
  const roles = new Map(est.roles.map((r) => [r.code, r.name]));
  return (
    <div className="flex flex-col gap-3">
      {est.buckets.map((b) => (
        <section key={b.id} className="overflow-hidden rounded-card border border-line bg-card">
          <header className="flex items-baseline justify-between gap-3 border-b border-line bg-page px-4 py-2">
            <h3 className="text-[15px] font-semibold text-ink">{b.name}</h3>
            <p className="shrink-0 text-sm tabular-nums text-muted">{days(b.days)} days · <span className="font-semibold text-strong">{money(b.price, cur)}</span></p>
          </header>
          <ul className="divide-y divide-line-soft">
            {b.lines.map((l) => (
              <li key={l.id} className={`flex flex-col gap-1 px-4 py-2.5 text-sm ${l.active ? "" : "opacity-50"}`}>
                <div className="flex items-baseline justify-between gap-3">
                  <p className="min-w-0 font-medium text-strong">
                    {l.name}
                    {l.qty !== 1 && <span className="font-normal text-muted"> · {l.qty} {l.unit || "units"}</span>}
                    {l.optional && <span className="ml-1.5 rounded-full bg-sunken px-1.5 text-xs font-normal text-muted">optional</span>}
                  </p>
                  <p className="shrink-0 tabular-nums text-muted">{l.hours.toLocaleString("en-US")} h · {money(l.price, cur)}</p>
                </div>
                <p className="text-xs text-muted">
                  {l.deliverable || <span className="text-fail-text">No deliverable yet</span>}
                  {Object.keys(l.effort).length > 0 && <> · {Object.entries(l.effort).map(([c, h]) => `${roles.get(c) ?? c} ${h} h${l.qty !== 1 ? ` per ${l.unit || "unit"}` : ""}`).join(", ")}</>}
                </p>
                {l.suggested && (
                  <p className="flex flex-wrap items-center gap-2 text-xs text-accent">
                    <Sparkles aria-hidden="true" className="size-3" />
                    <span className="flex-1">Suggested: {l.basis || "rule of thumb"}</span>
                    <button type="button" onClick={() => onConfirm([l.id])}
                      className="inline-flex items-center gap-1 rounded-full border border-line-control bg-card px-2 py-0.5 font-semibold text-strong hover:bg-page">
                      <Check aria-hidden="true" className="size-3" /> Confirm
                    </button>
                  </p>
                )}
              </li>
            ))}
            {b.pm.hours > 0 && (
              <li className="flex justify-between gap-3 px-4 py-2 text-xs text-muted">
                <span>Project management ({Math.round(est.input.pm_share * 100)}% of the hours)</span>
                <span className="tabular-nums">{b.pm.hours} h · {money(b.pm.price, cur)}</span>
              </li>
            )}
          </ul>
        </section>
      ))}
    </div>
  );
}
