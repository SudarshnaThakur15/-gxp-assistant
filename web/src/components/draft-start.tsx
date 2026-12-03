"use client";

import { ArrowUp, Briefcase, Building2, ChevronDown, Clock, FileText, Plus, RotateCcw, Sparkles } from "lucide-react";
import { useEffect, useId, useMemo, useRef, useState } from "react";

import type { SopPack } from "@/lib/sop";

// Starting a draft as one conversation: what kind of document, which one, for which client (or a new one),
// and whether to continue one already in progress. Each answer stays in the thread and can be changed. One
// chat box at the bottom works at every step and suggests as you type (documents, then clients), like a
// search engine's suggestions: titles, common abbreviations (CAPA, OOS, QRM) and words from each summary.
// No AI here: it is instant. The SOP's questions or the statement of work assistant continue the thread.

export type StartTemplate = { id: string; title: string; summary: string };
export type StartPick = { kind: "sow"; template: StartTemplate } | { kind: "sop"; pack: SopPack };
export type StartFamily = "sow" | "sop";
type Family = StartFamily;
type Item = { key: string; title: string; summary: string; group: string; pick: StartPick; initials: string };

// what people type for a document, and what it means: each phrase matches when all its words are in the title
const SYNONYMS: Record<string, string[]> = {
  capa: ["corrective preventive"], oos: ["out-of-specification"], oot: ["trend"], di: ["data integrity"],
  csv: ["computerised"], qp: ["qp"], qrm: ["risk"], sow: ["statement work"], cc: ["change control"],
  pm: ["preventive maintenance"], ccs: ["contamination control"], gdp: ["documentation practice", "distribution"],
  ipc: ["in-process"], imp: ["investigational"], pqr: ["product quality review"], apr: ["product quality review"],
  audit: ["audit", "self-inspection"], inspection: ["inspection"], recall: ["recall"],
};
const STOP = new Set(["sop", "sops", "a", "an", "the", "for", "of", "and", "to", "on", "new", "draft", "write", "me",
  "please", "procedure", "procedures", "document", "i", "need", "want", "with"]);
const POPULAR = ["Deviation management", "Corrective and preventive action (CAPA)", "Change control", "Complaints",
  "Quality risk management", "Document control"];

const words = (s: string) => s.toLowerCase().split(/[^a-z0-9-]+/).filter(Boolean);

// how well a document fits what was typed: title words count most, an abbreviation or initials (QRM) as much,
// the summary a little; every typed word has to fit somewhere
function score(item: Item, tokens: string[]): number {
  const title = words(item.title);
  const inTitle = (w: string) => title.some((t) => t === w || t.startsWith(w));
  const summary = item.summary.toLowerCase();
  let total = 0;
  for (const t of tokens) {
    let best = 0;
    if (t.length > 1 && item.initials === t) best = 6;
    if (title.includes(t)) best = Math.max(best, 5);
    else if (inTitle(t)) best = Math.max(best, 4);
    for (const phrase of SYNONYMS[t] ?? []) if (words(phrase).every(inTitle)) best = Math.max(best, 5);
    if (!best && t.length > 3 && summary.includes(t)) best = 1;
    if (!best) return 0;
    total += best;
  }
  return total;
}

function Highlight({ text, tokens }: { text: string; tokens: string[] }) {
  const alts = tokens.flatMap((t) => [t, ...(SYNONYMS[t] ?? []).flatMap(words)]).filter((a) => a.length > 1);
  if (!alts.length) return <>{text}</>;
  const re = new RegExp(`(\\b(?:${alts.map((a) => a.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("|")})[a-z]*)`, "gi");
  return <>{text.split(re).map((part, i) => (i % 2 ? <mark key={i} className="rounded-sm bg-nav-text/60 px-0.5 text-strong">{part}</mark> : part))}</>;
}

export type StartClient = { id: string; name: string; short_name: string };
export type StartSession = { id: string; answered: number; created_by_name: string };
type Suggestion = { key: string; title: string; note: string; icon: typeof FileText; run: () => void; item?: Item };

export function DraftConversation(props: {
  templates: StartTemplate[];
  sopTypes: SopPack[];
  areas: [string, string][];
  planned: { title: string; note: string }[];
  clients: StartClient[];                 // the client library
  family: Family | null;
  choice: StartPick | null;
  client: StartClient | null;
  adding: { legal: string; short: string } | null;
  existing: { session: StartSession; who: StartClient } | null;
  busy: boolean;
  error: string | null;
  note: string | null;                    // a reply to a typed request ("Which SOP?")
  onFamily: (family: Family | null) => void;
  onPick: (pick: StartPick | null, query: string) => void;
  onClient: (client: StartClient) => void;
  onAdding: (adding: { legal: string; short: string } | null) => void;
  onAddClient: (legal: string, short: string) => void;
  onContinue: () => void;
  onStartNew: () => void;
  onRoute: (text: string) => void;
  onRestart: () => void;
  after?: React.ReactNode;                // what continues the thread once started (the SOW assistant)
}) {
  const { templates, sopTypes, areas, planned, clients, family, choice, client, adding, existing, busy } = props;
  const [typed, setTyped] = useState({ step: "", text: "" });
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const input = useRef<HTMLInputElement>(null);
  const end = useRef<HTMLDivElement>(null);
  const listId = useId();

  const step = props.after ? "started" : !family ? "kind" : !choice ? "which" : client ? "starting"
    : existing ? "existing" : adding ? (adding.legal ? "short" : "legal") : "client";
  const query = typed.step === step ? typed.text : "";      // what was typed belongs to the step it was typed at
  const setQuery = (text: string) => setTyped({ step, text });
  useEffect(() => { end.current?.scrollIntoView({ block: "nearest", behavior: "smooth" }); }, [step]);
  useEffect(() => { if (["kind", "which", "client", "legal", "short"].includes(step)) input.current?.focus({ preventScroll: true }); }, [step]);

  const areaOf = (id: string) => areas.find(([code]) => id.startsWith(`${code}-`))?.[1] ?? "Other SOPs";
  const items: Item[] = useMemo(() => [
    ...templates.map((t) => ({ key: `sow:${t.id}`, title: t.title, summary: t.summary, group: "Statement of work",
      pick: { kind: "sow", template: t } as StartPick, initials: "" })),
    ...sopTypes.map((p) => ({ key: `sop:${p.id}`, title: p.title, summary: p.summary, group: `SOP · ${areaOf(p.id)}`,
      pick: { kind: "sop", pack: p } as StartPick, initials: words(p.title).filter((w) => !["and", "of", "the"].includes(w)).map((w) => w[0]).join("") })),
  // eslint-disable-next-line react-hooks/exhaustive-deps
  ], [templates, sopTypes]);

  // what the chat box suggests at this step
  const ignore = new Set(clients.flatMap((c) => words(`${c.short_name} ${c.name}`)));
  const tokens = words(query).filter((t) => !STOP.has(t) && !ignore.has(t));
  let suggestions: Suggestion[] = [];
  if (step === "kind" || step === "which") {
    const scoped = items.filter((i) => !family || i.pick.kind === family);
    const ranked = tokens.length ? scoped.map((i) => ({ i, s: score(i, tokens) })).filter((x) => x.s > 0)
      .sort((a, b) => b.s - a.s || a.i.title.localeCompare(b.i.title)) : [];
    suggestions = ranked.filter((x) => x.s >= (ranked[0]?.s ?? 0) / 2).slice(0, 7).map(({ i }) => ({
      key: i.key, title: i.title, note: `${i.group} · ${i.summary}`, icon: i.pick.kind === "sow" ? Briefcase : FileText,
      run: () => props.onPick(i.pick, query), item: i }));
  } else if (step === "client" && query.trim()) {
    const q = query.trim().toLowerCase();
    suggestions = clients.filter((c) => `${c.short_name} ${c.name}`.toLowerCase().includes(q)).slice(0, 6).map((c) => ({
      key: c.id, title: c.short_name, note: c.name, icon: Building2, run: () => props.onClient(c) }));
    suggestions.push({ key: "__new", title: `Add “${query.trim()}” as a new client`, note: "It joins the client library",
      icon: Plus, run: () => props.onAdding({ legal: query.trim(), short: "" }) });
  }

  function submit() {
    const text = query.trim();
    if (open && suggestions[active]) { setOpen(false); suggestions[active].run(); return; }
    if (step === "legal" && text.length >= 2) props.onAdding({ legal: text, short: "" });
    else if (step === "short" && text.length >= 2 && adding) props.onAddClient(adding.legal, text);
    else if ((step === "kind" || step === "which") && text.length >= 2) props.onRoute(text);
    else if (step === "client" && text.length >= 2) props.onAdding({ legal: text, short: "" });
    setQuery("");
  }

  const picked = choice?.kind === "sop" ? `${choice.pack.title} SOP` : choice?.kind === "sow" ? choice.template.title : "";
  const placeholder = {
    kind: "Type what you need, e.g. CAPA SOP for Kingsley…", which: family === "sop" ? `Search ${sopTypes.length} SOPs…` : "Search statements of work…",
    client: "Type a client's name, or a new one…", legal: "The client's legal name, e.g. Northwind Biologics Ltd",
    short: "A short name, e.g. Northwind",
  }[step as string] ?? "";
  const chat = ["kind", "which", "client", "legal", "short"].includes(step);

  return (
    <section aria-label="New draft" className="flex flex-col gap-4">
      <div className="flex items-start justify-between gap-3">
        <Ask>What would you like to draft?</Ask>
        {family && <button type="button" onClick={props.onRestart} className="inline-flex items-center gap-1 text-xs font-semibold text-muted hover:text-strong">
          <RotateCcw aria-hidden="true" className="size-3.5" /> Start again</button>}
      </div>
      {!family ? (
        <Turn>
          <div className="grid gap-3 sm:grid-cols-2">
            <FamilyCard icon={Briefcase} title="Statement of work" onClick={() => props.onFamily("sow")}
              text="Scope and price an audit or a consulting project from the client's request." count={`${templates.length} templates`} />
            <FamilyCard icon={FileText} title="SOP" onClick={() => props.onFamily("sop")}
              text="A standard operating procedure for a client, built from an approved knowledge pack." count={`${sopTypes.length} procedures`} />
          </div>
          {planned.length > 0 && (
            <div className="flex flex-wrap gap-2">
              {planned.map((p) => (
                <span key={p.title} title={p.note} className="inline-flex items-center gap-1.5 rounded-full border border-dashed border-line-control px-3 py-1 text-xs text-muted">
                  <Clock aria-hidden="true" className="size-3" /> {p.title} · coming later
                </span>
              ))}
            </div>
          )}
        </Turn>
      ) : (
        <>
          <Answer onChange={() => props.onFamily(null)}>{family === "sop" ? "An SOP" : "A statement of work"}</Answer>
          <Ask>{family === "sop" ? "Which SOP?" : "Which statement of work?"}</Ask>
          {!choice ? (
            <Turn>
              {props.note && <p className="text-sm text-wait-text">{props.note}</p>}
              {family === "sow" ? (
                <div className="grid gap-3 sm:grid-cols-2">
                  {templates.map((t) => <FamilyCard key={t.id} icon={Briefcase} title={t.title} text={t.summary} onClick={() => props.onPick({ kind: "sow", template: t }, "")} />)}
                </div>
              ) : (
                <>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-xs font-semibold text-faint">Often drafted</span>
                    {POPULAR.map((title) => sopTypes.find((p) => p.title === title)).filter((p): p is SopPack => !!p).map((p) => (
                      <Chip key={p.id} onClick={() => props.onPick({ kind: "sop", pack: p }, "")}>{p.title}</Chip>
                    ))}
                  </div>
                  <Browse sopTypes={sopTypes} areas={areas} onPick={(p) => props.onPick({ kind: "sop", pack: p }, "")} />
                  <p className="text-xs text-muted">Or type below to search them.</p>
                </>
              )}
            </Turn>
          ) : (
            <>
              <Answer onChange={() => props.onPick(null, "")}>{picked}</Answer>
              <Ask>Which client is it for?</Ask>
              {!client && !adding && !existing && (
                <Turn>
                  <div className="flex flex-wrap gap-2">
                    {clients.slice(0, 10).map((c) => <Chip key={c.id} onClick={() => props.onClient(c)}>{c.short_name}</Chip>)}
                    <Chip onClick={() => props.onAdding({ legal: "", short: "" })}><Plus aria-hidden="true" className="size-3.5" /> A new client</Chip>
                  </div>
                  {clients.length > 10 && <p className="text-xs text-muted">{clients.length - 10} more: type a name below.</p>}
                </Turn>
              )}
              {adding && (
                <>
                  <Answer onChange={() => props.onAdding(null)}>{adding.legal ? `A new client: ${adding.legal}` : "A new client"}</Answer>
                  {!adding.legal ? <Ask>What is the client&apos;s legal name?</Ask> : (
                    <>
                      <Ask>And the short name you use for them?</Ask>
                      <Turn><p className="text-xs text-muted">The client joins the library straight away; the company facts you give for its first SOP are kept for the next one.</p></Turn>
                    </>
                  )}
                </>
              )}
              {existing && (
                <>
                  <Answer onChange={() => props.onPick(choice, "")}>{existing.who.short_name}</Answer>
                  <Ask>A {picked} for {existing.who.short_name} is already in progress: {existing.session.answered} answered, started by {existing.session.created_by_name}. Continue it, or start a new one?</Ask>
                  <Turn>
                    <div className="flex flex-wrap gap-2">
                      <Chip onClick={props.onContinue}>Continue it</Chip>
                      <Chip onClick={props.onStartNew}>Start a new one</Chip>
                    </div>
                  </Turn>
                </>
              )}
              {client && <Answer onChange={() => props.onPick(choice, "")}>{client.short_name}</Answer>}
            </>
          )}
        </>
      )}
      {busy && (
        <Turn><p className="flex items-center gap-2 text-sm text-muted"><span className="size-2 animate-pulse rounded-full bg-ink-2" />
          {adding && !client ? "Adding the client…" : choice?.kind === "sop" ? "Opening the SOP…" : "Getting the statement of work ready…"}</p></Turn>
      )}
      {props.error && <p role="alert" className="ml-10 rounded-lg bg-fail-bg px-3 py-2 text-sm text-fail-text">{props.error}</p>}
      {props.after}
      <div ref={end} />

      {chat && (
        <form className="sticky bottom-3 z-20" onSubmit={(e) => { e.preventDefault(); submit(); }}>
          {open && suggestions.length > 0 && (
            <ul id={listId} role="listbox" className="absolute inset-x-0 bottom-[calc(100%+6px)] max-h-[22rem] overflow-y-auto rounded-2xl border border-line bg-card py-1.5 shadow-lift">
              {suggestions.map((sg, i) => (
                <li key={sg.key} id={`${listId}-${i}`} role="option" aria-selected={i === active}
                  onMouseDown={(e) => { e.preventDefault(); setOpen(false); sg.run(); setQuery(""); }} onMouseEnter={() => setActive(i)}
                  className={`flex cursor-pointer items-start gap-3 px-4 py-2.5 ${i === active ? "bg-page" : ""}`}>
                  <sg.icon aria-hidden="true" className="mt-0.5 size-4 shrink-0 text-ink-2" />
                  <span className="min-w-0 flex-1">
                    <span className="block text-[15px] font-semibold text-strong">{sg.item ? <Highlight text={sg.title} tokens={tokens} /> : sg.title}</span>
                    <span className="block truncate text-xs text-muted">{sg.note}</span>
                  </span>
                  {i === active && <span className="shrink-0 self-center text-xs text-faint">Enter</span>}
                </li>
              ))}
            </ul>
          )}
          <label htmlFor="draft-chat-box" className="sr-only">Your answer</label>
          <div className="flex items-center gap-2 rounded-2xl border border-line-strong bg-card p-2 pl-4 shadow-lift focus-within:border-brand">
            <input ref={input} id="draft-chat-box" role="combobox" aria-expanded={open && suggestions.length > 0} aria-controls={listId}
              aria-autocomplete="list" aria-activedescendant={open && suggestions[active] ? `${listId}-${active}` : undefined}
              value={query} maxLength={200} autoComplete="off" placeholder={placeholder} disabled={busy}
              onChange={(e) => { setQuery(e.target.value); setOpen(true); setActive(0); }}
              onFocus={() => setOpen(true)} onBlur={() => setTimeout(() => setOpen(false), 150)}
              onKeyDown={(e) => {
                if (e.key === "ArrowDown") { e.preventDefault(); setActive((a) => Math.min(a + 1, suggestions.length - 1)); }
                if (e.key === "ArrowUp") { e.preventDefault(); setActive((a) => Math.max(a - 1, 0)); }
                if (e.key === "Escape") setOpen(false);
              }}
              className="h-10 min-w-0 flex-1 bg-transparent text-base text-strong placeholder:text-faint focus:outline-none" />
            <button type="submit" aria-label="Send" disabled={busy || !query.trim()}
              className="inline-flex size-10 shrink-0 items-center justify-center rounded-full action-primary">
              <ArrowUp aria-hidden="true" className="size-5" />
            </button>
          </div>
        </form>
      )}
    </section>
  );
}

function Ask({ children }: { children: React.ReactNode }) {
  return (
    <div className="flex items-start gap-3 motion-safe:animate-fade-in">
      <span aria-hidden="true" className="mt-0.5 inline-flex size-7 shrink-0 items-center justify-center rounded-full bg-nav text-nav-text"><Sparkles className="size-3.5" /></span>
      <p className="pt-0.5 text-lg font-semibold text-strong">{children}</p>
    </div>
  );
}

function Turn({ children }: { children: React.ReactNode }) {
  return <div className="ml-10 flex flex-col gap-3 motion-safe:animate-fade-in">{children}</div>;
}

function Answer({ children, onChange }: { children: React.ReactNode; onChange: () => void }) {
  return (
    <div className="ml-auto flex max-w-[36rem] items-center gap-3 rounded-2xl rounded-br-md border border-line bg-card px-4 py-2 shadow-card motion-safe:animate-fade-in">
      <span className="font-medium text-strong">{children}</span>
      <button type="button" onClick={onChange} className="text-xs font-semibold text-brand-text hover:underline">Change</button>
    </div>
  );
}

function Chip({ children, onClick }: { children: React.ReactNode; onClick: () => void }) {
  return (
    <button type="button" onClick={onClick}
      className="inline-flex items-center gap-1 rounded-full border border-line-control bg-card px-3.5 py-1.5 text-sm font-medium text-strong hover:border-brand hover:bg-brand-soft">
      {children}
    </button>
  );
}

function FamilyCard({ icon: Icon, title, text, count, onClick }: {
  icon: typeof FileText; title: string; text: string; count?: string; onClick: () => void;
}) {
  return (
    <button type="button" onClick={onClick}
      className="group flex items-start gap-3 rounded-card border border-line bg-card p-4 text-left shadow-card transition-colors hover:border-brand hover:bg-brand-soft/40">
      <span className="inline-flex size-10 shrink-0 items-center justify-center rounded-xl bg-sunken text-ink-2 group-hover:bg-card"><Icon aria-hidden="true" className="size-5" /></span>
      <span className="min-w-0 flex-1">
        <span className="block text-base font-semibold text-strong">{title}</span>
        <span className="block text-sm text-muted">{text}</span>
        {count && <span className="mt-1 block text-xs font-medium text-faint">{count}</span>}
      </span>
    </button>
  );
}

// every SOP, folded away by area: there when someone wants to look through the list, out of the way otherwise
function Browse({ sopTypes, areas, onPick }: { sopTypes: SopPack[]; areas: [string, string][]; onPick: (p: SopPack) => void }) {
  const groups = [...areas, ["", "Other SOPs"] as [string, string]].map(([code, area]) => ({
    area, packs: sopTypes.filter((p) => (code ? p.id.startsWith(`${code}-`) : !areas.some(([c]) => p.id.startsWith(`${c}-`))))
      .sort((a, b) => a.title.localeCompare(b.title)),
  })).filter((g) => g.packs.length);
  return (
    <details className="group rounded-card border border-line bg-card">
      <summary className="flex cursor-pointer list-none items-center justify-between gap-2 px-4 py-3 text-sm font-semibold text-strong">
        Browse all {sopTypes.length} SOPs by area
        <ChevronDown aria-hidden="true" className="size-4 text-muted transition-transform group-open:rotate-180" />
      </summary>
      <div className="columns-1 gap-6 border-t border-line-soft px-4 py-3 sm:columns-2 xl:columns-3">
        {groups.map((g) => (
          <div key={g.area} className="mb-3 break-inside-avoid">
            <p className="mb-1 text-xs font-semibold text-ink-2">{g.area}</p>
            <ul className="flex flex-col">
              {g.packs.map((p) => (
                <li key={p.id}>
                  <button type="button" onClick={() => onPick(p)} className="w-full rounded-md px-1.5 py-1 text-left text-sm text-body hover:bg-page hover:text-strong">
                    {p.title}
                  </button>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </div>
    </details>
  );
}
