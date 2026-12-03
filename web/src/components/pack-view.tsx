"use client";

import {
  Calendar, Check, CircleHelp, Download, FileText, Fingerprint, Globe, Hash, History, Layers, Lock, MapPin, MessageSquare,
  MessageSquarePlus, RotateCcw, Scale, Trash2, Upload, X, type LucideIcon,
} from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useId, useRef, useState, useTransition } from "react";

import { addFeedback, deleteReference, setFeedbackStatus, workedExample, type Example } from "@/app/library-actions";
import { DraftPreview } from "@/components/draft-preview";
import { btn, Chip, field, IconTile, initials, panel, when } from "@/components/library-ui";
import { SopPreview } from "@/components/sop-preview";
import { REGION_SHORT, type LibraryPack, type PackFeedback } from "@/lib/library";

// One knowledge pack, as an SME reviews it: the template read as a document (or a worked example per
// region), the questions it asks and the requirements it cites, with comments on any item, reference
// templates and the pack's details alongside. Every action is recorded in the audit log by the API.

type Tab = "document" | "questions" | "requirements" | "comments" | "details";
type Target = { kind: string; id: string; label: string };

const WHOLE: Target = { kind: "pack", id: "whole", label: "The whole pack" };
const LEGACY_TAB: Record<string, Tab> = { template: "document", example: "document", references: "details", feedback: "comments" };
const FEEDBACK_TEXT: Record<PackFeedback["status"], string> = { open: "Open", accepted: "Accepted", not_accepted: "Not accepted", resolved: "Resolved" };
const FEEDBACK_CHIP: Record<PackFeedback["status"], string> = {
  open: "bg-wait-bg text-wait-text", accepted: "bg-ok-bg text-ok-text", not_accepted: "bg-fail-bg text-fail-text", resolved: "bg-ok-bg text-ok-text",
};

// Template wording with its fill-ins ({{client}}, {{audit_start|date}}) shown as tags.
function Fill({ text }: { text: string }) {
  return text.split(/(\{\{[^}]+\}\})/g).map((part, i) => {
    const m = /^\{\{\s*([^}|]+?)\s*(?:\|[^}]*)?\}\}$/.exec(part);
    return m
      ? <span key={i} className="mx-px inline-block rounded bg-brand-soft px-1 font-medium text-brand-text">{m[1]}</span>
      : <span key={i}>{part}</span>;
  });
}

function parse<T>(text: string): T | null {
  try { return JSON.parse(text) as T; } catch { return null; }
}

// One block of a statement-of-work template, laid out as it prints.
function BodyBlock({ kind, text }: { kind: string; text: string }) {
  if (kind === "h1") return <h2><Fill text={text} /></h2>;
  if (kind === "h2") return <h3 className="pt-2"><Fill text={text} /></h3>;
  if (kind === "h3") return <h4 className="text-strong"><Fill text={text} /></h4>;
  if (kind === "center") return <p className="text-center text-sm text-muted"><Fill text={text} /></p>;
  if (kind === "table") {
    const t = parse<{ header: string[]; rows: string[][] }>(text);
    if (t) {
      return (
        <div className="overflow-x-auto rounded-lg border border-line-soft">
          <table className="w-full border-collapse text-left text-sm">
            <thead className="bg-page"><tr>{t.header.map((h, i) => <th key={i} scope="col" className="border-b border-line-soft px-3 py-2 text-xs font-semibold text-ink-2"><Fill text={h} /></th>)}</tr></thead>
            <tbody className="divide-y divide-line-soft">{t.rows.map((r, i) => <tr key={i}>{r.map((c, j) => <td key={j} className="px-3 py-2 align-top"><Fill text={c} /></td>)}</tr>)}</tbody>
          </table>
        </div>
      );
    }
  }
  if (kind === "bullets") {
    const items = parse<string[]>(text);
    if (items) return <ul className="list-disc pl-5">{items.map((b, i) => <li key={i}><Fill text={b} /></li>)}</ul>;
  }
  if (kind === "signatures") {
    const parties = parse<{ party: string; name: string; title: string }[]>(text);
    if (parties) {
      return (
        <div className="grid gap-4 sm:grid-cols-2">
          {parties.map((s, i) => (
            <div key={i} className="flex flex-col gap-1 rounded-lg border border-line-soft p-4 text-sm">
              <p className="font-semibold text-strong"><Fill text={s.party} /></p>
              <p className="mt-6 border-t border-line pt-1 text-xs text-faint">Signature and date</p>
              <p><Fill text={s.name} />, <Fill text={s.title} /></p>
            </div>
          ))}
        </div>
      );
    }
  }
  return <p className="whitespace-pre-line"><Fill text={text} /></p>;
}

function Regions({ regions }: { regions: string[] | null }) {
  if (!regions) return null;
  return (
    <Chip className="bg-accent-soft text-muted">
      <MapPin aria-hidden="true" className="size-3" />{regions.map((r) => REGION_SHORT[r] ?? r).join(", ")} only
    </Chip>
  );
}

export function PackView({ pack, initialTab, notice }: { pack: LibraryPack; initialTab?: string; notice?: { error?: string; ok?: string } }) {
  const [tab, setTab] = useState<Tab>(LEGACY_TAB[initialTab ?? ""] ?? (["document", "questions", "requirements", "comments", "details"].includes(initialTab ?? "") ? initialTab as Tab : "document"));
  const [target, setTarget] = useState<Target>(WHOLE);
  const composer = useRef<HTMLTextAreaElement>(null);
  const base = useId();
  const open = pack.feedback.filter((f) => f.status === "open");
  const openOn = (kind: string, id: string) => open.filter((f) => f.item_kind === kind && f.item_id === id).length;
  const comment = (t: Target) => { setTarget(t); composer.current?.focus(); };
  const Comment = ({ kind, id, label, reveal = false }: Target & { reveal?: boolean }) => pack.can_act ? (
    <button type="button" onClick={() => comment({ kind, id, label })} aria-label={`Comment on ${label}`} title="Comment on this"
      className={`inline-flex h-7 shrink-0 items-center gap-1 rounded-full bg-card px-2.5 text-xs font-semibold text-brand-text ring-1 ring-inset ring-brand/30 hover:bg-brand-soft ${reveal ? "lg:absolute lg:right-2 lg:top-2 lg:opacity-0 lg:shadow-card lg:focus-visible:opacity-100 lg:group-hover:opacity-100" : ""}`}>
      <MessageSquarePlus aria-hidden="true" className="size-3.5" /> Comment
    </button>
  ) : null;

  const asks = pack.kind === "sop" || pack.kind === "tpl";   // the audit pack and training topics ask no questions
  const tabs: [Tab, string, LucideIcon, number | null][] = [
    ["document", "Document", FileText, null],
    ...(asks ? [["questions", "Questions", CircleHelp, pack.questions.length] as [Tab, string, LucideIcon, number]] : []),
    ["requirements", "Requirements", Scale, pack.requirements.length],
    ["comments", "Comments", MessageSquare, open.length],
    ["details", "References and details", Layers, null],
  ];

  return (
    <div className="flex flex-col gap-6">
      {notice?.error && <p role="alert" className="rounded-lg bg-fail-bg px-4 py-3 text-sm text-fail-text">{notice.error}</p>}
      {notice?.ok && <p role="status" className="rounded-lg bg-ok-bg px-4 py-3 text-sm text-ok-text">{notice.ok}</p>}

      <div className="flex flex-wrap items-end gap-x-6 border-b border-line">
        <div role="tablist" aria-label="Pack views" className="flex flex-wrap gap-x-6">
          {tabs.map(([id, label, Icon, n]) => (
            <button key={id} id={`${base}-${id}`} type="button" role="tab" aria-selected={tab === id} aria-controls={`${base}-panel`} onClick={() => setTab(id)}
              className={`-mb-px inline-flex h-11 items-center gap-2 border-b-2 px-0.5 text-sm ${tab === id ? "border-brand font-semibold text-brand-text" : "border-transparent font-medium text-muted hover:text-strong"}`}>
              <Icon aria-hidden="true" className="size-[18px]" strokeWidth={1.75} />
              {label}
              {n !== null && (
                <span className={`inline-flex h-5 items-center rounded-full px-2 text-xs ${id === "comments" && n ? "bg-wait-bg text-wait-text" : "bg-sunken text-strong"}`}>{n}</span>
              )}
            </button>
          ))}
        </div>
        <Link href={`/library/${pack.id}/history`} className="inline-flex h-11 items-center gap-2 text-sm font-medium text-brand-text hover:underline sm:ml-auto">
          <History aria-hidden="true" className="size-[18px]" strokeWidth={1.75} /> Version history
          {pack.to_update.length > 0 && <span className="inline-flex h-5 items-center rounded-full bg-wait-bg px-2 text-xs text-wait-text">{pack.to_update.length} to update</span>}
        </Link>
      </div>

      <div className={`grid items-start gap-6 ${tab !== "details" ? "lg:grid-cols-[minmax(0,1fr)_20rem]" : ""}`}>
        <div id={`${base}-panel`} role="tabpanel" aria-labelledby={`${base}-${tab}`} className="min-w-0">
          {tab === "document" && <DocumentTab pack={pack} target={target} openOn={openOn} Comment={Comment} />}
          {tab === "questions" && <QuestionsTab pack={pack} openOn={openOn} Comment={Comment} />}
          {tab === "requirements" && <RequirementsTab pack={pack} openOn={openOn} Comment={Comment} />}
          {tab === "comments" && <CommentsTab pack={pack} onNew={() => comment(WHOLE)} />}
          {tab === "details" && (
            <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_20rem]">
              <ReferencesPanel pack={pack} />
              <DetailsPanel pack={pack} />
            </div>
          )}
        </div>
        {tab !== "details" && (
          <aside aria-label="Comments" className="flex flex-col gap-4 lg:sticky lg:top-6">
            <CommentsPanel pack={pack} open={open} target={target} onClear={() => setTarget(WHOLE)} composer={composer} onAll={() => setTab("comments")} />
          </aside>
        )}
      </div>
    </div>
  );
}

type CommentButton = (props: Target & { reveal?: boolean }) => React.ReactNode;

function OpenCount({ n }: { n: number }) {
  return n ? <Chip className="bg-wait-bg text-wait-text"><MessageSquare aria-hidden="true" className="size-3" />{n} open</Chip> : null;
}

function DocumentTab({ pack, target, openOn, Comment }: {
  pack: LibraryPack; target: Target; openOn: (kind: string, id: string) => number; Comment: CommentButton;
}) {
  const [mode, setMode] = useState<"template" | "example">("template");
  const [region, setRegion] = useState(pack.regions[0]);
  const sections = pack.template.sections ?? [];
  const roles = Object.fromEntries((pack.template.roles ?? []).map((r) => [r.id, r.name]));
  const phases = pack.template.phases ?? [];
  const steps = pack.template.steps ?? [];
  const active = (kind: string, id: string) => target.kind === kind && target.id === id;
  const sectionOpen = (s: (typeof sections)[number]) => openOn("section", s.id) + s.blocks.reduce((n, b) => n + openOn("wording", b.id), 0);
  const block = (kind: string, id: string, label: string, children: React.ReactNode, meta?: React.ReactNode, commentable = true) => (
    <div className={`group relative -mx-3 flex flex-col gap-1.5 rounded-lg px-3 py-2 ${commentable && active(kind, id) ? "bg-brand-soft shadow-[inset_3px_0_0_var(--color-brand)]" : commentable ? "hover:bg-page" : ""}`}>
      <div className="flex items-start gap-3">
        <div className="min-w-0 flex-1 text-base leading-7 text-body">{children}</div>
        {commentable && <Comment kind={kind} id={id} label={label} reveal />}
      </div>
      {meta}
    </div>
  );

  return (
    <div className="flex min-w-0 flex-col gap-4">
      <div className="flex min-w-0 flex-col gap-4">
        <div className="flex flex-wrap items-center gap-3">
          <div role="group" aria-label="View" className="inline-flex gap-1 rounded-[10px] border border-line bg-card p-1">
            {([["template", "Template"], ["example", "Worked example"]] as const).map(([id, label]) => (
              <button key={id} type="button" aria-pressed={mode === id} onClick={() => setMode(id)}
                className={`h-8 rounded-md px-3 text-sm ${mode === id ? "bg-nav font-semibold text-nav-text" : "font-medium text-muted hover:text-strong"}`}>{label}</button>
            ))}
          </div>
          {mode === "template" && sections.length > 0 && (
            <label className="inline-flex items-center gap-2 text-sm text-muted">
              Jump to
              <select defaultValue="" onChange={(e) => { document.getElementById(e.target.value)?.scrollIntoView({ block: "start" }); e.target.value = ""; }}
                className="h-9 max-w-[16rem] rounded-lg border border-line-strong bg-card px-2 text-sm font-medium text-strong">
                <option value="" disabled>Section…</option>
                {sections.map((sec) => {
                  const n = sectionOpen(sec);
                  return <option key={sec.id} value={`sec-${sec.id}`}>{sec.parent ? "  " : ""}{sec.title}{n ? ` (${n} open)` : ""}</option>;
                })}
                {steps.length > 0 && <option value="sec-steps">Procedure steps</option>}
              </select>
            </label>
          )}
          {mode === "example" && (
            <p className="text-sm text-muted">
              {pack.kind === "aud" ? "Every audit document for a fictional site, from programme to CAPA form, as an auditor would use them."
                : pack.kind === "trn" ? "The deck as a trainer would present it: every slide, its speaker notes and the quiz."
                : "The template filled in for a fictional client, so you can read it as a client would."}
            </p>
          )}
          {mode === "example" && (
            <div className="flex flex-wrap items-center gap-2 sm:ml-auto">
              {pack.regions.length > 1 && (
                <label className="inline-flex h-9 items-center gap-2 rounded-lg border border-line-strong bg-card pl-3 pr-1 text-sm text-muted shadow-card">
                  <Globe aria-hidden="true" className="size-4" strokeWidth={1.75} /> Client in
                  <select value={region} onChange={(e) => setRegion(e.target.value)} className="h-7 bg-transparent pr-1 font-semibold text-strong">
                    {pack.regions.map((r) => <option key={r} value={r}>{pack.region_names[r] ?? r}</option>)}
                  </select>
                </label>
              )}
              <a href={`/library/${pack.id}/example?region=${region}`} className={btn.small}>
                <Download aria-hidden="true" className="size-4" strokeWidth={1.75} />
                {pack.kind === "aud" ? "All documents (zip)" : pack.kind === "trn" ? "PowerPoint deck" : "Word file"}
              </a>
            </div>
          )}
        </div>

        {mode === "example" ? <ExampleView key={region} pack={pack} region={region} /> : (
          <article className="overflow-hidden rounded-card border border-line bg-card shadow-lift">
            <div className="flex flex-wrap justify-between gap-2 border-b border-line-soft bg-page/60 px-6 py-3 text-xs text-faint sm:px-10">
              <span>Template · {pack.code} version {pack.version}</span>
              {pack.can_act && <span>Point at any paragraph to comment on it</span>}
            </div>
            <div className="flex flex-col gap-8 px-6 py-8 sm:px-10">
              {sections.map((s) => (
                <section key={s.id} id={`sec-${s.id}`} className={`flex scroll-mt-6 flex-col gap-2 ${s.parent ? "border-l-2 border-line-soft pl-4" : ""}`}>
                  <div className={`group relative -mx-3 flex flex-wrap items-center gap-2 rounded-lg px-3 py-1 ${active("section", s.id) ? "bg-brand-soft" : ""}`}>
                    <h2 className={`flex-1 ${s.parent ? "" : ""}`}>{s.title}</h2>
                    <Regions regions={s.regions} />
                    <OpenCount n={openOn("section", s.id)} />
                    <Comment kind="section" id={s.id} label={s.title} reveal />
                  </div>
                  {(s.when || s.generate) && (
                    <p className="text-xs text-faint">{s.when ? `Included when ${s.when}` : ""}{s.when && s.generate ? " · " : ""}{s.generate ? `Built from ${s.generate}` : ""}</p>
                  )}
                  {s.blocks.map((b) => (
                    <div key={b.id}>
                      {block("wording", b.id, b.text.slice(0, 90), <p><Fill text={b.text} /></p>,
                        (b.regions || b.when || b.basis.length > 0 || openOn("wording", b.id) > 0) && (
                          <div className="flex flex-wrap items-center gap-2 text-xs text-faint">
                            <Regions regions={b.regions} />
                            {b.when && <span>Shown when {b.when}</span>}
                            {b.basis.length > 0 && <span>Rests on {b.basis.join(", ")}</span>}
                            <OpenCount n={openOn("wording", b.id)} />
                          </div>
                        ))}
                    </div>
                  ))}
                </section>
              ))}

              {steps.length > 0 && (
                <section id="sec-steps" className="flex scroll-mt-6 flex-col gap-3">
                  <div>
                    <h2>Procedure steps</h2>
                    
                  </div>
                  {(phases.length ? phases : [{ id: "", title: "" }]).map((ph) => {
                    const inPhase = steps.filter((n) => !ph.id || n.phase === ph.id);
                    if (!inPhase.length) return null;
                    return (
                      <div key={ph.id || "all"} className="overflow-hidden rounded-lg border border-line-soft">
                        {ph.title && <p className="border-b border-line-soft bg-page/60 px-4 py-2 text-sm font-semibold text-strong">{ph.title}</p>}
                        <ul className="divide-y divide-line-soft">
                          {inPhase.map((n) => (
                            <li key={n.id} className={`group relative grid gap-x-4 gap-y-1 px-4 py-3 sm:grid-cols-[9rem_minmax(0,1fr)_auto] ${active("step", n.id) ? "bg-brand-soft" : "hover:bg-page/60"}`}>
                              <span className="text-sm font-medium text-muted">{roles[n.lane] ?? n.lane}</span>
                              <div className="flex min-w-0 flex-col gap-1 text-sm">
                                <p><span className="font-semibold text-strong">{n.label ?? n.kind}</span> <span className="text-xs text-faint">{n.kind}</span></p>
                                <p className="text-body"><Fill text={n.text} /></p>
                                {(n.regions || n.when) && <div className="flex flex-wrap gap-2 text-xs text-faint"><Regions regions={n.regions} />{n.when && <span>When {n.when}</span>}</div>}
                              </div>
                              <div className="flex items-start gap-2"><OpenCount n={openOn("step", n.id)} /><Comment kind="step" id={n.id} label={n.label ?? n.id} reveal /></div>
                            </li>
                          ))}
                        </ul>
                      </div>
                    );
                  })}
                </section>
              )}

              {pack.template.body && (
                <section className="flex flex-col gap-1">
                  {pack.template.body.map((b) => {
                    // a block names the item it is about (the audit pack, training topics); otherwise it is its own wording
                    const t = b.target === undefined
                      ? { kind: "wording", id: b.id, label: b.text.replace(/\{\{([^}|]+)[^}]*\}\}/g, "$1").slice(0, 90) }
                      : b.target;
                    const n = t ? openOn(t.kind, t.id) : 0;
                    return (
                      <div key={b.id}>
                        {block(t?.kind ?? "", t?.id ?? b.id, t?.label ?? "", <BodyBlock kind={b.kind} text={b.text} />,
                          n > 0 && <div className="flex flex-wrap items-center gap-2 text-xs text-faint"><OpenCount n={n} /></div>, t !== null)}
                      </div>
                    );
                  })}
                </section>
              )}
            </div>
          </article>
        )}
      </div>
    </div>
  );
}

function ExampleView({ pack, region }: { pack: LibraryPack; region: string }) {
  const [example, setExample] = useState<Example | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, start] = useTransition();
  const load = useCallback(() => start(async () => {
    const out = await workedExample(pack.id, region);
    if (out.error !== undefined) setError(out.error);
    else { setError(null); setExample(out.example); }
  }), [pack.id, region]);
  useEffect(load, [load]);
  if (!example) {
    return (
      <div className="flex flex-col items-center gap-3 rounded-card border border-line bg-card px-6 py-12 text-center">
        {error ? (
          <>
            <p role="alert" className="rounded-lg bg-fail-bg px-3 py-2 text-sm text-fail-text">{error}</p>
            <button type="button" disabled={busy} className={btn.secondary} onClick={load}>Try again</button>
          </>
        ) : (
          <p role="status" className="text-sm text-muted">Building the worked example for a fictional client in {pack.region_names[region] ?? region}…</p>
        )}
      </div>
    );
  }
  return (
    <div className="flex flex-col gap-3">
      <p className="rounded-lg bg-wait-bg px-4 py-3 text-sm text-wait-text">{example.note}</p>
      {example.kind === "sop"
        ? <SopPreview blocks={example.preview} stamp="WORKED EXAMPLE · FICTIONAL CLIENT" />
        : <DraftPreview blocks={example.preview} stamp="WORKED EXAMPLE" />}
    </div>
  );
}

function QuestionsTab({ pack, openOn, Comment }: { pack: LibraryPack; openOn: (kind: string, id: string) => number; Comment: CommentButton }) {
  return (
    <ol className={`divide-y divide-line-soft overflow-hidden ${panel}`}>
      {pack.questions.map((q, i) => (
        <li key={q.id} className="group relative flex gap-4 px-5 py-4">
          <span className="inline-flex size-7 shrink-0 items-center justify-center rounded-full bg-sunken text-xs font-semibold text-muted">{i + 1}</span>
          <div className="flex min-w-0 flex-1 flex-col gap-1.5 text-sm">
            <p className="font-semibold text-strong">{q.text}{!q.required && <span className="font-normal text-faint"> (optional)</span>}</p>
            {q.help && <p className="text-muted">{q.help}</p>}
            <div className="flex flex-wrap items-center gap-2 text-xs text-faint">
              <Chip>{q.type}</Chip>
              {q.policy && <Chip className="bg-brand-soft text-brand-text">Client decision</Chip>}
              <Regions regions={q.regions} />
              {q.group && <span>{q.group}</span>}
              {q.source && <span>From {q.source}</span>}
              {q.when && <span>Asked when {q.when}</span>}
              <OpenCount n={openOn("question", q.id)} />
            </div>
            {q.options && <p className="text-xs text-body">Options: {Object.values(q.options).join("; ")}</p>}
            {q.default && (
              <p className="text-xs text-body">
                {q.default.mode === "offer" ? "Suggested (offered, never applied)" : "Default"}, evidence class {q.default.class}{q.default.note ? `: ${q.default.note}` : ""}
              </p>
            )}
          </div>
          <Comment kind="question" id={q.id} label={q.text} reveal />
        </li>
      ))}
    </ol>
  );
}

function RequirementsTab({ pack, openOn, Comment }: { pack: LibraryPack; openOn: (kind: string, id: string) => number; Comment: CommentButton }) {
  if (!pack.requirements.length) return <p className={`${panel} px-5 py-8 text-center text-sm text-muted`}>This template cites no regulatory requirements.</p>;
  return (
    <ul className={`divide-y divide-line-soft overflow-hidden ${panel}`}>
      {pack.requirements.map((r) => {
        const title = `${r.source_title.split(":")[0]} ${r.locator}`;
        return (
          <li key={r.id} className="group relative flex gap-4 px-5 py-4">
            <IconTile icon={Scale} tone="neutral" size="sm" />
            <div className="flex min-w-0 flex-1 flex-col gap-2 text-sm">
              <p className="font-semibold text-strong">{title}</p>
              <blockquote className="border-l-2 border-line pl-3 leading-6 text-body">“{r.quote}”</blockquote>
              <div className="flex flex-wrap items-center gap-2 text-xs text-faint">
                <Chip>Class {r.class}</Chip><Regions regions={r.regions} />{r.applies_when && <span>Applies when {r.applies_when}</span>}
                <OpenCount n={openOn("requirement", r.id)} />
              </div>
            </div>
            <Comment kind="requirement" id={r.id} label={title} reveal />
          </li>
        );
      })}
    </ul>
  );
}

function FeedbackItem({ pack, f, compact = false }: { pack: LibraryPack; f: PackFeedback; compact?: boolean }) {
  const [busy, start] = useTransition();
  const [error, setError] = useState<string | null>(null);
  const [declining, setDeclining] = useState(false);
  const [reason, setReason] = useState("");
  const act = (status: string, resolvedIn: number | null = null) => start(async () => {
    const r = await setFeedbackStatus(f.id, status, status === "not_accepted" ? reason : "", resolvedIn);
    setError(r.error ?? null);
    if (!r.error) { setDeclining(false); setReason(""); }
  });
  return (
    <article className="flex flex-col gap-3">
      <div className="flex items-center gap-3">
        <span aria-hidden="true" className="inline-flex size-8 shrink-0 items-center justify-center rounded-full bg-brand text-xs font-semibold text-white">{initials(f.author_name)}</span>
        <div className="flex min-w-0 flex-1 flex-col">
          <p className="text-sm font-semibold text-strong">{f.author_name}</p>
          <p className="text-xs text-faint">{when(f.created_at, true)} · version {f.version}</p>
        </div>
        {(!compact || f.status !== "open") && (
          <span className={`inline-flex h-6 items-center rounded-full px-2 text-xs font-semibold ${FEEDBACK_CHIP[f.status]}`}>
            {FEEDBACK_TEXT[f.status]}{f.resolved_in ? ` in v${f.resolved_in}` : ""}
          </span>
        )}
      </div>
      <p className="flex w-fit max-w-full items-center gap-1.5 rounded-md bg-sunken px-2 py-1 text-xs font-medium text-strong">
        <Hash aria-hidden="true" className="size-3 shrink-0" /><span className="truncate">{f.item_label}</span>
      </p>
      <p className="whitespace-pre-line text-sm leading-5 text-body">{f.body}</p>
      {f.proposed_text && (
        <div className="rounded-lg bg-page p-3 text-sm text-body">
          <p className="mb-1 text-xs font-semibold text-muted">Proposed wording</p>{f.proposed_text}
        </div>
      )}
      {f.item_changed_in ? (
        <p className="text-xs text-ok-text">
          Changed in version {f.item_changed_in}.{" "}
          <Link href={`/library/${pack.id}/history?from=${f.version}&to=${f.item_changed_in}`} className="font-semibold underline">See what changed</Link>
        </p>
      ) : f.item_kind !== "pack" && f.version < pack.version ? (
        <p className="text-xs text-faint">Not changed since version {f.version}.</p>
      ) : null}
      {f.status_by_name && <p className="text-xs text-faint">{FEEDBACK_TEXT[f.status]} by {f.status_by_name}{f.status_at ? `, ${when(f.status_at)}` : ""}{f.status_reason ? `: ${f.status_reason}` : ""}</p>}
      {error && <p role="alert" className="text-xs text-fail-text">{error}</p>}
      {pack.can_act && (declining ? (
        <div className="flex flex-col gap-2">
          <input aria-label="Why it is not accepted" placeholder="Why is it not accepted?" value={reason} onChange={(e) => setReason(e.target.value)} className={field} />
          <div className="flex gap-2">
            <button type="button" disabled={busy || !reason.trim()} className={btn.small} onClick={() => act("not_accepted")}>Not accepted</button>
            <button type="button" className={btn.ghost} onClick={() => setDeclining(false)}>Cancel</button>
          </div>
        </div>
      ) : (
        <div className="flex flex-wrap gap-2">
          {f.status !== "accepted" && (
            <button type="button" disabled={busy} className={btn.small} onClick={() => act("accepted")}>
              <Check aria-hidden="true" className="size-4 text-ok" /> Accept
            </button>
          )}
          {f.status !== "resolved" && pack.version > f.version && (
            <button type="button" disabled={busy} className={btn.small} onClick={() => act("resolved", pack.version)}>Resolved in v{pack.version}</button>
          )}
          {f.status !== "open" && (
            <button type="button" disabled={busy} className={btn.ghost} onClick={() => act("open")}><RotateCcw aria-hidden="true" className="size-3.5" /> Reopen</button>
          )}
          {f.status !== "not_accepted" && (
            <button type="button" disabled={busy} className={btn.ghost} onClick={() => setDeclining(true)}><X aria-hidden="true" className="size-4" /> Not accepted</button>
          )}
        </div>
      ))}
    </article>
  );
}

function CommentsTab({ pack, onNew }: { pack: LibraryPack; onNew: () => void }) {
  const [show, setShow] = useState<PackFeedback["status"] | "all">("open");
  const counts = { open: 0, accepted: 0, not_accepted: 0, resolved: 0 } as Record<PackFeedback["status"], number>;
  pack.feedback.forEach((f) => { counts[f.status] += 1; });
  const shown = pack.feedback.filter((f) => show === "all" || f.status === show);
  return (
    <section className={`overflow-hidden ${panel}`}>
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line-soft px-5 py-4">
        <div role="group" aria-label="Show" className="inline-flex flex-wrap gap-1 rounded-lg bg-sunken p-0.5">
          {([["open", "Open"], ["accepted", "Accepted"], ["not_accepted", "Not accepted"], ["resolved", "Resolved"], ["all", "All"]] as const).map(([id, label]) => (
            <button key={id} type="button" aria-pressed={show === id} onClick={() => setShow(id)}
              className={`h-7 rounded-md px-2.5 text-xs ${show === id ? "bg-nav font-semibold text-nav-text" : "font-medium text-muted hover:text-strong"}`}>
              {label} {id === "all" ? pack.feedback.length : counts[id]}
            </button>
          ))}
        </div>
        {pack.can_act && <button type="button" className={btn.small} onClick={onNew}><MessageSquarePlus aria-hidden="true" className="size-4" /> Comment on the whole pack</button>}
      </div>
      {shown.length ? (
        <ul className="divide-y divide-line-soft">
          {shown.map((f) => <li key={f.id} className="px-5 py-5"><FeedbackItem pack={pack} f={f} /></li>)}
        </ul>
      ) : (
        <p className="px-5 py-10 text-center text-sm text-muted">
          {pack.feedback.length ? "Nothing here. Choose another filter." : "No comments yet. Point at any paragraph, question or requirement and choose Comment."}
        </p>
      )}
    </section>
  );
}

function CommentsPanel({ pack, open, target, onClear, composer, onAll }: {
  pack: LibraryPack; open: PackFeedback[]; target: Target; onClear: () => void; composer: React.RefObject<HTMLTextAreaElement | null>; onAll: () => void;
}) {
  const [body, setBody] = useState("");
  const [proposed, setProposed] = useState("");
  const [withWording, setWithWording] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, start] = useTransition();
  const post = () => start(async () => {
    const r = await addFeedback(pack.id, target.kind, target.id, body, withWording ? proposed : "");
    if (r.error !== undefined) { setError(r.error); return; }
    setError(null); setBody(""); setProposed(""); setWithWording(false); onClear();
  });
  return (
    <section aria-labelledby="comments-title" className={`overflow-hidden ${panel}`}>
      <div className="flex items-center justify-between gap-3 border-b border-line-soft px-5 py-4">
        <h2 id="comments-title">Comments</h2>
        <span className={`inline-flex h-6 items-center rounded-full px-2 text-xs font-semibold ${open.length ? "bg-wait-bg text-wait-text" : "bg-sunken text-muted"}`}>{open.length} open</span>
      </div>
      {open.length > 0 && (
        <ul className="divide-y divide-line-soft">
          {open.slice(0, 2).map((f) => <li key={f.id} className="px-5 py-4"><FeedbackItem pack={pack} f={f} compact /></li>)}
        </ul>
      )}
      {open.length > 2 && (
        <button type="button" onClick={onAll} className="w-full border-t border-line-soft px-5 py-3 text-left text-sm font-semibold text-brand-text hover:bg-page">
          See all {open.length} open comments
        </button>
      )}
      {pack.can_act ? (
        <form className="flex flex-col gap-2 border-t border-line-soft bg-page/60 px-5 py-4" onSubmit={(e) => { e.preventDefault(); post(); }}>
          <div className="flex items-center justify-between gap-2">
            <label htmlFor="pack-comment" className="text-sm font-medium text-strong">Comment on</label>
            {target.id !== WHOLE.id && <button type="button" onClick={onClear} className="text-xs font-semibold text-muted hover:text-strong">Whole pack instead</button>}
          </div>
          <p className={`flex w-fit max-w-full items-center gap-1.5 rounded-md px-2 py-1 text-xs font-medium ${target.id === WHOLE.id ? "bg-sunken text-strong" : "bg-brand-soft text-brand-text"}`}>
            <Hash aria-hidden="true" className="size-3 shrink-0" /><span className="truncate">{target.label}</span>
          </p>
          <textarea ref={composer} id="pack-comment" required minLength={2} rows={3} value={body} onChange={(e) => setBody(e.target.value)}
            placeholder="Your comment or instruction" className={`${field} resize-y leading-5`} />
          {withWording ? (
            <label className="flex flex-col gap-1 text-sm font-medium text-strong">Proposed wording
              <textarea rows={2} value={proposed} onChange={(e) => setProposed(e.target.value)} className={`${field} resize-y font-normal leading-5`} />
            </label>
          ) : (
            <button type="button" onClick={() => setWithWording(true)} className="w-fit text-xs font-semibold text-brand-text hover:underline">Add proposed wording</button>
          )}
          {error && <p role="alert" className="text-xs text-fail-text">{error}</p>}
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs text-faint">Kept on record; only its status changes.</span>
            <button type="submit" disabled={busy || body.trim().length < 2} className={btn.smallPrimary}>{busy ? "Posting…" : "Post"}</button>
          </div>
        </form>
      ) : !open.length && <p className="px-5 py-4 text-sm text-muted">No open comments.</p>}
    </section>
  );
}

function ReferencesPanel({ pack }: { pack: LibraryPack }) {
  const [file, setFile] = useState<string | null>(null);
  const [deleting, setDeleting] = useState<number | null>(null);
  const [reason, setReason] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, start] = useTransition();
  const live = pack.references.filter((r) => !r.deleted_at);
  const gone = pack.references.filter((r) => r.deleted_at);
  return (
    <section aria-labelledby="refs-title" className={`flex flex-col gap-4 p-5 ${panel}`}>
      <div className="flex items-center justify-between gap-3">
        <h2 id="refs-title">Reference templates</h2>
        <span className="text-xs text-faint">{live.length ? `${live.length} file${live.length === 1 ? "" : "s"}` : "None yet"}</span>
      </div>
      {live.length > 0 && (
        <ul className="flex flex-col gap-2">
          {live.map((r) => (
            <li key={r.id} className="flex flex-col gap-2 rounded-lg border border-line-soft p-3">
              <div className="flex items-start gap-3">
                <IconTile icon={FileText} tone="neutral" size="sm" />
                <div className="flex min-w-0 flex-1 flex-col">
                  <a href={`/library/references/${r.id}`} className="truncate text-sm font-semibold text-strong hover:text-brand-text hover:underline">{r.filename}</a>
                  <p className="text-xs text-faint">{Math.ceil(r.size_bytes / 1024)} KB · {r.uploaded_by_name}, {when(r.uploaded_at)}</p>
                </div>
                <a href={`/library/references/${r.id}`} aria-label={`Open ${r.filename}`} className="inline-flex size-8 items-center justify-center rounded-lg text-muted hover:bg-sunken hover:text-strong">
                  <Download aria-hidden="true" className="size-4" />
                </a>
              </div>
              {r.note && <p className="text-sm text-body">{r.note}</p>}
              {pack.can_act && (deleting === r.id ? (
                <div className="flex flex-col gap-2">
                  <input aria-label="Why the file is deleted" value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Why is it deleted?" className={field} />
                  <div className="flex gap-2">
                    <button type="button" disabled={busy || reason.trim().length < 3} className={btn.small}
                      onClick={() => start(async () => { const out = await deleteReference(r.id, reason); if (out.error !== undefined) setError(out.error); else { setDeleting(null); setReason(""); } })}>
                      Delete the file
                    </button>
                    <button type="button" className={btn.ghost} onClick={() => setDeleting(null)}>Cancel</button>
                  </div>
                </div>
              ) : (
                <button type="button" className="inline-flex w-fit items-center gap-1 text-xs font-semibold text-fail-text hover:underline" onClick={() => setDeleting(r.id)}>
                  <Trash2 aria-hidden="true" className="size-3.5" /> Delete…
                </button>
              ))}
            </li>
          ))}
        </ul>
      )}
      {error && <p role="alert" className="text-xs text-fail-text">{error}</p>}
      {pack.can_act && (
        <form action={`/library/${pack.id}/references`} method="post" encType="multipart/form-data" className="flex flex-col gap-2">
          <label className="flex cursor-pointer flex-col items-center gap-3 rounded-[10px] border border-dashed border-line-strong bg-page/60 px-4 py-5 text-center text-sm text-muted focus-within:border-brand hover:bg-page">
            <span className="inline-flex size-10 items-center justify-center rounded-[10px] border border-line bg-card text-muted shadow-card">
              <Upload aria-hidden="true" className="size-5" strokeWidth={1.75} />
            </span>
            <span>{file ? <span className="font-semibold text-strong">{file}</span> : <><span className="font-semibold text-brand-text">Choose a model file</span> to upload</>}</span>
            <span className="text-xs text-faint">Word or PDF</span>
            <input name="file" type="file" required onChange={(e) => setFile(e.target.files?.[0]?.name ?? null)} className="sr-only"
              accept=".pdf,.docx,.doc,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document,application/msword" />
          </label>
          {file && (
            <>
              <input name="note" maxLength={2000} aria-label="What to take from it" placeholder="What to take from it, e.g. its step tables" className={field} />
              <button type="submit" className={btn.smallPrimary}><Upload aria-hidden="true" className="size-4" /> Upload</button>
            </>
          )}
        </form>
      )}
      <p className="flex items-start gap-2 text-xs text-faint">
        <Lock aria-hidden="true" className="mt-0.5 size-3.5 shrink-0" />
        PQP staff only, never shown to clients or copied into a pack automatically. Every opening is recorded.
      </p>
      {gone.length > 0 && (
        <details className="text-xs text-faint">
          <summary className="cursor-pointer font-semibold">{gone.length} deleted file{gone.length === 1 ? "" : "s"}</summary>
          <ul className="mt-2 flex flex-col gap-1.5">
            {gone.map((r) => <li key={r.id}><span className="font-medium text-muted">{r.filename}</span>: deleted by {r.deleted_by_name}, {when(r.deleted_at)}. {r.delete_reason}</li>)}
          </ul>
        </details>
      )}
    </section>
  );
}

function DetailsPanel({ pack }: { pack: LibraryPack }) {
  const signed = Object.values(pack.decisions).map((d) => d.signed_at).sort().at(-1) ?? null;
  const rows: [LucideIcon, string, React.ReactNode][] = [
    [Layers, "Version", `${pack.version} (${pack.label})`],
    [Fingerprint, "Fingerprint", <span key="sha" title={pack.sha256} className="font-mono text-xs text-strong">{pack.sha256.slice(0, 12)}…</span>],
    [Globe, "Regions", pack.regions.map((r) => REGION_SHORT[r] ?? r).join(", ")],
    [Calendar, "Last review", when(signed)],
  ];
  return (
    <section aria-labelledby="details-title" className={`overflow-hidden ${panel}`}>
      <h2 id="details-title" className="border-b border-line-soft px-5 py-4">Details</h2>
      <dl className="px-5 py-1 text-sm">
        {rows.map(([Icon, label, value]) => (
          <div key={label} className="flex items-center gap-2 border-b border-line-soft py-2.5 last:border-0">
            <dt className="inline-flex items-center gap-2 text-faint"><Icon aria-hidden="true" className="size-4" strokeWidth={1.75} />{label}</dt>
            <dd className="ml-auto text-right font-medium text-strong">{value}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}
