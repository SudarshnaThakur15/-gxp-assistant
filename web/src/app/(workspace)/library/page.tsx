import { Route, ShieldCheck } from "lucide-react";
import Link from "next/link";
import { Suspense } from "react";

import { LibraryList } from "@/components/library-list";
import { btn, LibraryHeader } from "@/components/library-ui";
import { ErrorNote, Skeleton } from "@/components/ui";
import { getLibrary, settle } from "@/lib/api";
import { typeLabel, type LibraryEntry } from "@/lib/library";
import { getCurrentPersona } from "@/lib/persona";

const INTRO = "The templates PQP drafts from, each with the questions and regulatory requirements behind it. An SME signs off each region separately, and a draft uses only the regions that are approved.";

export default function LibraryPage() {
  return (
    <Suspense fallback={<><LibraryHeader title="Knowledge packs">{INTRO}</LibraryHeader><Skeleton lines={5} /></>}>
      <Packs />
    </Suspense>
  );
}

async function Packs() {
  const persona = await settle(getCurrentPersona());
  if (!persona.data) return <ErrorNote>API unreachable: {persona.error}</ErrorNote>;
  const packs = await settle(getLibrary(persona.data.current.id));
  if (!packs.data) return <ErrorNote>The library is unavailable: {packs.error}</ErrorNote>;
  const entries = packs.data;
  const next = entries.find((e) => e.regions.some((r) => e.status[r] === "in_review"));
  return (
    <>
      <LibraryHeader title="Knowledge packs" actions={<>
        <Link href="/how-it-works?tab=pack" className={btn.secondary}>
          <Route aria-hidden="true" className="size-[18px]" strokeWidth={1.75} />
          How a pack is approved
        </Link>
        {next && (
          <Link href={`/library/${next.id}`} className={btn.primary}>
            <ShieldCheck aria-hidden="true" className="size-[18px]" strokeWidth={1.75} />
            Start reviewing
          </Link>
        )}
      </>}>
        {INTRO}
      </LibraryHeader>
      <Summary entries={entries} />
      <LibraryList entries={entries} />
    </>
  );
}

// Where the library stands, in one sentence.
function Summary({ entries }: { entries: LibraryEntry[] }) {
  const states = entries.flatMap((e) => e.regions.map((r) => e.status[r]));
  const count = (s: string) => states.filter((x) => x === s).length;
  const types = [...new Set(entries.map((e) => e.doc_type))].map((t) => {
    const n = entries.filter((e) => e.doc_type === t).length;
    const label = typeLabel(t, n !== 1);
    return `${n} ${/^[A-Z]{2}/.test(label) ? label : label.charAt(0).toLowerCase() + label.slice(1)}`;
  });
  const back = count("changes_requested");
  return (
    <p className="text-base text-body">
      <strong className="font-semibold text-strong">{entries.length} pack{entries.length === 1 ? "" : "s"}</strong>
      {types.length > 0 && <span className="text-muted"> ({types.join(", ")})</span>}
      {" · "}{count("approved")} of {states.length} region sign-offs done
      {" · "}{back ? <span className="font-semibold text-fail-text">{back} sent back for changes</span> : "nothing sent back for changes"}
    </p>
  );
}
