import Link from "next/link";
import { Suspense } from "react";

import { LinkArrow } from "@/components/icons";
import { LifecycleFlow } from "@/components/lifecycle-flow";
import { ByBadge, Card, ErrorNote, PageHeader, Skeleton } from "@/components/ui";
import { getAssurance, settle } from "@/lib/api";
import { LIFECYCLES } from "@/lib/lifecycles";

const TABS = [{ id: "question", label: "Answering a question" }, ...LIFECYCLES.map((l) => ({ id: l.id, label: l.tab }))];

export default function HowItWorksPage(props: PageProps<"/how-it-works">) {
  return (
    <>
      <PageHeader title="How it works">
        Who does each step, from a question to its answer and from a request to a signed document. The AI is used in only a few steps; everything else is fixed rules, and every decision that matters is a person&apos;s.
      </PageHeader>
      <Suspense fallback={<Skeleton lines={7} />}>
        <Views searchParams={props.searchParams} />
      </Suspense>
    </>
  );
}

// The question's seven steps, or one document lifecycle, chosen by the tab in the address.
async function Views({ searchParams }: { searchParams: PageProps<"/how-it-works">["searchParams"] }) {
  const sp = await searchParams;
  const flow = LIFECYCLES.find((l) => l.id === sp.tab);
  return (
    <>
      <nav aria-label="How it works views" className="flex gap-x-6 overflow-x-auto border-b border-line">
        {TABS.map((t) => {
          const on = flow ? flow.id === t.id : t.id === "question";
          return (
            <Link key={t.id} href={t.id === "question" ? "/how-it-works" : `/how-it-works?tab=${t.id}`} aria-current={on ? "page" : undefined} scroll={false}
              className={`-mb-px inline-flex h-11 shrink-0 items-center border-b-2 px-0.5 text-sm ${on
                ? "border-brand font-semibold text-brand-text" : "border-transparent font-medium text-muted hover:text-strong"}`}>
              {t.label}
            </Link>
          );
        })}
      </nav>
      {flow ? (
        <section className="flex flex-col gap-4">
          <div className="flex flex-col gap-1.5">
            <h2>{flow.title}</h2>
            <p className="max-w-3xl text-muted">{flow.summary}</p>
          </div>
          <LifecycleFlow key={flow.id} flow={flow} />
          <p className="text-xs text-faint">Status on 2 December 2026. Steps marked planned are not built yet; dashed arrows go back to an earlier step.</p>
        </section>
      ) : (
        <section className="flex flex-col gap-4">
          <div className="flex flex-col gap-1.5">
            <h2>What happens to a question, step by step</h2>
            <p className="max-w-3xl text-muted">Every question passes the same seven steps. The AI writes the draft in one; the rest is ordinary code. Counts are live from the audit trail.</p>
          </div>
          <Suspense fallback={<Skeleton lines={7} />}>
            <Gates />
          </Suspense>
        </section>
      )}
    </>
  );
}

async function Gates() {
  const res = await settle(getAssurance());
  if (!res.data) return <ErrorNote>API unreachable: {res.error}</ErrorNote>;
  const c = res.data.stats.counts;
  const n = (key: string) => c[key] ?? 0;
  const gates = [
    {
      name: "Screen", by: "rules + AI", link: ["/assurance", "Screening rules"],
      what: "Fixed rules refuse what the assistant may not handle: batch release, deviation classification, root cause, CAPA choice and attempts to override its instructions. An AI classifier then looks, and can only add a refusal.",
      who: "The rules. The AI check can add a refusal but never remove one.",
      live: `${n("runs")} questions screened · ${n("screen_refused_rules")} refused by a rule with no AI call · ${n("screen_refused_ai")} refused by the AI screen`,
    },
    {
      name: "Retrieve", by: "rules", link: ["/documents", "Document library"],
      what: "Search by meaning and keywords over approved, in-force documents. Documents the person may not see are removed before ranking, so they never reach the AI. A weak match is reported as not found.",
      who: "The search rules, which decide what the AI may read.",
      live: `${n("retrieved")} searches · ${n("permission_exclusions")} where another client's documents were filtered out · ${n("not_found")} “not found”`,
    },
    {
      name: "Generate", by: "AI", link: ["/runs", "Question runs"],
      what: "The AI drafts claims on a fixed form: each cites one passage and quotes it word for word. The answer shown is assembled by code from the claims that pass.",
      who: "The AI writes the draft. Nothing it writes is shown before the checks.",
      live: `${n("ai_drafts")} drafts · ${n("tokens").toLocaleString("en-GB")} tokens used in total · ${n("generation_error")} AI failure(s), each refused`,
    },
    {
      name: "Validate", by: "rules", link: ["/assurance", "The 12 checks and the lab"],
      what: "12 checks: citations exist and are in force, quotes are word for word and long enough, numbers and product forms match the source, no decision language, no repeated injected instructions, draft guidance labelled, no one who must act left out.",
      who: "The checks. A serious failure stops the answer; a minor one sends it to QA.",
      live: `${n("validated")} drafts checked · ${n("stopped_by_checks")} refused by a blocking check`,
    },
    {
      name: "Tier", by: "rules", link: ["/assurance", "Tier rules"],
      what: "The consequence tier comes from the kind of task, never from the AI's confidence: T1 knowledge answers, T2 investigation or human-action content, T3 prohibited.",
      who: "The rules, from the kind of question. The AI can raise the tier, never lower it.",
      live: `T1 ${n("tier_T1")} · T2 ${n("tier_T2")} · T3 ${n("tier_T3")} · failed safely ${n("tier_n/a")}`,
    },
    {
      name: "Record", by: "rules", link: ["/audit", "Audit trail"],
      what: "The whole run is written to the hash-chained audit trail and committed before anything is shown. If the write fails, nothing is released.",
      who: "Nobody: it always happens, first.",
      live: `${res.data.stats.audit.entries} audit entries · chain ${res.data.stats.audit.ok ? "intact, verified just now" : "BROKEN"}`,
    },
    {
      name: "Release", by: "rules", link: ["/reviews", "Review queue"],
      what: "Answered, held for a QP's electronic signature, or refused, as the tier and checks decide. A held draft stays hidden from the person who asked until it is signed.",
      who: "Tier 1 is answered straight away, tier 2 needs a QA signature, tier 3 is never answered.",
      live: `Answered ${n("decision_released")} · held ${n("decision_held_for_review")} · not answered ${n("decision_refused")} · signed: approved ${n("review_approved")}, rejected ${n("review_rejected")}`,
    },
  ];

  return (
    <>
      <ol className="flex flex-col gap-3">
        {gates.map((g, i) => (
          <li key={g.name}>
            <Card>
              <div className="flex flex-col gap-2 md:flex-row md:gap-6">
                <div className="flex shrink-0 items-start gap-3 md:w-48">
                  <span className="flex h-8 w-8 items-center justify-center rounded-full bg-ink text-sm font-semibold text-white">{i + 1}</span>
                  <div className="flex flex-col gap-1">
                    <p className="font-semibold text-strong">{g.name}</p>
                    <ByBadge by={g.by === "AI" ? "AI" : g.by} />
                  </div>
                </div>
                <div className="flex flex-col gap-1.5 text-sm">
                  <p className="text-strong">{g.what}</p>
                  <p className="text-muted"><span className="font-medium text-strong">Who decides:</span> {g.who}</p>
                  <p className="text-xs text-faint">Live: {g.live}</p>
                  <Link href={g.link[0]} className="text-xs font-medium text-strong underline underline-offset-2">{g.link[1]} <LinkArrow /></Link>
                </div>
              </div>
            </Card>
          </li>
        ))}
      </ol>
      <Card title="The principle behind all seven">
        <p className="text-sm text-strong">
          The AI only drafts. Fixed rules check every draft, and a QP signs anything that needs a person. What can&apos;t be verified is held or refused.
        </p>
        <p className="mt-2 text-xs text-faint">
          In this demo, questions and retrieved passages are sent to an AI model hosted by Groq. In production the model would run inside the client&apos;s own environment.
        </p>
      </Card>
    </>
  );
}
