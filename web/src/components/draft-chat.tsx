"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState, useTransition } from "react";

import { evaluateDraft } from "@/app/actions";
import { createSopClient, startSopSession } from "@/app/sop-actions";
import { panel } from "@/components/library-ui";
import { DraftConversation } from "@/components/draft-start";
import { SowAssistant } from "@/components/sow-assistant";
import type { DraftEvaluation } from "@/lib/api";
import type { SopClient, SopPack, SopSessionSummary } from "@/lib/sop";

// Starting a draft: type what you need or pick a template, then the client, then that document's own
// questions. A typed request is matched to the documents by keywords (no AI): "QRM SOP for Kingsley"
// goes straight to the questions.

type Client = { id: string; name: string; short_name: string; status?: SopClient["status"] };
type Template = { id: string; title: string; summary: string };
export type DraftCatalogue = {
  person: string;
  sow: { templates: Template[]; clients: Client[]; rateNotice?: string } | null;
  sop: { types: SopPack[]; clients: SopClient[]; inProgress: SopSessionSummary[] } | null;
  planned: { title: string; note: string }[];
};
type Family = "sow" | "sop" | "all";
type Choice = { kind: "sow"; template: Template } | { kind: "sop"; pack: SopPack };
type Started = { kind: "sow"; evaluation: DraftEvaluation };

const GENERIC = new Set(["quality", "management", "procedure", "standard", "operating", "the", "and", "for", "of"]);

// The areas of the quality system the SOP codes start with (docs/sop-drafting-engine.md, section 4.1).
const AREAS: [string, string][] = [
  ["QS", "Quality system governance"], ["DC", "Documentation"], ["EV", "Events, investigations and improvement"],
  ["AU", "Audits and external oversight"], ["PE", "Personnel"], ["RL", "Release"],
  ["FE", "Facilities, equipment and computerised systems"], ["MA", "Materials"], ["PR", "Production and process control"],
  ["PK", "Packaging and labelling"], ["LB", "Laboratory"], ["DS", "Storage and distribution"], ["CT", "Clinical supply interface"],
];

// lower case, words only, padded: " qrm sop for kingsley "
const plain = (text: string) => ` ${text.toLowerCase().replace(/[^a-z0-9]+/g, " ").trim()} `;

// Words in a title that pick it out ("risk" for Quality risk management; "agreement" also matches
// "agreements"), and for a title of two words or more its initials ("qrm"), which must stand alone:
// a single letter or a prefix would match any word ("c" in "can").
function matches(title: string, t: string): number {
  const words = title.toLowerCase().split(/[^a-z]+/).filter(Boolean);
  const stems = words.filter((w) => w.length > 3 && !GENERIC.has(w)).map((w) => (w.length > 4 && w.endsWith("s") ? w.slice(0, -1) : w));
  const initials = words.length > 1 ? [words.map((w) => w[0]).join("")] : [];
  return stems.filter((k) => t.includes(` ${k}`)).length + initials.filter((k) => t.includes(` ${k} `)).length;
}

export function DraftChat({ catalogue }: { catalogue: DraftCatalogue }) {
  const [family, setFamily] = useState<Family | null>(null);
  const [choice, setChoice] = useState<Choice | null>(null);
  const [client, setClient] = useState<Client | null>(null);
  const [started, setStarted] = useState<Started | null>(null);
  const [typed, setTyped] = useState<{ text: string; reply: string | null } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [starting, startStarting] = useTransition();
  const [adding, setAdding] = useState<{ legal: string; short: string } | null>(null);
  // the same SOP for the same client is already in progress: continue it, or start another on purpose
  const [existing, setExisting] = useState<{ session: SopSessionSummary; who: Client } | null>(null);
  const router = useRouter();

  const sopTypes = catalogue.sop?.types ?? [];
  const templates = catalogue.sow?.templates ?? [];
  const clientsFor = (c: Choice | null) => (c?.kind === "sop" ? catalogue.sop?.clients : c?.kind === "sow" ? catalogue.sow?.clients : []) ?? [];
  const canDraft = (catalogue.sop?.clients.length ?? 0) + (catalogue.sow?.clients.length ?? 0) > 0;

  function reset() {
    setFamily(null);
    setChoice(null);
    setClient(null);
    setStarted(null);
    setTyped(null);
    setAdding(null);
    setExisting(null);
    setError(null);
  }

  // the page is kept alive when you leave it: coming back (or clicking Drafts) starts again from the first question
  useEffect(() => {
    const restart = () => reset();
    window.addEventListener("drafts:restart", restart);
    return () => { window.removeEventListener("drafts:restart", restart); reset(); };
  }, []);

  function start(c: Choice, who: Client, anew = false) {
    setChoice(c);
    const open = c.kind === "sop" && !anew
      ? catalogue.sop?.inProgress.find((x) => x.type === c.pack.id && x.client === who.id) : undefined;
    if (open) { setExisting({ session: open, who }); return; }
    setExisting(null);
    setClient(who);
    setError(null);
    startStarting(async () => {
      try {
        if (c.kind === "sop") {
          // an SOP is saved from the start and tied to this client for good
          const res = await startSopSession(c.pack.id, who.id);
          if (res.error !== undefined) setError(res.error);
          else router.push(`/drafts/sop/s/${res.id}`);
        } else {
          const res = await evaluateDraft(c.template.id, who.id, {});
          if (res.error !== undefined) setError(res.error);
          else setStarted({ kind: "sow", evaluation: res.evaluation });
        }
      } catch {
        setError("The draft could not be started. Try again.");
      }
    });
  }

  function addClient(c: Choice, legal: string, short: string) {
    setAdding({ legal, short });
    setError(null);
    startStarting(async () => {
      const made = await createSopClient(legal.trim(), short.trim());
      if (made.error !== undefined) { setError(made.error); return; }
      setAdding(null);
      start(c, made.client);
    });
  }

  // a typed request: the kind of document, the document itself and the client, where it names them
  function route(raw: string) {
    const t = plain(raw);
    // the SOP type whose title shares the most words with the request ("change control" is change
    // control, not document control)
    const pack = sopTypes.map((p) => ({ p, n: matches(p.title, t) })).filter((x) => x.n > 0).sort((a, b) => b.n - a.n)[0]?.p;
    // the statement of work whose title fits best; a tie ("a statement of work") is asked, not guessed
    const ranked = templates.map((x) => ({ x, n: matches(x.title, t) })).filter((y) => y.n > 0).sort((a, b) => b.n - a.n);
    const template = ranked[0] && !(ranked[1]?.n === ranked[0].n) ? ranked[0].x : undefined;
    const sow = /\bsow\b|statement of work|\baudit\b|\bquote\b|\bproject\b|\bconsulting\b/.test(t);
    const sop = /\bsops?\b|procedure|standard operating/.test(t) || !!pack;
    const all = /\ball\b|everything|\bother\b|\blist\b|what can/.test(t);
    const kind: Family | null = sow && !pack ? "sow" : sop ? "sop" : all ? "all" : template ? "sow" : null;
    setTyped({ text: raw, reply: !kind ? "No template matches that yet. Pick one below."
      : kind === "all" ? "Everything that can be drafted is below; what comes next is listed under it." : null });
    if (!kind) return;
    setFamily(kind);
    const c: Choice | null = kind === "sop" && (pack ?? (sopTypes.length === 1 ? sopTypes[0] : null))
      ? { kind: "sop", pack: (pack ?? sopTypes[0])! }
      : kind === "sow" && (template ?? (templates.length === 1 ? templates[0] : null))
        ? { kind: "sow", template: (template ?? templates[0])! }
        : null;
    if (!c) {
      if (kind !== "all") setTyped({ text: raw, reply: kind === "sop" ? "Which SOP? Pick one below." : "Which statement of work? Pick one below." });
      return;
    }
    setChoice(c);
    // the client, named as a whole word or words ("for Kingsley", not "king")
    const who = clientsFor(c).find((x) => [x.short_name, x.name, x.id].some((n) => plain(n).trim() && t.includes(plain(n))));
    if (who) start(c, who);
  }

  const pick = (c: Choice) => { setFamily(c.kind); setChoice(c); setTyped(null); setError(null); };
  // a document chosen from a typed request names its client too ("CAPA SOP for Kingsley"): go straight on
  const pickFrom = (c: Choice | null, query: string) => {
    setClient(null); setExisting(null); setAdding(null); setStarted(null); setError(null);
    if (!c) { setChoice(null); return; }
    pick(c);
    const t = plain(query);
    const who = query ? clientsFor(c).find((x) => [x.short_name, x.name, x.id].some((n) => plain(n).trim() && t.includes(plain(n)))) : undefined;
    if (who) start(c, who);
  };
  if (!canDraft) return <p className={`${panel} p-5 text-sm text-muted`}>{catalogue.person} reads drafts but does not write them.</p>;

  const clients = choice ? clientsFor(choice) : (catalogue.sop?.clients ?? catalogue.sow?.clients ?? []);
  return (
    <div className={`${panel} p-5 sm:p-6`}>
      <DraftConversation templates={templates} sopTypes={sopTypes} areas={AREAS} planned={catalogue.planned}
        clients={clients} family={family === "sop" || family === "sow" ? family : null} choice={choice} client={client}
        adding={adding} existing={existing} busy={starting} error={error} note={typed?.reply ?? null}
        onFamily={(f) => { reset(); setFamily(f); if (f === "sow" && templates.length === 1) pick({ kind: "sow", template: templates[0] }); }}
        onPick={pickFrom}
        onClient={(c) => { if (choice) start(choice, c); }}
        onAdding={(a) => { setAdding(a); setError(null); }}
        onAddClient={(legal, short) => { if (choice) addClient(choice, legal, short); }}
        onContinue={() => existing && router.push(`/drafts/sop/s/${existing.session.id}`)}
        onStartNew={() => { if (choice && existing) start(choice, existing.who, true); }}
        onRoute={(t) => route(t)} onRestart={reset}
        after={started && choice?.kind === "sow" && client ? (
          <SowAssistant key={`${choice.template.id}:${client.id}`} template={choice.template} client={client}
            templates={templates}
            opening={catalogue.sow?.rateNotice ? <p className="ml-10 text-xs text-muted">{catalogue.sow.rateNotice}</p> : null} />
        ) : undefined} />
    </div>
  );
}
