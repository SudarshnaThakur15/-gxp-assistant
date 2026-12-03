import { Suspense } from "react";

import { AuditTool } from "@/components/audit-tool";
import { LibraryHeader } from "@/components/library-ui";
import { ErrorNote, Skeleton } from "@/components/ui";
import { getAuditOptions, settle } from "@/lib/api";
import { getCurrentPersona } from "@/lib/persona";

const INTRO = "Plan the year's audits, then for each audit draft the plan and the checklist, and after the audit the report, the observation letter and the CAPA response form.";

export default function AuditsPage() {
  return (
    <Suspense fallback={<><LibraryHeader title="Audits">{INTRO}</LibraryHeader><Skeleton lines={8} /></>}>
      <Audits />
    </Suspense>
  );
}

async function Audits() {
  const persona = await settle(getCurrentPersona());
  if (!persona.data) return <ErrorNote>API unreachable: {persona.error}</ErrorNote>;
  const options = await settle(getAuditOptions(persona.data.current.id));
  return (
    <>
      <LibraryHeader title="Audits">{INTRO}</LibraryHeader>
      {options.data
        ? <AuditTool options={options.data} />
        : <ErrorNote>Audit documents are drafted by PQP consultants and QA staff.</ErrorNote>}
    </>
  );
}
