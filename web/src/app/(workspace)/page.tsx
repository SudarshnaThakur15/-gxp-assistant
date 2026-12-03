import { Clock, ShieldAlert, ShieldCheck, Users } from "lucide-react";
import Link from "next/link";
import { redirect } from "next/navigation";
import { Suspense } from "react";

import { Chat } from "@/components/chat";
import { DisclosureSummary, LinkArrow } from "@/components/icons";
import { Card, EmptyState, ErrorNote, formatTime, Code, OutcomePill, PageHeader, RunLink, Skeleton } from "@/components/ui";
import { getRun, getRuns, getTeamRequests, settle, verifyAudit, type Persona, type RunSummary } from "@/lib/api";
import { getCurrentPersona } from "@/lib/persona";
import { plainReason } from "@/lib/plain";

export default function HomePage(props: PageProps<"/">) {
  return (
    <Suspense fallback={<Skeleton lines={4} />}>
      <Home searchParams={props.searchParams} />
    </Suspense>
  );
}

async function Home({ searchParams }: { searchParams: PageProps<"/">["searchParams"] }) {
  const persona = await settle(getCurrentPersona());
  if (!persona.data) return <ErrorNote>API unreachable: {persona.error}</ErrorNote>;
  const me = persona.data.current;
  if (me.role === "auditor") return <Overview me={me} />;
  const raw = (await searchParams).run;
  if (typeof raw === "string" && /^\d+$/.test(raw)) {  // links from before chats: open the question's chat
    const run = await settle(getRun(me.id, Number(raw)));
    if (run.data) redirect(`/c/${run.data.chat.id}#run-${raw}`);
  }
  return <Chat me={me} chatId={null} />;
}

const OUTCOME_SEGMENTS = [
  { key: "released", label: "Answered with sources", color: "#15803D" },
  { key: "not_found", label: "No evidence found", color: "#A8A29E" },
  { key: "held", label: "Waiting for QP review", color: "#F59E0B" },
  { key: "reviewed", label: "Decided by QP", color: "#0175D4" },
  { key: "refused", label: "Refused", color: "#F87171" },
] as const;

function OutcomeChart({ runs }: { runs: RunSummary[] }) {
  const total = runs.length;
  const counts = { released: 0, not_found: 0, held: 0, reviewed: 0, refused: 0 };
  for (const { outcome } of runs) {
    counts[outcome === "approved" || outcome === "rejected" ? "reviewed" : outcome] += 1;
  }
  const denominator = total || 1;
  const stops: string[] = [];
  let offset = 0;
  for (const { key, color } of OUTCOME_SEGMENTS) {
    const start = offset;
    offset += counts[key];
    stops.push(`${color} ${start / denominator * 100}% ${offset / denominator * 100}%`);
  }

  return (
    <Card title="Question outcomes" aside={<Link href="/runs" className="text-sm font-semibold text-brand-text hover:underline">View all <LinkArrow /></Link>}>
      {total === 0 ? (
        <EmptyState>Outcomes will appear when a question is recorded.</EmptyState>
      ) : (
        <figure className="grid items-center gap-5 sm:grid-cols-[minmax(0,11rem)_minmax(0,1fr)]">
          <div aria-hidden="true" className="relative mx-auto grid aspect-square w-full max-w-44 place-items-center rounded-full"
            style={{ backgroundImage: `conic-gradient(${stops.join(", ")})` }}>
            <div className="absolute inset-[12%] grid place-content-center rounded-full bg-card text-center">
              <span className="text-2xl font-semibold tabular-nums text-strong">{total}</span>
              <span className="text-xs text-muted">questions</span>
            </div>
          </div>
          <figcaption className="min-w-0">
            <p className="sr-only">{total} questions recorded.</p>
            <dl className="divide-y divide-line-soft text-sm">
              {OUTCOME_SEGMENTS.map(({ key, label, color }) => (
                <div key={key} className="flex items-center justify-between gap-3 py-2 first:pt-0 last:pb-0">
                  <dt className="flex min-w-0 items-center gap-2 text-body">
                    <span aria-hidden="true" className="size-2.5 shrink-0 rounded-sm" style={{ backgroundColor: color }} />
                    {label}
                  </dt>
                  <dd className="flex shrink-0 items-baseline gap-2 tabular-nums">
                    <span className="font-semibold text-strong">{counts[key]}</span>
                    <span className="min-w-[3.25ch] text-right text-xs text-muted">{Math.round(counts[key] / total * 100)}%</span>
                  </dd>
                </div>
              ))}
            </dl>
            {runs.some(({ test }) => test) && <p className="mt-3 text-xs text-muted">Includes automated test runs.</p>}
          </figcaption>
        </figure>
      )}
    </Card>
  );
}

// Chain verification can take longer than the overview counts.
async function ChainStatus() {
  const audit = await settle(verifyAudit());
  const ok = audit.data?.ok;
  const Icon = ok === true ? ShieldCheck : ShieldAlert;
  return (
    <Link href="/audit" className="flex items-start gap-2 border-t border-line-soft pt-3 text-sm hover:underline">
      <Icon aria-hidden="true" className={`mt-0.5 size-4 shrink-0 ${ok === true ? "text-ok-text" : ok === false ? "text-fail-text" : "text-muted"}`} />
      <span>
        <span className="block font-semibold text-strong">
          {ok === true ? "Audit trail intact" : ok === false ? "Audit trail verification failed" : "Audit trail could not be verified"}
        </span>
        {audit.data && <span className="text-xs text-muted">{audit.data.entries} entries checked</span>}
      </span>
    </Link>
  );
}

async function Overview({ me }: { me: Persona }) {
  const [runs, team] = await Promise.all([settle(getRuns(me.id)), settle(getTeamRequests(me.id))]);
  if (!runs.data) return <ErrorNote>API unreachable: {runs.error}</ErrorNote>;
  const allRuns = runs.data.runs;
  const held = allRuns.filter((r) => r.outcome === "held");
  const waitingOnTeam = team.data?.filter((r) => r.status === "waiting");

  return (
    <>
      <PageHeader title="Auditor console">
        Follow question outcomes, pending reviews, and the audit trail with read-only access.
      </PageHeader>

      <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1.35fr)_minmax(0,1fr)]">
        <OutcomeChart runs={allRuns} />
        <Card title="Awaiting action">
          <div className="divide-y divide-line-soft">
            <details open={held.length > 0}>
              <DisclosureSummary className="py-2 text-sm font-semibold text-strong">
                <span className="inline-flex items-center gap-2">
                  <Clock aria-hidden="true" className="size-4 text-wait-text" />
                  QP sign-off <span className="tabular-nums text-muted">({held.length})</span>
                </span>
              </DisclosureSummary>
              {held.length ? (
                <ul className="divide-y divide-line-soft">
                  {held.slice(0, 3).map((r) => (
                    <li key={r.seq} className="py-2">
                      <RunLink seq={r.seq}>{r.question}</RunLink>
                      <p className="mt-0.5 text-xs text-muted">
                        <Code>#{r.seq}</Code> · {r.requested_by.name}{r.test && " · test run"}
                      </p>
                      {r.reason && <p className="mt-0.5 text-xs text-muted">{plainReason(r.reason)}</p>}
                    </li>
                  ))}
                </ul>
              ) : <p className="py-2 text-sm text-muted">Nothing waiting for QP sign-off.</p>}
              <Link href="/runs?filter=held" className="inline-block pb-3 pt-1 text-sm font-semibold text-brand-text hover:underline">View QP queue <LinkArrow /></Link>
            </details>
            <details>
              <DisclosureSummary className="py-2 text-sm font-semibold text-strong">
                <span className="inline-flex items-center gap-2">
                  <Users aria-hidden="true" className="size-4 text-brand-text" />
                  Team replies {waitingOnTeam && <span className="tabular-nums text-muted">({waitingOnTeam.length})</span>}
                </span>
              </DisclosureSummary>
              {waitingOnTeam?.length ? (
                <ul className="divide-y divide-line-soft">
                  {waitingOnTeam.slice(0, 3).map((r) => (
                    <li key={r.seq} className="py-2">
                      <RunLink seq={r.ask_seq}>{r.question}</RunLink>
                      <p className="mt-0.5 text-xs text-muted">
                        <Code>#{r.ask_seq}</Code> · {r.asked_by.name} · {r.team.name}{r.test && " · test run"}
                      </p>
                    </li>
                  ))}
                </ul>
              ) : <p className="py-2 text-sm text-muted">{waitingOnTeam ? "No team replies pending." : "Team requests could not be loaded."}</p>}
              <Link href="/team-input" className="inline-block pb-3 pt-1 text-sm font-semibold text-brand-text hover:underline">View team requests <LinkArrow /></Link>
            </details>
          </div>
          <div className="mt-3">
            <Suspense fallback={<p className="border-t border-line-soft pt-3 text-sm text-muted">Verifying the audit trail…</p>}>
              <ChainStatus />
            </Suspense>
          </div>
        </Card>
      </div>

      <Card title="Latest questions" aside={<Link href="/runs" className="text-sm font-semibold text-brand-text hover:underline">View all <LinkArrow /></Link>}>
        {allRuns.length ? (
          <ul className="divide-y divide-line-soft">
            {allRuns.slice(0, 8).map((r) => (
              <li key={r.seq} className="flex flex-wrap items-start justify-between gap-x-4 gap-y-1 py-3">
                <div className="min-w-0">
                  <RunLink seq={r.seq}>{r.question}</RunLink>
                  <p className="mt-0.5 text-xs text-muted">
                    <Code>#{r.seq}</Code> · {r.requested_by.name} · {formatTime(r.recorded_at)}{r.test && " · test run"}
                  </p>
                </div>
                <OutcomePill outcome={r.outcome} />
              </li>
            ))}
          </ul>
        ) : <EmptyState>No questions have been recorded.</EmptyState>}
      </Card>
    </>
  );
}
