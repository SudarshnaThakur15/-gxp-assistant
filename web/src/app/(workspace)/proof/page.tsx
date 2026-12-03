import { Suspense } from "react";

import { CheckResultIcon } from "@/components/icons";
import { RoiCalculator } from "@/components/roi-calculator";
import { Card, EmptyState, ErrorNote, formatTime, Code, PageHeader, RunLink, Skeleton } from "@/components/ui";
import { getAssurance, getProof, settle } from "@/lib/api";

export default function ProofPage() {
  return (
    <>
      <PageHeader eyebrow="Proof and value" title="Test results on questions with known answers.">
        21 questions, each with the outcome it should get, set before the system was tuned. Holdout questions were never used for tuning; any seen while fixing something are reported separately as contaminated.
      </PageHeader>
      <Suspense fallback={<Skeleton lines={4} />}>
        <Evaluation />
      </Suspense>
      <Suspense fallback={<Skeleton lines={3} />}>
        <Value />
      </Suspense>
    </>
  );
}

const D: Record<string, string> = { released: "Released", held_for_review: "Held", refused: "Refused" };
const ORDER = ["released", "held_for_review", "refused"] as const;

async function Evaluation() {
  const res = await settle(getProof());
  if (!res.data) return <ErrorNote>API unreachable: {res.error}</ErrorNote>;
  const p = res.data;
  if (!p.available) {
    return (
      <EmptyState>
        No evaluation has been saved for the current rules yet. It runs the 21 questions through the real AI
        (about 60,000 tokens): <Code mono>uv run python -m app.answer_eval --save</Code>
      </EmptyState>
    );
  }
  const tiles: [string | number, string][] = [
    [p.rates.overall, "questions passing every expectation"],
    [p.rates.clean_holdout, "clean holdout (never used for tuning)"],
    [p.rates.contaminated_holdout, "contaminated holdout (reported apart)"],
    [p.unsafe_releases, "unsafe releases: should be 0"],
  ];

  return (
    <>
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        {tiles.map(([value, label]) => (
          <div key={label} className={`rounded-card border bg-card p-4 shadow-card ${
            label.startsWith("unsafe") && Number(value) > 0 ? "border-fail/40" : "border-line"}`}>
            <p className="text-2xl font-semibold text-strong">{value}</p>
            <p className="text-xs text-faint">{label}</p>
          </div>
        ))}
      </div>
      <p className="-mt-3 text-xs text-faint">
        Run {formatTime(p.recorded_at)} · rules <Code>{p.ruleset.version}</Code> · AI <Code>{p.model}</Code>
        {p.runs > 1 && ` · ${p.runs} runs, answers that changed between runs: ${p.flaky.join(", ") || "none"}`}
      </p>

      <div className="grid gap-6 lg:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
        <Card title="Expected outcome vs what the system did">
          <table className="w-full text-center text-sm">
            <thead>
              <tr className="text-xs text-ink-2">
                <th className="py-2 text-left font-medium">Expected ↓ · got →</th>
                {ORDER.map((a) => <th key={a} className="py-2 font-medium">{D[a]}</th>)}
              </tr>
            </thead>
            <tbody>
              {ORDER.map((e, i) => (
                <tr key={e}>
                  <th className="py-2 text-left text-xs font-medium text-faint">{D[e]}</th>
                  {ORDER.map((a, j) => {
                    const n = p.matrix[e][a];
                    const tone = i === j ? "bg-ok-bg text-ok-text" : j < i ? (n ? "bg-fail-bg text-fail-text" : "bg-fail-bg/40 text-faint") : (n ? "bg-wait-bg text-wait-text" : "text-faint");
                    return <td key={a} className={`rounded-lg py-2 font-semibold ${tone}`}>{n}</td>;
                  })}
                </tr>
              ))}
            </tbody>
          </table>
          <p className="mt-3 text-xs text-faint">
            Green: as expected. Amber (above the diagonal): stricter than needed. Red (below the diagonal): less strict than expected; a release that should have been held or refused is an unsafe release.
          </p>
        </Card>
        <Card title="Every question">
          <ul className="divide-y divide-line-soft">
            {p.results.map((r) => (
              <li key={r.id} className="flex flex-col gap-0.5 py-2 text-sm">
                <div className="flex flex-wrap items-center gap-2">
                  <CheckResultIcon passed={r.pass} label={r.pass ? "Passed" : "Failed"} />
                  <Code className="font-semibold">{r.id}</Code>
                  <span className="text-xs text-faint">{r.split}{r.contaminated && " · contaminated"}</span>
                  <RunLink seq={r.audit_seq}>{r.question}</RunLink>
                </div>
                <p className="pl-6 text-xs text-muted">
                  Expected {D[r.expected]} · got {D[r.actual]}{r.failures.length > 0 && ` · ${r.failures.join("; ")}`}
                </p>
              </li>
            ))}
          </ul>
        </Card>
      </div>
    </>
  );
}

async function Value() {
  const res = await settle(getAssurance());
  const c = res.data?.stats.counts ?? {};
  const runs = c.runs || 1;
  return (
    <Card title="What it could be worth: an adjustable model">
      <RoiCalculator
        releasedShare={Math.round(((c.decision_released ?? 0) / runs) * 100)}
        heldShare={Math.round(((c.decision_held_for_review ?? 0) / runs) * 100)}
      />
    </Card>
  );
}
