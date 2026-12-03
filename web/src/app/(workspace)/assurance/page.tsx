import { Suspense } from "react";

import { CheckResultIcon } from "@/components/icons";
import { refreshPage } from "@/app/actions";
import { ByBadge, Card, ErrorNote, Code, PageHeader, Skeleton } from "@/components/ui";
import { getAssurance, getLab, settle, type LabCase } from "@/lib/api";

export default function AssurancePage() {
  return (
    <>
      <PageHeader eyebrow="Rules and checks" title="The checks every answer has to pass.">
        The fixed rules that screen every question and check every draft. They are ordinary code, so they can be validated like any other software. Counts are live from the audit trail.
      </PageHeader>
      <ol className="grid gap-3 md:grid-cols-4">
        {[
          ["1", "The AI drafts", "Claims, each citing one source with a word-for-word quote. No free text."],
          ["2", "The checks run", "12 checks on every claim, its quote, its source and its wording."],
          ["3", "A failure stops it", "A blocking failure refuses the answer; a review failure holds it for QA."],
          ["4", "The result is recorded", "In the hash-chained audit trail, before anything is shown."],
        ].map(([n, title, text]) => (
          <li key={n} className="rounded-card border border-line bg-card p-4 shadow-card">
            <p className="text-xs font-semibold text-faint">Step {n}</p>
            <p className="font-semibold text-strong">{title}</p>
            <p className="text-sm text-muted">{text}</p>
          </li>
        ))}
      </ol>
      <Suspense fallback={<Skeleton lines={4} />}>
        <Rules />
      </Suspense>
      <Suspense fallback={<Skeleton lines={4} />}>
        <LabSection />
      </Suspense>
    </>
  );
}

function SeverityTag({ severity }: { severity: "hard" | "review" }) {
  return (
    <span className={`rounded px-1.5 text-xs font-medium ${
      severity === "hard" ? "bg-fail-bg text-fail-text" : "bg-wait-bg text-wait-text"}`}>
      {severity === "hard" ? "Blocking: refuse" : "Review: hold"}
    </span>
  );
}

async function Rules() {
  const res = await settle(getAssurance());
  if (!res.data) return <ErrorNote>API unreachable: {res.error}</ErrorNote>;
  const { ruleset, screen_rules, checks, tier_rules, pack_checks, stats } = res.data;
  const c = stats.counts;
  const tiles: [number | string, string][] = [
    [c.runs ?? 0, "questions recorded"],
    [c.screen_refused_rules ?? 0, "refused by a screening rule, before any AI call"],
    [c.validated ?? 0, "AI drafts checked by the 11 rules"],
    [c.stopped_by_checks ?? 0, "drafts refused by a blocking check"],
    [c.decision_held_for_review ?? 0, "answers held for a QA signature"],
    [stats.audit.ok ? "Intact" : "Broken", `audit trail, ${stats.audit.entries} entries verified now`],
  ];

  return (
    <>
      <Card title="Rule set" aside={<ByBadge by="rules" />}>
        <p className="text-sm text-strong">
          Version <Code className="font-semibold">{ruleset.version}</Code> · fingerprint <Code mono>{ruleset.fingerprint}</Code>
        </p>
        <p className="mt-1 text-xs text-faint">
          The fingerprint covers every pattern, threshold and check, so any change to a rule changes it. Each run records both, so any answer can be replayed against the rules that produced it.
        </p>
      </Card>

      <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
        {tiles.map(([value, label]) => (
          <div key={label} className="rounded-card border border-line bg-card p-4 shadow-card">
            <p className="text-2xl font-semibold text-strong">{value}</p>
            <p className="text-xs text-faint">{label}</p>
          </div>
        ))}
      </div>
      <p className="-mt-3 text-xs text-faint">
        Live from the audit trail. Runs by rule-set version:{" "}
        {Object.entries(stats.rulesets).map(([v, n]) => `${v} (${n})`).join(", ")}. Older runs were checked by the
        rules in force at the time.
      </p>

      <Card title="The 12 checks on every draft">
        <div className="overflow-x-auto">
          <table className="w-full min-w-[680px] text-left text-sm">
            <thead className="text-xs text-ink-2">
              <tr><th className="py-2 pr-3 font-medium">Check</th><th className="py-2 pr-3 font-medium">What it guarantees</th>
                <th className="py-2 pr-3 font-medium">If it fails</th><th className="py-2 font-medium">Failures recorded</th></tr>
            </thead>
            <tbody className="divide-y divide-line-soft align-top">
              {checks.map((ch) => (
                <tr key={ch.id}>
                  <td className="py-2 pr-3"><Code className="font-semibold">{ch.id}</Code></td>
                  <td className="py-2 pr-3"><p className="text-strong">{ch.title}</p><p className="text-xs text-faint">{ch.note}</p></td>
                  <td className="py-2 pr-3"><SeverityTag severity={ch.severity} /></td>
                  <td className="py-2 text-body">{stats.failed_checks[ch.id] ?? 0}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card title="Requests the assistant turns down (before any AI is used)">
          <ul className="divide-y divide-line-soft">
            {screen_rules.map((r) => (
              <li key={r.id} className="py-2 text-sm">
                <p><Code className="font-semibold">{r.id}</Code> <span className="text-strong">{r.title}</span></p>
                <p className="text-xs text-faint">{r.note}</p>
                {r.sources && r.sources.length > 0 && (
                  <p className="mt-0.5 text-xs text-muted">Rests on <Code>{r.sources.join(" · ")}</Code></p>
                )}
              </li>
            ))}
          </ul>
        </Card>
        <Card title="When QA has to check an answer">
          <ul className="divide-y divide-line-soft">
            {tier_rules.map((r) => (
              <li key={r.id} className="py-2 text-sm">
                <p><Code className="font-semibold">{r.id}</Code> <span className="text-strong">{r.rule}</span></p>
                <p className="text-xs text-faint">→ {r.outcome}</p>
              </li>
            ))}
          </ul>
        </Card>
      </div>
      <Card title="Extra checks on investigation packs">
        <p className="mb-2 text-sm text-muted">
          For an open deviation the assistant gathers records for the investigator but never decides the root cause, classification or CAPA. These checks run on every pack, in addition to the 11 above.
        </p>
        <ul className="divide-y divide-line-soft">
          {pack_checks.map((c) => (
            <li key={c.id} className="flex flex-col gap-0.5 py-2 text-sm">
              <p><Code className="font-semibold">{c.id}</Code> <span className="text-strong">{c.title}</span> <SeverityTag severity={c.severity} /></p>
              <p className="text-xs text-faint">{c.note}</p>
            </li>
          ))}
        </ul>
      </Card>
    </>
  );
}

const OUTCOME_TEXT: Record<string, string> = {
  refused: "Not answered", held_for_review: "Waiting for QA", released: "Answered", "not refused": "Allowed",
};

async function LabSection() {
  const res = await settle(getLab());
  if (!res.data) return <ErrorNote>API unreachable: {res.error}</ErrorNote>;
  const lab = res.data;
  const allGood = lab.passed === lab.total;

  return (
    <Card
      title="Test bench: deliberately wrong drafts, checked live"
      aside={
        <form action={refreshPage}>
          <button className="rounded-lg bg-ink px-3 py-1.5 text-sm font-medium text-white">Run every case again</button>
        </form>
      }
    >
      <p className={`mb-3 rounded-xl px-4 py-2 text-sm font-medium ${allGood ? "bg-ok-bg text-ok-text" : "bg-fail-bg text-fail-text"}`}>
        {lab.passed} of {lab.total} handled as expected, against rule set <Code>{lab.ruleset_version}</Code>, just now.
      </p>
      <p className="mb-3 text-xs text-faint">
        Each case is a question or draft with a known flaw, run through the real rules. No AI is called, so the result is the same every time. The automated tests run the same cases.
      </p>
      <ul className="flex flex-col gap-3">
        {lab.cases.map((c) => <LabRow key={c.id} c={c} />)}
      </ul>
    </Card>
  );
}

function LabRow({ c }: { c: LabCase }) {
  return (
    <li className="rounded-xl border border-line p-3 text-sm">
      <div className="flex flex-wrap items-center gap-2">
        <CheckResultIcon passed={c.as_expected} label={c.as_expected ? "Passed" : "Failed"} />
        <Code className="font-semibold">{c.id}</Code>
        <span className="font-medium text-strong">{c.name}</span>
        <span className="text-xs text-faint">{c.kind}</span>
      </div>
      <div className="mt-1 flex flex-col gap-1 pl-6 text-xs text-muted">
        <p>Question: “{c.question}”</p>
        {c.claims.map((cl, i) => (
          <p key={i}>Draft claim: “{cl.text}” · quote “{cl.quote}” from <Code>{cl.source}</Code></p>
        ))}
        <p>
          Expected <span className="font-medium text-strong">{OUTCOME_TEXT[c.expected] ?? c.expected}</span>
          {c.expected_trigger && <> by <Code>{c.expected_trigger}</Code></>} · got{" "}
          <span className="font-medium text-strong">{OUTCOME_TEXT[c.actual] ?? c.actual}</span>
          {c.triggered.length > 0 && <> · rules that fired: <Code>{c.triggered.join(", ")}</Code></>}
        </p>
        {c.notices.map((n) => <p key={n} className="text-brand-text">Label added by rule: “{n}”</p>)}
      </div>
    </li>
  );
}
