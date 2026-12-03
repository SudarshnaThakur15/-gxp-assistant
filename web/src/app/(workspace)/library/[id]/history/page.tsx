import { ArrowRight, CircleAlert, CircleCheck, FileText, GitCompare, RefreshCw } from "lucide-react";
import Link from "next/link";
import { Suspense } from "react";

import { Breadcrumbs, Chip, IconTile, LibraryHeader, panel, RegionBadge, when } from "@/components/library-ui";
import { ComparisonView, VersionPicker } from "@/components/pack-history";
import { ErrorNote, Skeleton } from "@/components/ui";
import { getLibraryPack, getPackComparison, settle } from "@/lib/api";
import { REGION_SHORT, type LibraryPack, type PackComparison } from "@/lib/library";
import { getCurrentPersona } from "@/lib/persona";

// What changed between two versions of a pack (VER-02), what that means for each region's approval,
// the documents built from an earlier version than one now approved (VER-05), and every version with
// its signed decisions.

export default function HistoryPage(props: PageProps<"/library/[id]/history">) {
  return (
    <Suspense fallback={<><Breadcrumbs items={[{ label: "Knowledge packs", href: "/library" }, { label: "History" }]} /><Skeleton lines={6} /></>}>
      <History params={props.params} searchParams={props.searchParams} />
    </Suspense>
  );
}

async function History({ params, searchParams }: {
  params: PageProps<"/library/[id]/history">["params"]; searchParams: PageProps<"/library/[id]/history">["searchParams"];
}) {
  const [{ id }, sp] = await Promise.all([params, searchParams]);
  const persona = await settle(getCurrentPersona());
  if (!persona.data) return <ErrorNote>API unreachable: {persona.error}</ErrorNote>;
  const pack = await settle(getLibraryPack(persona.data.current.id, id));
  if (!pack.data) return <ErrorNote>This knowledge pack could not be opened: {pack.error}</ErrorNote>;
  const p = pack.data;
  const numbers = p.versions.map((v) => v.version_no);
  const pick = (value: string | string[] | undefined, fallback: number | undefined) => {
    const n = Number(typeof value === "string" ? value : NaN);
    return numbers.includes(n) ? n : fallback;
  };
  const from = pick(sp.from, numbers.at(-2) ?? numbers[0]);
  const to = pick(sp.to, numbers.at(-1));
  const comparison = numbers.length > 1 && from !== undefined && to !== undefined && from !== to
    ? await settle(getPackComparison(persona.data.current.id, id, from, to)) : null;

  return (
    <>
      <Breadcrumbs items={[{ label: "Knowledge packs", href: "/library" }, { label: p.title, href: `/library/${p.id}` }, { label: "History" }]} />
      <LibraryHeader title={numbers.length > 1 ? "What changed" : "History"}
        actions={numbers.length > 1 && from !== undefined && to !== undefined && <VersionPicker id={p.id} versions={numbers} from={from} to={to} />}>
        Changes between two versions of {p.title}, and their effect on each region&apos;s approval.
      </LibraryHeader>

      {numbers.length < 2 ? (
        <div className={`flex flex-col items-center gap-3 px-6 py-12 text-center ${panel}`}>
          <IconTile icon={GitCompare} tone="neutral" size="lg" />
          <p className="max-w-md text-sm text-muted">Only one version so far. When the pack changes, compare its versions here.</p>
        </div>
      ) : from === to ? (
        <p className={`px-6 py-8 text-center text-sm text-muted ${panel}`}>Choose two different versions to compare.</p>
      ) : comparison && !comparison.data ? (
        <ErrorNote>The versions could not be compared: {comparison.error}</ErrorNote>
      ) : comparison?.data ? (
        <>
          <Effect pack={p} comparison={comparison.data} />
          <ComparisonView comparison={comparison.data} />
        </>
      ) : null}

      <DocumentsToUpdate pack={p} />
      <Versions pack={p} />
    </>
  );
}

function Effect({ pack, comparison }: { pack: LibraryPack; comparison: PackComparison }) {
  return (
    <section aria-labelledby="effect-title" className="flex flex-col gap-4">
      <h2 id="effect-title">Effect on approval</h2>
      <div className="grid gap-6 sm:grid-cols-[repeat(auto-fit,minmax(15rem,1fr))]">
        {pack.regions.map((r) => {
          const n = comparison.changes.filter((c) => !c.regions || c.regions.includes(r)).length;
          const name = pack.region_names[r] ?? r;
          return (
            <div key={r} className={`flex flex-col gap-4 rounded-card border p-5 shadow-card ${n ? "border-wait/30 bg-wait-bg/50" : "border-line bg-card"}`}>
              <div className="flex items-center gap-3">
                <RegionBadge region={r} className={n ? "bg-card" : "bg-sunken"} />
                <span className="text-sm font-semibold text-strong">{name}</span>
              </div>
              {n ? (
                <p className="flex flex-col gap-1">
                  <span className="inline-flex items-center gap-2 text-sm font-semibold text-wait-text"><RefreshCw aria-hidden="true" className="size-[18px] text-wait" />Needs its own approval</span>
                  <span className="pl-[26px] text-sm text-wait-text">{n} change{n === 1 ? "" : "s"} apply to clients in {name}</span>
                </p>
              ) : (
                <p className="flex flex-col gap-1">
                  <span className="inline-flex items-center gap-2 text-sm font-semibold text-ok-text"><CircleCheck aria-hidden="true" className="size-[18px] text-ok" />Approval carries over</span>
                  <span className="pl-[26px] text-sm text-faint">Nothing for {name} changed</span>
                </p>
              )}
            </div>
          );
        })}
      </div>
    </section>
  );
}

function DocumentsToUpdate({ pack }: { pack: LibraryPack }) {
  const th = "border-y border-line px-4 py-3 text-left text-xs font-semibold text-ink-2";
  return (
    <section aria-labelledby="update-title" className={`overflow-hidden ${panel}`}>
      <div className="flex flex-col gap-1 px-6 py-5">
        <h2 id="update-title">Documents to update</h2>
        <p className="text-sm text-muted">Drafts and issued documents built from an earlier version than the one now approved for their client&apos;s regions.</p>
      </div>
      {pack.to_update.length ? (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[44rem] border-collapse text-sm">
            <thead className="bg-page">
              <tr>
                <th scope="col" className={`${th} pl-6`}>Document</th>
                <th scope="col" className={th}>Client</th>
                <th scope="col" className={th}>Regions</th>
                <th scope="col" className={th}>Built from</th>
                <th scope="col" className={th}>Changes</th>
                <th scope="col" className={`${th} pr-6`}><span className="sr-only">Open</span></th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line-soft">
              {pack.to_update.map((d) => (
                <tr key={d.seq}>
                  <td className="py-4 pl-6 pr-4">
                    <span className="inline-flex items-center gap-3"><IconTile icon={FileText} tone="neutral" size="sm" /><span className="font-semibold text-strong">{d.number}</span></span>
                  </td>
                  <td className="px-4 py-4 text-body">{d.client_name}</td>
                  <td className="px-4 py-4"><span className="flex flex-wrap gap-1">{d.regions.map((r) => <Chip key={r} className="bg-sunken font-semibold text-strong">{REGION_SHORT[r] ?? r}</Chip>)}</span></td>
                  <td className="px-4 py-4 text-body">{d.from_version ? `Version ${d.from_version}` : "Unknown"}</td>
                  <td className="px-4 py-4">
                    {d.from_version
                      ? <Chip className="bg-wait-bg font-semibold text-wait-text"><RefreshCw aria-hidden="true" className="size-3" />{d.count} in version {d.to_version}</Chip>
                      : <span className="text-xs text-muted">{d.note}</span>}
                  </td>
                  <td className="py-4 pl-4 pr-6 text-right">
                    <Link href={`/drafts/${d.seq}`} className="inline-flex items-center gap-1 font-semibold text-brand-text hover:underline">Open <ArrowRight aria-hidden="true" className="size-4" /></Link>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <p className="border-t border-line-soft px-6 py-5 text-sm text-muted">None: every document is built from the latest version approved for its client&apos;s regions.</p>
      )}
    </section>
  );
}

function Versions({ pack }: { pack: LibraryPack }) {
  return (
    <section aria-labelledby="versions-title" className={`overflow-hidden ${panel}`}>
      <h2 id="versions-title" className="border-b border-line px-6 py-5">All versions</h2>
      <ol className="flex flex-col px-6 py-2">
        {[...pack.versions].reverse().map((v, i, all) => (
          <li key={v.version_no} className="flex gap-4">
            <div className="flex flex-col items-center pt-5">
              <span className={`size-2.5 rounded-full ${v.version_no === pack.version ? "bg-brand" : "bg-line-strong"}`} />
              {i < all.length - 1 && <span aria-hidden="true" className="mt-1 w-px flex-1 bg-line" />}
            </div>
            <div className="flex min-w-0 flex-1 flex-col gap-2 border-b border-line-soft py-4 last:border-0">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-semibold text-strong">Version {v.version_no}</span>
                <span className="text-sm text-faint">{v.label} · {when(v.created_at, true)}</span>
                {v.version_no === pack.version
                  ? <Chip className="bg-brand-soft font-semibold text-brand-text">Current</Chip>
                  : <Chip className="bg-sunken text-muted">Superseded</Chip>}
              </div>
              <p className="text-sm text-body">{v.summary}</p>
              <p className="break-all font-mono text-xs text-faint">SHA-256 {v.sha256}</p>
              {v.decisions.length > 0 && (
                <ul className="flex flex-col gap-1.5">
                  {v.decisions.map((d) => (
                    <li key={d.id} className="flex items-start gap-2 text-xs text-body">
                      {d.decision === "approved"
                        ? <CircleCheck aria-hidden="true" className="mt-px size-3.5 shrink-0 text-ok" />
                        : <CircleAlert aria-hidden="true" className="mt-px size-3.5 shrink-0 text-fail" />}
                      <span>
                        <span className={`font-semibold ${d.decision === "approved" ? "text-ok-text" : "text-fail-text"}`}>{REGION_SHORT[d.region] ?? d.region}: {d.decision === "approved" ? "approved" : "changes requested"}</span>
                        {" "}by {d.signer_name}, {when(d.signed_at, true)}{d.carried_from ? ` (carried over from version ${d.carried_from}: its content did not change)` : ""}
                        {d.reason ? `. ${d.reason}` : ""} · audit #{d.audit_seq}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </li>
        ))}
      </ol>
    </section>
  );
}
