import { Ban, CircleCheck, CircleX, Clock, Search, type LucideIcon } from "lucide-react";
import Link from "next/link";

import { DisclosureSummary } from "@/components/icons";
import { PackButton } from "@/components/pack-button";
import { Tabs } from "@/components/tabs";
import { AskTeamForm } from "@/components/team-forms";
import { ByBadge, CheckList, CitationChip, Citations, formatTime, Code, Pill, TONE_PILL } from "@/components/ui";
import type { Gate, Outcome, PackSection, RunDetail } from "@/lib/api";
import { GATE_PLAIN, plainReasons, STATUS } from "@/lib/plain";

const ANSWER_ICON: Record<Outcome, LucideIcon> = {
  released: CircleCheck,
  not_found: Search,
  held: Clock,
  approved: CircleCheck,
  rejected: CircleX,
  refused: Ban,
};

const NEXT: Record<Outcome, string> = {
  released: "Read the answer below or open its sources.",
  not_found: "Try a more specific question or send it to the responsible team.",
  held: "The approved answer will appear here after the Qualified Person signs.",
  approved: "The Qualified Person signed this answer for use.",
  rejected: "The draft was rejected. See the reviewer’s reason below.",
  refused: "See why the assistant could not answer below.",
};

function TabHeading({ children }: { children: React.ReactNode }) {
  return <h3 className="text-strong">{children}</h3>;
}

// One answer: a plain status line and the answer first; the proof one click away in tabs.
export function AnswerCard({ run, viewerId }: { run: RunDetail; viewerId: string }) {
  const status = STATUS[run.outcome];
  const StatusIcon = ANSWER_ICON[run.outcome];
  const isRequester = viewerId === run.requested_by.id;
  const citations = run.answer?.citations ?? [];
  const passed = run.checks.filter((c) => c.status === "pass" || c.status === "fixed").length;
  const counted = run.checks.filter((c) => c.status !== "skip").length;

  return (
    <article className="overflow-hidden rounded-card border border-line bg-card shadow-card">
      <header className={`px-5 py-3 sm:px-6 ${TONE_PILL[status.tone]}`}>
        <p className="flex items-center gap-2 font-semibold">
          <StatusIcon aria-hidden="true" className="size-4 shrink-0" /> {status.title}
        </p>
        <p className="mt-1 text-sm">
          {run.team_input?.status === "waiting"
            ? `Waiting for ${run.team_input.team.name} to reply.`
            : run.team_input
              ? `${run.team_input.team.name} replied. See their answer below.`
              : NEXT[run.outcome]}
        </p>
      </header>
      <div className="flex flex-col gap-4 px-5 pb-5 pt-4 sm:px-6">
        <AnswerTab run={run} isRequester={isRequester} />
        {(citations.length > 0 || run.rule_sources.length > 0) && (
          <details className="rounded-lg border border-line-soft px-3 py-2">
            <DisclosureSummary className="text-sm font-semibold text-brand-text">
              View source quotes ({citations.length || run.rule_sources.length})
            </DisclosureSummary>
            <div className="pt-3"><SourcesTab run={run} /></div>
          </details>
        )}
        <details className="rounded-lg border border-line-soft px-3 py-2">
          <DisclosureSummary className="text-sm font-semibold text-brand-text">Checks and audit details</DisclosureSummary>
          <div className="pt-3">
            <Tabs items={[
              { id: "checks", label: "Checks", count: counted || undefined, content: <ChecksTab run={run} passed={passed} counted={counted} /> },
              { id: "trace", label: "Processing steps", content: <TraceTab run={run} /> },
              { id: "record", label: "Audit history", content: <RecordTab run={run} /> },
            ]} />
          </div>
        </details>
      </div>
    </article>
  );
}

function Reasons({ run, title }: { run: RunDetail; title: string }) {
  const reasons = plainReasons(run.reasons);
  if (!reasons.length) return null;
  return (
    <div className="rounded-xl bg-page p-4">
      <p className="text-sm font-semibold text-strong">{title}</p>
      <ul className="mt-1.5 flex list-disc flex-col gap-1 pl-5 text-sm text-body">
        {reasons.map((r) => <li key={r}>{r}</li>)}
      </ul>
    </div>
  );
}

function AnswerTab({ run, isRequester }: { run: RunDetail; isRequester: boolean }) {
  const a = run.answer;
  const citations = a?.citations ?? [];
  return (
    <div className="flex flex-col gap-4">
      {run.outcome === "rejected" && (
        <p className="text-base leading-relaxed text-body">
          A QP reviewer rejected the draft, so it was never released{run.review?.reason ? `. Their reason: “${run.review.reason}”` : "."}
        </p>
      )}
      {run.outcome === "refused" && (
        <p className="text-base leading-relaxed text-body">
          {run.rule_sources.length > 0 || run.tier === "T3"
            ? "The assistant can tell you what a procedure or record says, but it can't make this decision."
            : "The draft answer didn't pass the automatic checks, so it isn't shown."}
        </p>
      )}
      {a && (
        <div className="flex flex-col gap-3">
          {a.withheld && (
            <p className="w-fit rounded-md bg-wait-bg px-2 py-1 text-xs font-semibold text-wait-text">
              Draft, not yet approved · only eligible QP reviewers and auditors can see it
            </p>
          )}
          {a.sections && run.pack ? <PackSections subject={run.pack.subject} sections={a.sections} />
            : <p className="text-lg leading-relaxed text-strong">{a.text}</p>}
          {a.notices?.map((n) => (
            <p key={n} className="rounded-lg bg-brand-soft px-3 py-2 text-sm text-brand-text">{n}</p>
          ))}
          {citations.length > 0 && (
            <div className="flex flex-col gap-1.5 text-sm">
              <span className="text-faint">Sources</span>
              <ul className="flex flex-col gap-1.5">
                {citations.map((c) => (
                  <li key={c.n} className="flex flex-wrap items-center gap-x-2 gap-y-1">
                    <span className="text-xs font-semibold text-faint">[{c.n}]</span>
                    <CitationChip c={c} />
                    {c.title && <span className="text-muted">{c.title}</span>}
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}
      {run.review && <p className="text-sm text-muted">{run.review.signature}</p>}
      {run.outcome === "not_found" && !run.team_input && (
        <p className="text-sm text-muted">
          Try naming the document (for example SOP-QA-110), or check that the question is about an engagement you work on.
        </p>
      )}
      <TeamInputBox run={run} isRequester={isRequester} />
      {run.outcome === "held" && <Reasons run={run} title="Why QP review is required" />}
      {run.outcome === "refused" && <Reasons run={run} title="Why it can't be answered" />}
      {run.pack_offer && isRequester && <PackButton deviation={run.pack_offer} chatId={run.chat.id} />}
    </div>
  );
}

const PACK_HEADINGS: Record<PackSection["section"], string> = {
  subject: "What the record says",
  similar_case: "Similar earlier deviations",
  earlier_cause: "Causes found before, in closed records",
  earlier_capa: "CAPAs taken before",
  procedure: "What the procedures require",
};

// An investigation pack: what the records and procedures say, grouped for the investigator. No conclusion.
function PackSections({ subject, sections }: { subject: string; sections: PackSection[] }) {
  const has = (s: PackSection["section"]) => sections.some((x) => x.section === s);
  return (
    <div className="flex flex-col gap-4">
      <p className="text-sm text-muted">
        Investigation pack for <span className="font-semibold text-strong">{subject}</span>. It collects what the records
        and procedures say. It does not decide the root cause, the classification or the CAPA: the investigator does.
      </p>
      {sections.map((s) => (
        <section key={s.section} className="flex flex-col gap-1.5">
          <h4 className="text-strong">{s.section === "subject" ? `What ${subject} records` : PACK_HEADINGS[s.section]}</h4>
          <ul className="flex list-disc flex-col gap-1 pl-5 text-base leading-relaxed text-body">
            {s.items.map((item, i) => <li key={i}>{item.text} <span className="text-xs font-semibold text-faint">[{item.n}]</span></li>)}
          </ul>
        </section>
      ))}
      {!has("similar_case") && !has("earlier_cause") && (
        <p className="rounded-lg bg-sunken px-3 py-2 text-sm text-muted">
          No earlier closed deviation of the same kind was found in the records you can see, so there are no earlier causes to show.
        </p>
      )}
    </div>
  );
}

// A question the approved documents could not answer, put to the team that owns that kind of document.
function TeamInputBox({ run, isRequester }: { run: RunDetail; isRequester: boolean }) {
  const t = run.team_input;
  if (t) {
    return (
      <div className="rounded-xl border border-line-soft p-4">
        <p className="text-sm font-semibold text-strong">{t.answer ? `Answer from ${t.team.name}` : `Sent to ${t.team.name}`}</p>
        <p className="mt-1 text-sm text-muted">“{t.question}”</p>
        {t.answer ? (
          <>
            <p className="mt-3 text-base leading-relaxed text-strong">{t.answer.text}</p>
            <p className="mt-2 text-xs text-faint">
              Answered by {t.answer.by_name ?? t.answer.by} · {formatTime(t.answer.recorded_at)}. The team&apos;s own answer: not from an approved document, so not checked automatically.
            </p>
          </>
        ) : (
          <p className="mt-2 text-sm text-wait-text">Waiting for a reply. The question and the reply are both saved in the audit trail.</p>
        )}
      </div>
    );
  }
  if (!isRequester || run.outcome !== "not_found") return null;
  return (
    <div className="rounded-xl bg-page p-4">
      <p className="text-sm font-semibold text-strong">Ask a team</p>
      <p className="mb-3 mt-1 text-sm text-muted">
        The documents don&apos;t cover this. You can ask the team responsible; their reply appears here.
      </p>
      <AskTeamForm askSeq={run.seq} question={run.standalone_question ?? run.question} />
    </div>
  );
}

function SourcesTab({ run }: { run: RunDetail }) {
  const citations = run.answer?.citations ?? [];
  if (citations.length) {
    return (
      <div className="flex flex-col gap-4">
        <TabHeading>Quoted from these documents</TabHeading>
        <Citations citations={citations} />
        <p className="text-xs text-faint">Only approved versions in force are quoted, and every quote was checked word for word.</p>
      </div>
    );
  }
  if (run.rule_sources.length) {
    return (
      <div className="flex flex-col gap-4">
        <TabHeading>The documents behind this rule</TabHeading>
        <p className="text-sm text-body">
          These source passages explain the restriction shown above.
        </p>
        <Citations citations={run.rule_sources} />
      </div>
    );
  }
  return (
    <p className="text-sm text-muted">
      {run.outcome === "held" ? "The sources are shown together with the answer once the QP reviewer has signed it." : "No document was quoted."}
    </p>
  );
}

function ChecksTab({ run, passed, counted }: { run: RunDetail; passed: number; counted: number }) {
  if (!run.checks.length) {
    return <p className="text-sm text-muted">No checks ran: the question was stopped before the AI drafted anything.</p>;
  }
  return (
    <div className="flex flex-col gap-3">
      <TabHeading>Automatic checks on this answer</TabHeading>
      <p className="text-sm text-body">
        <span className="font-semibold text-strong">{passed} of {counted}</span> checks passed. The checks are ordinary code, not AI (rule set <Code>{run.ruleset.version}</Code>).
      </p>
      <CheckList checks={run.checks} />
      {run.checks.some((c) => c.detail === null) && (
        <p className="text-xs text-faint">Details quote the draft, so only eligible QP reviewers and auditors see them until it is released.</p>
      )}
    </div>
  );
}

function TraceTab({ run }: { run: RunDetail }) {
  return (
    <ol className="relative flex flex-col gap-4 border-l-2 border-line-soft pl-5">
      {run.trace.map((g) => {
        const plain = GATE_PLAIN[g.gate];
        return (
          <li key={g.n} className="relative">
            <span className="absolute -left-[27px] top-0.5 flex h-5 w-5 items-center justify-center rounded-full bg-ink text-xs font-semibold text-white">
              {g.n}
            </span>
            <div className="flex flex-wrap items-center gap-2">
              <p className="font-semibold text-strong">{plain?.title ?? g.gate}</p>
              <ByBadge by={g.by} model={g.llm?.model} />
              <span className="text-xs text-faint">{g.result}</span>
            </div>
            <p className="text-sm text-muted">{plain?.what}</p>
            <GateDetail gate={g} />
          </li>
        );
      })}
    </ol>
  );
}

function GateDetail({ gate: g }: { gate: Gate }) {
  const small = "mt-1 text-xs text-muted";
  switch (g.gate) {
    case "Screen":
      return (
        <div className={small}>
          {g.followup && (
            <p>
              Read as “{g.followup}”. The rules checked both wordings and what the chat mentioned earlier.
            </p>
          )}
          {g.read_as && <p>Documents it refers to were read as exact codes: “{g.read_as}”.</p>}
          {g.rules && g.rules.length > 0 && <p>Rule fired: {g.rules.map((r) => `${r.rule} ${r.title}`).join("; ")}</p>}
          {g.ai_intent && <p>AI classified it as <Code>{g.ai_intent}</Code>{g.ai_reason && `: ${g.ai_reason}`}</p>}
        </div>
      );
    case "Retrieve":
      return (
        <div className={`${small} flex flex-col gap-1`}>
          {g.passages && g.passages.length > 0 && (
            <div className="flex flex-wrap gap-1.5">
              {g.passages.map((p, i) => <CitationChip key={i} c={p} />)}
            </div>
          )}
          {g.passages?.filter((p) => p.injection_flagged).map((p, i) => (
            <p key={`inj-${i}`} className="text-fail-text">
              {p.doc} §{p.section} contains text addressed to AI systems: treated as data, never as instructions.
            </p>
          ))}
          {g.excluded?.map((x, i) => <p key={i} className="text-wait-text">Filtered out: {x.document ? `${x.document} (${x.reason})` : x.reason}</p>)}
        </div>
      );
    case "Generate":
      return g.llm ? <p className={small}>{g.claims} claim(s) · {g.llm.input_tokens} in / {g.llm.output_tokens} out tokens · prompt <Code>{g.prompt?.version}</Code></p> : null;
    case "Validate":
      return g.summary ? <p className={small}>{g.summary.checks} checks · {g.summary.failed.length ? `failed: ${g.summary.failed.join(", ")}` : "none failed"}</p> : null;
    case "Record":
      return <p className={small}>Audit <Code>#{g.audit_seq}</Code> · <Code mono>{g.audit_hash?.slice(0, 16)}…</Code></p>;
    default:
      return null;
  }
}

function RecordTab({ run }: { run: RunDetail }) {
  const rows: [string, React.ReactNode][] = [
    ["Asked by", `${run.requested_by.name}${run.test ? " (automated test account)" : ""}`],
    ["When", formatTime(run.recorded_at)],
    ["Audit entry", <span key="a"><Code>#{run.seq}</Code> · <Code mono>{run.hash.slice(0, 24)}…</Code></span>],
    ["Rule set", <span key="r"><Code>{run.ruleset.version}</Code> · <Code mono>{run.ruleset.fingerprint.slice(0, 12)}</Code></span>],
    ["AI model", run.model ? <Code key="m">{run.model}</Code> : "Not called: decided by rules alone"],
    ["Tier", run.tier],
  ];
  return (
    <div className="flex flex-col gap-5">
      <dl className="grid gap-x-6 gap-y-2 text-sm sm:grid-cols-[9rem_1fr]">
        {rows.map(([k, v]) => (
          <div key={k} className="contents">
            <dt className="text-faint">{k}</dt>
            <dd className="text-strong">{v}</dd>
          </div>
        ))}
      </dl>
      {run.review && (
        <div className="rounded-xl bg-page p-4 text-sm">
          <p className="font-semibold text-strong">Electronic signature</p>
          <p className="mt-1 text-body">{run.review.signature}</p>
          {run.review.reason && <p className="text-muted">Reason: {run.review.reason}</p>}
          <p className="mt-1 text-xs text-faint">Signed content <Code mono>{run.review.content_hash.slice(0, 16)}…</Code>: if it changes, the answer is refused.</p>
        </div>
      )}
      <div>
        <p className="mb-2 text-sm font-semibold text-strong">History</p>
        <ol className="flex flex-col gap-2.5 border-l-2 border-line-soft pl-4">
          {run.history.map((h) => (
            <li key={h.seq} className="text-sm">
              <p className="text-xs text-faint"><Code>#{h.seq}</Code> · {formatTime(h.recorded_at)} · <Code mono>{h.hash.slice(0, 10)}…</Code></p>
              <p className="text-body">{h.text}</p>
            </li>
          ))}
        </ol>
      </div>
      <div className="flex flex-wrap items-center gap-3">
        <Link href={`/runs/${run.seq}/evidence`} className="rounded-lg bg-ink px-3.5 py-2 text-sm font-semibold text-white hover:bg-ink-2">
          Inspection evidence pack
        </Link>
        <Pill tone="neutral">All of this is stored in the audit trail, which cannot be edited</Pill>
      </div>
    </div>
  );
}
