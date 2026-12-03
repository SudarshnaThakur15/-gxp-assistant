import { Suspense } from "react";

import { RatesEditor } from "@/components/rates-editor";
import { ErrorNote, PageHeader, Skeleton } from "@/components/ui";
import { getJson, settle, type RateSettings } from "@/lib/api";
import { getCurrentPersona } from "@/lib/persona";

export default function RatesPage() {
  return (
    <>
      <PageHeader eyebrow="Setup" title="Rates">
        PQP&apos;s roles, their cost and client rate per hour, and the pricing rules every statement of work uses. Each save is recorded.
      </PageHeader>
      <Suspense fallback={<Skeleton lines={6} />}>
        <Rates />
      </Suspense>
    </>
  );
}

async function Rates() {
  const persona = await settle(getCurrentPersona());
  if (!persona.data) return <ErrorNote>API unreachable: {persona.error}</ErrorNote>;
  const res = await settle(getJson<RateSettings>(`/settings/rates?persona=${encodeURIComponent(persona.data.current.id)}`));
  if (!res.data) return <ErrorNote>Rates are visible to PQP only.</ErrorNote>;
  return <RatesEditor settings={res.data} />;
}
