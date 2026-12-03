"use client";

import { Check, Copy, Send, UserRound } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState, useTransition } from "react";

import { generateSopSession, inviteSopClient, saveSopAnswers, viewSopSession } from "@/app/sop-actions";
import { Actions, Assistant, ByToggle, primary, reveal, secondary, Typing, type By } from "@/components/draft-chat-ui";
import { SopDiagram } from "@/components/sop-diagram";
import { RoleEdits } from "@/components/sop-role-edits";
import { Checks, Input, Suggestion } from "@/components/sop-editor";
import { SopPreview } from "@/components/sop-preview";
import { CLASS_TEXT, SOURCE_TEXT, type SopEdits, type SopQuestion, type SopRow, type SopSessionView, type SopValue } from "@/lib/sop";
import type { Layout } from "@/lib/sop-layout";

// An SOP being built for one client, one question at a time. The SOP is saved on the server and tied to
// its client from the start: every answer is sent with the client shown here and refused if the SOP
// belongs to another, so one client's answers can never reach another client's SOP. What the client's
// profile already answers is shown once to confirm; every other question is asked in turn, with the
// pack's suggestion offered (never applied). Questions can be sent to the client with a 24-hour
// link; the client's answers come back here, marked as given by the client, and are asked again one at
// a time until a consultant has checked each (the check is saved, so a reload keeps it). An answer that
// a later answer makes incomplete (a new role, say) is asked again once the rest is done. Nothing is
// written by AI.

type Kind = "confirm" | "ask";
type Step = { key: string; section: string; kind: Kind; ids: string[] };
type Given = { value: SopValue; by: By; note: string | null; checked?: boolean };

const SECTIONS = [
  { id: "profile", layers: ["L1", "L2", "L3", "L4"], title: "Company facts" },
  { id: "policies", layers: ["L5"], title: "The client's risk policies" },
  { id: "sop", layers: ["L6"], title: "This SOP" },
];

function kindOf(q: SopQuestion): Kind {
  return q.value !== null && q.source !== "answer" && !q.issue ? "confirm" : "ask";
}

function show(q: SopQuestion): string {
  const v = q.value;
  if (v === null || v === undefined) return "Not answered";
  if (q.type === "bool") return v ? "Yes" : "No";
  if (q.type === "choice") return q.options?.[String(v)] ?? String(v);
  if (q.type === "multi") return (v as string[]).map((x) => q.options?.[x] ?? x).join("; ");
  if (q.type === "table") return `${(v as SopRow[]).length} rows`;
  if (q.type === "roles") {
    const map = v as Record<string, string>;
    return (q.roles ?? []).map((r) => `${r.name}: ${map[r.role] ?? "not given"}`).join("\n");
  }
  if (q.type === "sop_refs") {
    const map = v as Record<string, string>;
    return Object.entries(q.sop_types ?? {}).map(([k, label]) => `${label}: ${map[k] || "not yet written"}`).join("\n");
  }
  return String(v);
}

function Value({ q }: { q: SopQuestion }) {
  if (q.type === "table" && Array.isArray(q.value)) {
    return (
      <table className="mt-0.5 w-full border-collapse text-xs">
        <tbody>
          {(q.value as SopRow[]).map((r, i) => (
            <tr key={i}>{(q.columns ?? []).map((c) => <td key={c.key} className="border border-current/25 px-1.5 py-0.5 align-top">{c.options?.[String(r[c.key])] ?? String(r[c.key] ?? "")}</td>)}</tr>
          ))}
        </tbody>
      </table>
    );
  }
  return <>{show(q)}</>;
}

// The conversation's steps, part by part: one card to confirm what the profile and the pack already
// answer, then each other question in turn.
function buildSteps(questions: SopQuestion[], kinds: Record<string, Kind>): Step[] {
  const steps: Step[] = [];
  for (const s of SECTIONS) {
    const qs = questions.filter((q) => q.visible && s.layers.includes(q.layer));
    const confirm = qs.filter((q) => kinds[q.id] === "confirm");
    if (confirm.length) steps.push({ key: `confirm:${s.id}`, section: s.id, kind: "confirm", ids: confirm.map((q) => q.id) });
    for (const q of qs.filter((x) => kinds[x.id] !== "confirm")) steps.push({ key: q.id, section: s.id, kind: "ask", ids: [q.id] });
  }
  return steps;
}

// What a reopened SOP counts as settled: every answer given (the client's once a consultant has checked
// them), and each confirm card that something after it was answered past (it cannot be passed unconfirmed).
function settledAtOpen(view: SopSessionView, kinds: Record<string, Kind>): string[] {
  const answered = view.questions.filter((q) => q.visible && q.source === "answer" && !unchecked(q, view.session.answers)).map((q) => q.id);
  const steps = buildSteps(view.questions, kinds);
  const lastAnswered = Math.max(-1, ...steps.map((st, i) => (st.ids.some((id) => answered.includes(id)) ? i : -1)));
  const confirmed = steps.filter((st, i) => st.kind === "confirm" && i < lastAnswered).flatMap((st) => st.ids);
  // an optional question before the last answer was skipped (a skip saves nothing): not asked again
  const byId = new Map(view.questions.map((q) => [q.id, q]));
  const skipped = steps.filter((st, i) => i < lastAnswered && st.ids.every((id) => !byId.get(id)?.required))
    .flatMap((st) => st.ids);
  return [...new Set([...answered, ...confirmed, ...skipped])];
}

// UTC, like every other time in the workspace (and the same on the server and in the browser)
const when = (iso: string) => new Date(iso).toLocaleString("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", timeZone: "UTC" }) + " UTC";

// an answer the client gave through its link that no consultant has checked yet
const unchecked = (q: SopQuestion, answers: SopSessionView["session"]["answers"]) =>
  q.source === "answer" && q.by === "client" && !answers[q.id]?.checked;

export function SopChat({ initial, initialLayout }: { initial: SopSessionView; initialLayout: Layout | null }) {
  const [view, setView] = useState(initial);
  const [layout, setLayout] = useState(initialLayout);
  const sessionId = initial.session.id;
  const client = view.client_record;                          // the client never changes for this SOP
  const [kinds, setKinds] = useState<Record<string, Kind>>(() =>
    Object.fromEntries(initial.questions.filter((q) => q.visible).map((q) => [q.id, kindOf(q)])));
  // a reopened SOP starts where it was left; the client's unchecked answers are asked again
  const [done, setDone] = useState<string[]>(() => settledAtOpen(initial, kinds));
  const [order, setOrder] = useState<string[]>([]);
  const [editing, setEditing] = useState<string | null>(null);
  const [opened, setOpened] = useState<string[]>([]);
  const [by, setBy] = useState<By>("consultant");
  const [note, setNote] = useState<{ id: string; text: string } | null>(null);
  const [checking, setChecking] = useState(false);
  const [advancing, setAdvancing] = useState(false);
  const pending = useRef(false);
  const queued = useRef<Record<string, Given>>({});
  // answers given but not yet saved: shown in the answered list until the saved view comes back
  const [unsaved, setUnsaved] = useState<Record<string, SopValue>>({});
  // Continue pressed while the answer is still being saved: it goes on once the save is checked
  const after = useRef<((saved: SopSessionView) => void) | null>(null);
  const [waitingKey, setWaitingKey] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [tab, setTab] = useState<"document" | "flowchart" | "checks">("document");
  const [active, setActive] = useState<string | null>(null);
  const [inviting, setInviting] = useState<{ chosen: string[]; link: string | null; expires: string | null } | null>(null);
  const [copied, setCopied] = useState(false);
  const [busy, startBusy] = useTransition();
  const latest = useRef(0);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const router = useRouter();

  function apply(next: SopSessionView, nextLayout: Layout | null) {
    setView(next);
    setUnsaved({});
    setLayout(nextLayout);
    // an answer the client has just given (or changed) is reviewed again, even if it was settled before
    setDone((prev) => prev.filter((id) => {
      const q = next.questions.find((x) => x.id === id);
      return !q || !unchecked(q, next.session.answers);
    }));
    setKinds((prev) => {
      const add = { ...prev };
      for (const q of next.questions) if (q.visible && !(q.id in add)) add[q.id] = kindOf(q);
      return add;
    });
  }

  useEffect(() => () => {
    latest.current += 1;
    if (timer.current) clearTimeout(timer.current);
  }, []);

  // while the client has an open link, look for its answers every half minute
  const waiting = view.invitation?.status === "open";
  useEffect(() => {
    if (!waiting) return;
    const every = setInterval(async () => {
      if (pending.current) return;
      const res = await viewSopSession(sessionId, client.id);
      if (res.error === undefined && !pending.current) apply(res.view, res.layout);
    }, 30000);
    return () => clearInterval(every);
  }, [waiting, sessionId, client.id]);

  function save(patch: Record<string, Given>) {
    queued.current = { ...queued.current, ...patch };
    setUnsaved((prev) => ({ ...prev, ...Object.fromEntries(Object.entries(patch).map(([id, g]) => [id, g.value])) }));
    pending.current = true;
    setChecking(true);
    setError(null);
    const request = ++latest.current;
    if (timer.current) clearTimeout(timer.current);
    timer.current = setTimeout(async () => {
      const send = queued.current;
      queued.current = {};
      try {
        const res = await saveSopAnswers(sessionId, client.id, send);
        if (res.error !== undefined) { setError(res.error); setUnsaved({}); after.current = null; }
        else if (request === latest.current) {
          apply(res.view, res.layout);
          const then = after.current;
          after.current = null;
          then?.(res.view);
        }
      } catch {
        setError("The answer could not be saved. Try again.");
        setUnsaved({});
        after.current = null;
      } finally {
        if (request === latest.current) {
          pending.current = false;
          setChecking(false);
          setAdvancing(false);
          setWaitingKey(null);
        }
      }
    }, 350);
  }

  const questions = new Map(view.questions.map((q) => [q.id, q]));
  const steps = buildSteps(view.questions, kinds);
  const withClient = new Set(waiting ? view.invitation!.questions : []);
  const settled = (s: Step) => s.ids.every((id) => done.includes(id));
  const sentAway = (s: Step) => s.ids.every((id) => withClient.has(id) && questions.get(id)?.value === null);
  // settled, but a later answer left it incomplete (e.g. a policy added a role that has no title yet)
  const flagged = (s: Step) => settled(s) && s.ids.some((id) => !!questions.get(id)?.issue);
  const next = steps.find((s) => !settled(s) && !sentAway(s)) ?? steps.find((s) => flagged(s) && !sentAway(s));
  const shownKeys = [...new Set([...order, ...steps.filter((s) => settled(s)).map((s) => s.key)])];
  const history = shownKeys.map((k) => steps.find((s) => s.key === k))
    .filter((s): s is Step => !!s && settled(s) && s.key !== next?.key);
  const editable = view.session.can_edit;

  function settle(step: Step) {
    setAdvancing(pending.current);
    setDone((prev) => [...new Set([...prev, ...step.ids])]);
    setOrder((prev) => (prev.includes(step.key) ? prev : [...prev, step.key]));
    setEditing(null);
    setNote(null);
    reveal("sop-current");
  }
  // changes to roles and steps, made on the flowchart: one recorded value; a role of the pack is renamed
  // through the roles answer (the client's titles)
  function saveEdits(next: SopEdits) {
    save({ procedure_edits: { value: next as unknown as SopValue, by: "consultant", note: null } });
  }
  function renameRole(role: string, title: string) {
    const current = (questions.get("roles")?.value ?? {}) as Record<string, string>;
    save({ roles: { value: { ...current, [role]: title } as unknown as SopValue, by: "consultant", note: null } });
  }
  function answer(q: SopQuestion, value: SopValue, step?: Step) {
    // a note belongs to whoever gave the answer (and the API drops the client link's note from any change here)
    const prev = view.session.answers[q.id];
    const keep = note?.id === q.id ? note.text : prev?.by === by ? prev.note ?? null : null;
    save({ [q.id]: { value, by, note: keep || null } });
    if (step) settle(step);
  }
  // Continue: now, or as soon as the answer being saved is checked (never past an answer with a problem)
  function proceed(step: Step, q: SopQuestion, fromClient: boolean) {
    if (fromClient) {   // the client's answer, checked by the consultant: it stays the client's
      save({ [q.id]: { value: q.value, by: "client", note: null, checked: true } });
      settle(step);
      return;
    }
    if (!checking) {
      if (note?.id === q.id) answer(q, q.value);
      settle(step);
      return;
    }
    setWaitingKey(step.key);
    after.current = (saved) => {
      const fresh = saved.questions.find((x) => x.id === q.id);
      if (!fresh || fresh.value === null || fresh.issue) return;   // the problem shows on the card
      if (unchecked(fresh, saved.session.answers)) save({ [q.id]: { value: fresh.value, by: "client", note: null, checked: true } });
      settle(step);
    };
  }
  function pick(id: string) {
    const step = steps.find((s) => s.ids.includes(id));
    if (!step) return;
    if (settled(step)) setEditing(step.key);
    reveal(`turn-${step.key}`);
  }
  function generate() {
    startBusy(async () => {
      const out = await generateSopSession(sessionId, client.id);
      if (out.error !== undefined) setError(out.error);
      else router.push(`/drafts/${out.seq}`);
    });
  }
  function openInvite() {
    // suggested: the company facts and the client's own decisions that are not answered yet
    const chosen = view.questions.filter((q) => q.visible && q.value === null && (q.policy || ["L1", "L2", "L3", "L4"].includes(q.layer))).map((q) => q.id);
    setInviting({ chosen, link: null, expires: null });
    setCopied(false);
  }
  function createInvite() {
    if (!inviting) return;
    startBusy(async () => {
      const out = await inviteSopClient(sessionId, client.id, inviting.chosen);
      if (out.error !== undefined) { setError(out.error); return; }
      setInviting({ ...inviting, link: `${window.location.origin}/respond/${out.token}`, expires: out.expires_at });
      // the questions sent are the client's from now on: stop asking them here straight away
      setView((v) => ({ ...v, invitation: { questions: inviting.chosen, created_at: new Date().toISOString(), expires_at: out.expires_at,
        submitted_at: null, created_by_name: "you", status: "open" } }));
      const res = await viewSopSession(sessionId, client.id);
      if (res.error === undefined) apply(res.view, res.layout);
    });
  }

  // one line of help per part, shown with that part's questions
  const help: Record<string, string> = {
    profile: `${client.short_name}'s company facts decide which requirements and which text apply.`,
    policies: "The client's own decisions. Suggestions are industry practice, not SME-validated.",
    sop: "",
  };
  const parts = SECTIONS.map((sec) => {
    const ids = steps.filter((st) => st.section === sec.id).flatMap((st) => st.ids);
    return { ...sec, ids, answered: ids.filter((id) => done.includes(id) && !questions.get(id)?.issue).length,
      toCheck: ids.filter((id) => { const q = questions.get(id); return !!q && unchecked(q, view.session.answers); }).length };
  }).filter((sec) => sec.ids.length);
  const eyebrow = (step: Step) => {
    const part = parts.find((sec) => sec.id === step.section);
    if (!part) return null;
    const text = step.kind === "confirm" ? `${part.title} · ${step.ids.length} to confirm`
      : `${part.title} · question ${part.ids.indexOf(step.ids[0]) + 1} of ${part.ids.length}`;
    return <p className="text-xs font-semibold text-faint">{text}</p>;
  };

  // a question card (a plain function, not a component: inputs keep their focus while saving)
  function turn(step: Step, live: boolean) {
    const qs = step.ids.map((id) => questions.get(id)).filter((q): q is SopQuestion => !!q);
    const again = live && flagged(step);
    const open = editable && (editing === step.key || (live && (opened.includes(step.key) || (again && step.kind === "confirm"))));
    const top = (
      <>
        {eyebrow(step)}
        {live && help[step.section] && !again && <p className="text-sm text-muted">{help[step.section]}</p>}
        {again && <p className="text-sm font-medium text-wait-text">A later answer changed what this question needs. Check it again.</p>}
      </>
    );
    if (step.kind === "confirm") {
      return (
        <Assistant id={`turn-${step.key}`} className="max-w-none">
          {top}
          <h3 className="text-strong">
            {step.section === "profile" ? `What ${client.short_name}'s profile says` : "What follows from the profile and standard practice"}
          </h3>
          <dl className="grid gap-x-4 gap-y-2 text-sm sm:grid-cols-[minmax(0,14rem)_minmax(0,1fr)]">
            {qs.map((q) => (
              <div key={q.id} className="contents">
                <dt className="text-muted">{q.text}</dt>
                <dd className="whitespace-pre-line font-medium text-strong">
                  {show(q)}
                  {q.source && <span className="ml-1.5 rounded bg-sunken px-1.5 py-0.5 text-xs font-normal text-muted">{q.source === "answer" && q.by === "client" ? "Given by the client" : SOURCE_TEXT[q.source]}</span>}
                </dd>
              </div>
            ))}
          </dl>
          {open ? (
            <>
              <div className="flex flex-col divide-y divide-line-soft rounded-lg border border-line-soft">
                {qs.map((q) => (
                  <div key={q.id} className="p-3">
                    <p className="mb-1.5 text-sm font-medium text-strong">{q.text}</p>
                    <Input q={q} onValue={(v) => answer(q, v)} />
                    {q.issue && <p className="mt-1 text-sm font-medium text-fail-text">{q.issue}</p>}
                  </div>
                ))}
              </div>
              <Actions>
                <button type="button" className={primary} disabled={checking || qs.some((q) => q.issue)} onClick={() => settle(step)}>Done</button>
              </Actions>
            </>
          ) : live && editable ? (
            <Actions>
              <button type="button" className={primary} disabled={checking} onClick={() => settle(step)}>Confirm</button>
              <button type="button" className={secondary} onClick={() => setOpened((p) => [...p, step.key])}>Change something</button>
            </Actions>
          ) : null}
        </Assistant>
      );
    }
    const q = qs[0];
    if (!q) return null;
    const offered = q.default && q.default.mode === "offer" && q.value === null && !opened.includes(step.key);
    const chips = q.type === "choice" || q.type === "bool";
    const fromClient = unchecked(q, view.session.answers);
    return (
      <Assistant id={`turn-${step.key}`} className="max-w-none">
        {top}
        <h3 className="text-strong">
          {q.text}
          {!q.required && <span className="text-base font-normal text-muted"> (optional)</span>}
          {q.policy && <span className="ml-2 inline-block rounded-full bg-sunken px-2 py-0.5 align-middle text-xs font-semibold text-muted">Client&apos;s decision</span>}
        </h3>
        {live && fromClient && <p className="text-sm font-medium text-ok-text">The client answered this. Check it, then continue.</p>}
        {q.help && (live || open) && <p className="text-sm text-muted">{q.help}</p>}
        {editable && (live || open) && (offered ? (
          <div className="flex flex-col gap-2 overflow-hidden rounded-lg border border-line">
            <p className="border-b border-line bg-page px-3 py-2 text-sm font-semibold text-body">
              Suggestion · {CLASS_TEXT[q.default!.class] ?? q.default!.class}
            </p>
            <div className="px-3 text-sm">
              {q.default!.note && <p className="text-xs text-muted">{q.default!.note}</p>}
              <Suggestion q={q} />
            </div>
            <div className="flex flex-wrap items-center gap-2 px-3 pb-3">
              <button type="button" className={primary} disabled={checking} onClick={() => answer(q, q.default!.value, step)}>Use the suggestion</button>
              <button type="button" className={secondary} onClick={() => setOpened((p) => [...p, step.key])}>Enter the client&apos;s own</button>
            </div>
          </div>
        ) : (
          <>
            {fromClient && live && <div className="whitespace-pre-line rounded-lg bg-page p-2.5 text-sm text-strong"><Value q={q} /></div>}
            {/* picking an option answers it, also over the client's answer (it is then the consultant's) */}
            <Input q={q} onValue={(v) => answer(q, v, chips && !open ? step : undefined)} />
            {q.issue && q.value !== null && <p className="text-sm font-medium text-fail-text">{q.issue}</p>}
            {note?.id === q.id && (
              <input aria-label="Note on this answer" autoFocus placeholder="Note, e.g. client email of 3 March" value={note.text}
                onChange={(e) => setNote({ id: q.id, text: e.target.value })}
                className="h-10 rounded-lg border border-line-strong px-3 text-sm" />
            )}
            {(!chips || open || fromClient) && (
              <Actions>
                {/* a client answer being edited (saving) is the consultant's from now on: it continues like any other */}
                <button type="button" className={primary}
                  disabled={waitingKey === step.key || (!checking && (q.value === null || !!q.issue))}
                  onClick={() => proceed(step, q, fromClient && !checking)}>
                  {waitingKey === step.key ? "Saving…" : fromClient && !checking ? "Looks right, continue" : open ? "Done" : "Continue"}
                </button>
                {!q.required && q.value === null && !open && (
                  <button type="button" className={secondary} onClick={() => settle(step)}>Skip</button>
                )}
              </Actions>
            )}
          </>
        ))}
        {editable && (live || open) && (
          <div className="mt-1 flex flex-wrap items-center gap-x-5 gap-y-2 border-t border-line-soft pt-3">
            <ByToggle by={by} onBy={setBy} />
            {note?.id !== q.id && !offered && (
              <button type="button" className="text-xs font-semibold text-brand-text hover:underline"
                onClick={() => setNote({ id: q.id, text: view.session.answers[q.id]?.note ?? "" })}>
                Add a note
              </button>
            )}
          </div>
        )}
      </Assistant>
    );
  }

  const issues = view.issues;
  const warnings = view.warnings;
  // the same split the generated draft shows: PQP proposals to confirm with the client, then other points
  const proposals = warnings.filter((w) => w.code === "Q-policy").length;
  const others = warnings.length - proposals;
  const toConfirm = [
    proposals ? `${proposals} answer${proposals === 1 ? "" : "s"} to confirm with the client` : "",
    others ? `${others} other point${others === 1 ? "" : "s"} to check` : "",
  ].filter(Boolean).join(" and ");
  const selected = view.procedure.nodes.find((n) => n.id === active);
  const laneLabel = new Map(view.procedure.lanes.map((l) => [l.id, l.label]));
  const inv = view.invitation;
  const sections = SECTIONS.map((s) => ({ ...s, qs: view.questions.filter((q) => q.visible && s.layers.includes(q.layer)) }));
  const generated = !!view.session.draft_seq;
  const currentPart = next?.section ?? null;
  const pickButton = "font-semibold text-brand-text hover:underline";
  return (
    <div className="flex flex-col gap-5">
      {/* whose SOP this is, where it stands, and the client link */}
      <div className="flex flex-wrap items-center gap-3">
        <span className={`inline-flex h-8 items-center gap-1.5 rounded-full px-3 text-sm font-semibold ${client.status === "confirmed" ? "bg-ok-bg text-ok-text" : "bg-wait-bg text-wait-text"}`}>
          <UserRound aria-hidden className="size-4" />
          {client.legal_name} · in the client library
        </span>
        <span className="ml-auto text-sm text-muted" aria-live="polite">{checking ? "Saving…" : `Saved ${when(view.session.updated_at)}`}</span>
        {editable && !generated && (
          <button type="button" onClick={openInvite} className={`${secondary} gap-2`}>
            <Send aria-hidden className="size-4" /> Ask the client
          </button>
        )}
      </div>

      {inviting && (
        <Assistant className="max-w-none">
          {inviting.link ? (
            <>
              <h3 className="text-strong">Link for {client.short_name}</h3>
              <div className="flex items-center gap-2 rounded-lg bg-page p-2">
                <code className="min-w-0 flex-1 truncate text-xs text-strong">{inviting.link}</code>
                <button type="button" className={secondary} onClick={async () => { await navigator.clipboard.writeText(inviting.link!); setCopied(true); }}>
                  {copied ? <><Check aria-hidden className="mr-1 inline size-3.5" />Copied</> : <><Copy aria-hidden className="mr-1 inline size-3.5" />Copy</>}
                </button>
              </div>
              <p className="text-sm text-muted">
                Send this from your own email. It opens these {inviting.chosen.length} questions until {when(inviting.expires!)}.
                Copy it now: it is not shown again.
              </p>
              <Actions><button type="button" className={secondary} onClick={() => setInviting(null)}>Close</button></Actions>
            </>
          ) : (
            <>
              <h3 className="text-strong">Which questions should {client.short_name} answer?</h3>
              <p className="text-sm text-muted">Suggested: the company facts and the client&apos;s own decisions not answered yet. The client sees only these.</p>
              <div className="flex max-h-80 flex-col gap-3 overflow-y-auto rounded-lg border border-line-soft p-3">
                {sections.filter((s) => s.qs.length).map((s) => (
                  <fieldset key={s.id}>
                    <legend className="text-xs font-semibold text-faint">{s.title}</legend>
                    {s.qs.map((q) => (
                      <label key={q.id} className="mt-1 flex items-start gap-2 text-sm text-body">
                        <input type="checkbox" className="mt-1" checked={inviting.chosen.includes(q.id)}
                          onChange={(e) => setInviting({ ...inviting, chosen: e.target.checked ? [...inviting.chosen, q.id] : inviting.chosen.filter((x) => x !== q.id) })} />
                        <span>{q.text}{q.value !== null && <span className="text-xs text-muted"> (answered)</span>}</span>
                      </label>
                    ))}
                  </fieldset>
                ))}
              </div>
              <Actions>
                <button type="button" className={primary} disabled={busy || !inviting.chosen.length} onClick={createInvite}>
                  Create a 24-hour link ({inviting.chosen.length})
                </button>
                <button type="button" className={secondary} onClick={() => setInviting(null)}>Cancel</button>
              </Actions>
            </>
          )}
        </Assistant>
      )}
      {inv && !inviting?.link && (
        <p className={`rounded-lg px-4 py-3 text-sm font-medium ${inv.status === "answered" ? "bg-ok-bg text-ok-text" : inv.status === "open" ? "bg-wait-bg text-wait-text" : "bg-sunken text-muted"}`} aria-live="polite">
          {inv.status === "open" && `Waiting for ${client.short_name} to answer ${inv.questions.length} question${inv.questions.length === 1 ? "" : "s"} (link sent by ${inv.created_by_name}, works until ${when(inv.expires_at)}). Their answers appear here.`}
          {inv.status === "answered" && `${client.short_name} sent their answers on ${when(inv.submitted_at!)}. Review each one below.`}
          {inv.status === "expired" && `The link sent on ${when(inv.created_at)} expired before ${client.short_name} sent their answers. Use "Ask the client" for a new link.`}
        </p>
      )}

      {/* the three parts of the SOP's questions, and how far each has got */}
      <ol aria-label="Parts" className={`grid gap-2 ${parts.length === 3 ? "sm:grid-cols-3" : parts.length === 2 ? "sm:grid-cols-2" : ""}`}>
        {parts.map((part, i) => {
          const complete = part.answered === part.ids.length;
          const current = part.id === currentPart;
          return (
            <li key={part.id} aria-current={current ? "step" : undefined}
              className={`flex flex-col gap-1.5 rounded-lg bg-card px-4 py-3 ${current ? "border-2 border-brand" : "border border-line"}`}>
              <span className="text-sm font-semibold text-strong">{i + 1} · {part.title}</span>
              <span className={`text-xs font-medium ${complete ? "text-ok-text" : current ? "text-brand-text" : "text-muted"}`}>
                {complete ? `Done · ${part.ids.length} of ${part.ids.length}` : part.answered ? `${part.answered} of ${part.ids.length} answered` : `Not started · ${part.ids.length} question${part.ids.length === 1 ? "" : "s"}`}
                {!complete && part.toCheck > 0 && ` · ${part.toCheck} from the client to check`}
              </span>
              <span aria-hidden className="h-1 overflow-hidden rounded-full bg-line">
                <span className={`block h-full rounded-full ${complete ? "bg-ok" : "bg-brand"}`} style={{ width: `${(part.answered / part.ids.length) * 100}%` }} />
              </span>
            </li>
          );
        })}
      </ol>

      <div className="grid items-start gap-6 xl:grid-cols-[minmax(0,0.95fr)_minmax(0,1.05fr)]">
        <section aria-label="Questions" className="flex min-w-0 flex-col gap-4">
          {generated ? (
            <Assistant className="max-w-none">
              <h3 className="text-strong">This SOP has been generated.</h3>
              <Link href={`/drafts/${view.session.draft_seq}`} className={`${primary} w-fit`}>Open the draft</Link>
            </Assistant>
          ) : advancing ? <Typing text="Saving" /> : next ? (
            <div id="sop-current" key={next.key} className="scroll-mt-6">{turn(next, true)}</div>
          ) : (
            <Assistant id="sop-current" className="max-w-none">
              {waiting && <p className="text-sm text-muted">The questions sent to {client.short_name} are still open.</p>}
              {view.ready ? (
                <>
                  <h3 className="text-strong">Every question is answered.</h3>
                  {warnings.length > 0 && <p className="text-sm text-muted">The draft lists {toConfirm} for the QP reviewer.</p>}
                </>
              ) : (
                <>
                  <h3 className="text-strong">{waiting ? "Meanwhile, these stop the draft:" : "These stop the draft:"}</h3>
                  <ul className="list-disc space-y-1 pl-5 text-sm">
                    {issues.map((i, k) => (
                      <li key={k}>
                        {i.where && steps.some((st) => st.ids.includes(i.where!))
                          ? <button type="button" className={pickButton} onClick={() => pick(i.where!)}>{i.label}</button>
                          : <span className="font-semibold text-strong">{i.label}</span>}: {i.message}
                      </li>
                    ))}
                  </ul>
                </>
              )}
            </Assistant>
          )}
          {error && <p role="alert" className="rounded-lg bg-fail-bg px-3 py-2 text-sm text-fail-text">{error}</p>}

          {/* what is answered so far, by part; any answer can be changed */}
          {history.length > 0 && (
            <div className="flex flex-col gap-2">
              <h3 className="text-strong">Answered</h3>
              {parts.map((part) => {
                const answered = history.filter((st) => st.section === part.id);
                if (!answered.length) return null;
                return (
                  <details key={part.id} open={part.id === currentPart || answered.some((st) => st.key === editing)}
                    className="rounded-card border border-line bg-card px-4 py-1">
                    <summary className="flex min-h-11 cursor-pointer items-center justify-between gap-2 text-sm font-semibold text-strong">
                      {part.title}
                      <span className="text-xs font-normal text-muted">{part.answered} answered</span>
                    </summary>
                    <ul className="divide-y divide-line-soft pb-2">
                      {answered.map((st) => {
                        if (editing === st.key) return <li key={st.key} className="py-2">{turn(st, false)}</li>;
                        const qs = st.ids.map((id) => questions.get(id)).filter((q): q is SopQuestion => !!q)
                          .map((q) => (q.id in unsaved ? { ...q, value: unsaved[q.id] } : q));
                        return qs.map((q, n) => (
                          <li key={q.id} id={n === 0 ? `turn-${st.key}` : undefined}
                            className="grid scroll-mt-6 items-baseline gap-x-3 gap-y-0.5 py-2.5 text-sm sm:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)_auto]">
                            <span className="text-body">{q.text}</span>
                            <span className="min-w-0 whitespace-pre-line break-words font-medium text-strong">
                              {q.value === null ? <span className="font-normal text-faint">Skipped</span> : q.type === "table" ? show(q) : <Value q={q} />}
                              {q.source === "answer" && q.by === "client" && <span className="ml-1.5 rounded-full bg-brand-soft px-2 py-0.5 text-xs font-semibold text-brand-text">Given by the client</span>}
                            </span>
                            {editable && n === 0 ? (
                              <button type="button" className={`${pickButton} text-xs`} onClick={() => setEditing(st.key)}>Change</button>
                            ) : <span />}
                          </li>
                        ));
                      })}
                    </ul>
                  </details>
                );
              })}
            </div>
          )}
        </section>

        <section aria-label="Draft" className="flex min-w-0 flex-col gap-3 xl:sticky xl:top-4 xl:max-h-[calc(100vh-7rem)] xl:overflow-y-auto">
          <div role="tablist" aria-label="Draft views" className="flex flex-wrap gap-x-6 border-b border-line">
            {([["document", "Document"], ["flowchart", "Flowchart"], ["checks", "Checks"]] as const).map(([id, label]) => (
              <button key={id} type="button" role="tab" aria-selected={tab === id} onClick={() => setTab(id)}
                className={`-mb-px inline-flex h-11 items-center gap-2 border-b-2 text-sm ${tab === id ? "border-brand font-semibold text-brand-text" : "border-transparent font-medium text-muted hover:text-strong"}`}>
                {label}
                {id === "checks" && issues.length > 0 && <span className="inline-flex h-5 items-center rounded-full bg-wait-bg px-2 text-xs font-semibold text-wait-text">{issues.length}</span>}
              </button>
            ))}
          </div>
          {tab === "document" && (
            <SopPreview blocks={view.preview} stamp="DRAFT · NOT APPROVED" onPick={pick} onStep={setActive} activeNode={active} />
          )}
          {tab === "flowchart" && (layout ? (
            <>
              <SopDiagram procedure={view.procedure} layout={layout} active={active} onSelect={setActive} height={480} />
              <div className="rounded-card border border-line bg-card p-4 text-sm" aria-live="polite">
                {selected ? (
                  <>
                    <p className="font-semibold text-strong">{selected.step ? `Step ${selected.step}` : selected.kind === "start" ? "Start" : "End"} · {laneLabel.get(selected.lane)}</p>
                    <p className="mt-1 text-body">{selected.text}</p>
                  </>
                ) : (
                  <p className="text-muted">Select a step to read it in full. Lanes are the client&apos;s roles; dashed lines loop back.</p>
                )}
                <div className="mt-3">
                  <RoleEdits procedure={view.procedure} selected={selected} editable={editable && !generated} busy={checking} savesToProfile={client.source === "library"}
                    onEdits={(next) => saveEdits(next)} onRename={(role, title) => renameRole(role, title)} />
                </div>
              </div>
            </>
          ) : (
            <p className="rounded-card border border-dashed border-line-strong bg-card p-4 text-sm text-muted">
              The flowchart is drawn once the client&apos;s levels of formality are answered.
            </p>
          ))}
          {tab === "checks" && <Checks evaluation={view} onPick={pick} />}
        </section>
      </div>

      {/* what stops the draft, and Generate: always in reach */}
      <div className="sticky bottom-3 z-20 flex flex-wrap items-center justify-between gap-3 rounded-card border border-line bg-card px-5 py-3 shadow-lift">
        <p className="text-sm text-body" aria-live="polite">
          {generated ? "Generated and sent for QP review."
            : view.ready ? (warnings.length ? `Ready to generate. ${toConfirm[0].toUpperCase()}${toConfirm.slice(1)} go with the draft.` : "Ready to generate.")
              : <><strong className="text-wait-text">{issues.length} item{issues.length === 1 ? "" : "s"}</strong> stop the draft. <button type="button" className={pickButton} onClick={() => setTab("checks")}>Show them</button></>}
        </p>
        {generated ? (
          <Link href={`/drafts/${view.session.draft_seq}`} className={primary}>Open the draft</Link>
        ) : editable && (
          <button type="button" className={primary} disabled={!view.ready || busy || checking} onClick={generate}>
            {busy ? "Generating…" : "Generate Word draft"}
          </button>
        )}
      </div>
    </div>
  );
}
