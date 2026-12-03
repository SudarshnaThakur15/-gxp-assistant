import { ShieldCheck } from "lucide-react";
import { Suspense } from "react";

import { Breadcrumbs, Chip, LibraryHeader } from "@/components/library-ui";
import { PackSignForm } from "@/components/pack-sign";
import { ErrorNote, Skeleton } from "@/components/ui";
import { getLibraryPack, settle } from "@/lib/api";
import { getCurrentPersona } from "@/lib/persona";

export default function SignPage(props: PageProps<"/library/[id]/sign">) {
  return (
    <Suspense fallback={<><Breadcrumbs items={[{ label: "Knowledge packs", href: "/library" }, { label: "Sign off" }]} /><Skeleton lines={6} /></>}>
      <Sign params={props.params} />
    </Suspense>
  );
}

async function Sign({ params }: { params: PageProps<"/library/[id]/sign">["params"] }) {
  const { id } = await params;
  const persona = await settle(getCurrentPersona());
  if (!persona.data) return <ErrorNote>API unreachable: {persona.error}</ErrorNote>;
  const pack = await settle(getLibraryPack(persona.data.current.id, id));
  if (!pack.data) return <ErrorNote>This knowledge pack could not be opened: {pack.error}</ErrorNote>;
  const p = pack.data;
  return (
    <>
      <Breadcrumbs items={[{ label: "Knowledge packs", href: "/library" }, { label: p.title, href: `/library/${p.id}` }, { label: "Sign off" }]} />
      <LibraryHeader title={`Sign off version ${p.version}`}
        meta={<><Chip className="bg-brand-soft font-semibold text-brand-text"><ShieldCheck aria-hidden="true" className="size-3.5" /> SME sign-off</Chip><span>Electronic signature</span></>}>
        {p.title}
      </LibraryHeader>
      {p.can_act
        ? <PackSignForm pack={p} me={persona.data.current.name} />
        : <ErrorNote>Your role can read the library but cannot sign SME decisions.</ErrorNote>}
    </>
  );
}
