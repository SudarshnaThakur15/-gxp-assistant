import { GitCompare, ShieldCheck } from "lucide-react";
import Link from "next/link";
import { Suspense } from "react";

import { Breadcrumbs, btn, Dot, LibraryHeader, StateChip, when } from "@/components/library-ui";
import { PackView } from "@/components/pack-view";
import { ErrorNote, Skeleton } from "@/components/ui";
import { getLibraryPack, settle } from "@/lib/api";
import { overallState, typeLabel, type LibraryPack } from "@/lib/library";
import { getCurrentPersona } from "@/lib/persona";

export default function PackPage(props: PageProps<"/library/[id]">) {
  return (
    <Suspense fallback={<><Breadcrumbs items={[{ label: "Knowledge packs", href: "/library" }, { label: "Loading" }]} /><Skeleton lines={8} /></>}>
      <Pack params={props.params} searchParams={props.searchParams} />
    </Suspense>
  );
}

async function Pack({ params, searchParams }: { params: PageProps<"/library/[id]">["params"]; searchParams: PageProps<"/library/[id]">["searchParams"] }) {
  const [{ id }, sp] = await Promise.all([params, searchParams]);
  const persona = await settle(getCurrentPersona());
  if (!persona.data) return <ErrorNote>API unreachable: {persona.error}</ErrorNote>;
  const pack = await settle(getLibraryPack(persona.data.current.id, id));
  if (!pack.data) return <ErrorNote>This knowledge pack could not be opened: {pack.error}</ErrorNote>;
  const p = pack.data;
  return (
    <>
      <Breadcrumbs items={[{ label: "Knowledge packs", href: "/library" }, { label: p.title }]} />
      <LibraryHeader title={p.title}
        meta={<>
          <span>{typeLabel(p.doc_type)}</span><Dot /><span className="tabular-nums text-xs">{p.code}</span><Dot />
          <span>Version {p.version} ({p.label})</span>
          <StateChip state={overallState(p.status)} />
        </>}
        actions={<>
          {p.versions.length > 1 && (
            <Link href={`/library/${p.id}/history`} className={btn.secondary}>
              <GitCompare aria-hidden="true" className="size-[18px]" strokeWidth={1.75} /> Compare versions
            </Link>
          )}
          {p.can_act && (
            <Link href={`/library/${p.id}/sign`} className={btn.primary}>
              <ShieldCheck aria-hidden="true" className="size-[18px]" strokeWidth={1.75} /> Sign off
            </Link>
          )}
        </>}>
        {p.summary}
      </LibraryHeader>
      <RegionStrip pack={p} />
      <PackView key={`${p.id}:${p.version}`} pack={p} initialTab={typeof sp.tab === "string" ? sp.tab : undefined}
        notice={typeof sp.error === "string" ? { error: sp.error } : typeof sp.uploaded === "string" ? { ok: `Uploaded ${sp.uploaded}.` } : undefined} />
    </>
  );
}

// Who has signed which region, and what that means: one line, every region in it.
function RegionStrip({ pack }: { pack: LibraryPack }) {
  const one = pack.regions.length === 1 && pack.regions[0] === "ALL";
  return (
    <section aria-label="Sign-off by region" className="flex flex-col gap-2 rounded-card border border-line bg-card px-5 py-4">
      <div className="flex flex-wrap items-center gap-x-6 gap-y-2">
        <h2 className="text-sm">Sign-off by region</h2>
        {pack.regions.map((r) => {
          const d = pack.decisions[r];
          return (
            <span key={r} className="inline-flex flex-wrap items-center gap-2 text-sm">
              <StateChip state={pack.status[r]} short />
              <span className="font-medium text-strong">{pack.region_names[r] ?? r}</span>
              {d && (
                <span className="text-muted">
                  by {d.signer_name}, {when(d.signed_at)}{d.carried_from ? ` (carried over from version ${d.carried_from})` : ""}
                </span>
              )}
            </span>
          );
        })}
      </div>
      <p className="text-sm text-muted">
        {one ? "One sign-off covers every region." : "Sign off only the regions whose rules you can judge. A client's drafts use this pack once that client's regions are approved."}
      </p>
    </section>
  );
}
