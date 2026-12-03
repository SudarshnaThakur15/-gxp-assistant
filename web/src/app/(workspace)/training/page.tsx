import { Download, FilePlus } from "lucide-react";
import Link from "next/link";
import { Suspense } from "react";

import { btn, LibraryHeader } from "@/components/library-ui";
import { Card, ErrorNote, Pill, Skeleton } from "@/components/ui";
import { getTrainingTopics, settle, type TrainingTopic } from "@/lib/api";
import { getCurrentPersona } from "@/lib/persona";

const INTRO = "Editable PowerPoint decks with speaker notes, a quiz, a hidden answer slide for the trainer and a training record. Every quotation is the regulator's own wording, checked against the source.";

export default function TrainingPage() {
  return (
    <Suspense fallback={<><LibraryHeader title="Training">{INTRO}</LibraryHeader><Skeleton lines={6} /></>}>
      <Topics />
    </Suspense>
  );
}

async function Topics() {
  const persona = await settle(getCurrentPersona());
  if (!persona.data) return <ErrorNote>API unreachable: {persona.error}</ErrorNote>;
  const topics = await settle(getTrainingTopics(persona.data.current.id));
  if (!topics.data) return <ErrorNote>Training decks are unavailable: {topics.error}</ErrorNote>;
  return (
    <>
      <LibraryHeader title="Training">{INTRO}</LibraryHeader>
      <Card title="Core GxP topics" aside={<span className="text-sm text-muted">The same for every client</span>}>
        <ul className="flex flex-col divide-y divide-line">
          {topics.data.map((t) => <Topic key={t.id} t={t} />)}
        </ul>
      </Card>
      <Card title="Training on a client's SOP">
        <p className="max-w-2xl text-base leading-relaxed text-body">
          Every SOP draft has its own deck, made from the draft: purpose and scope, who does what, every step with the
          role that does it, the records, the requirements it meets and a quiz. Open an SOP draft and choose
          <strong className="font-semibold text-strong"> Training deck</strong>.
        </p>
        <Link href="/drafts" className={`${btn.secondary} mt-4 w-fit`}>
          <FilePlus aria-hidden="true" className="size-[18px]" strokeWidth={1.75} /> Go to drafts
        </Link>
      </Card>
    </>
  );
}

function Topic({ t }: { t: TrainingTopic }) {
  return (
    <li className="flex flex-wrap items-center justify-between gap-4 py-4 first:pt-0 last:pb-0">
      <div className="flex min-w-0 flex-[1_1_24rem] flex-col gap-1">
        <div className="flex flex-wrap items-center gap-2">
          <span className="font-mono text-sm text-muted">{t.id}</span>
          <h3 className="text-base font-semibold text-strong">{t.title}</h3>
          {t.status !== "approved" && <Pill tone="wait">Pending SME review</Pill>}
        </div>
        <p className="text-sm text-body">{t.subtitle}</p>
        <p className="text-sm text-muted">
          {t.audience} · about {t.minutes} minutes · {t.questions} quiz questions
        </p>
      </div>
      <a href={`/training/${t.id}`} className={btn.small}>
        <Download aria-hidden="true" className="size-4" strokeWidth={1.75} /> PowerPoint
      </a>
    </li>
  );
}
