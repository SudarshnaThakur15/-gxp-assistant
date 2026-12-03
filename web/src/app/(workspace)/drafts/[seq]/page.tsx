import { Download } from "lucide-react";
import Link from "next/link";
import { Suspense } from "react";

import { DisclosureSummary, LinkArrow } from "@/components/icons";
import { DraftPreview } from "@/components/draft-preview";
import { btn } from "@/components/library-ui";
import { PackChanges } from "@/components/pack-changes";
import { SopPreview } from "@/components/sop-preview";
import { ReviewAuditDetails, ReviewBackLink, ReviewWorkspace } from "@/components/review-workspace";
import { SignForm } from "@/components/sign-form";
import { Card, citationHref, ErrorNote, formatTime, Code, PageHeader, Pill, Skeleton } from "@/components/ui";
import { getDraft, settle, type DraftDetail } from "@/lib/api";
import { DRAFT_STATUS, SOURCE_LABEL } from "@/lib/drafts";
import { SOURCE_TEXT, type SopBlock } from "@/lib/sop";
import { getCurrentPersona } from "@/lib/persona";

export default function DraftPage(props: PageProps<"/drafts/[seq]">) {
  return (
    <>
      <Suspense fallback={<Skeleton lines={6} />}>
        <Draft params={props.params} />
      </Suspense>
    </>
  );
}

async function Draft({ params }: { params: PageProps<"/drafts/[seq]">["params"] }) {
  const raw = (await params).seq;
  const seq = Number(raw);
  const persona = await settle(getCurrentPersona());
  if (!persona.data) return <ErrorNote>API unreachable: {persona.error}</ErrorNote>;
  const me = persona.data.current;
  const res = Number.isInteger(seq) ? await settle(getDraft(me.id, seq)) : null;
  if (!res?.data) {
    return <ErrorNote>Draft #{raw} is not visible to {me.name}. A draft is visible to the people on its client&apos;s engagement.</ErrorNote>;
  }
  const d = res.data;
  const status = DRAFT_STATUS[d.status];
  const keyFields = d.fields.filter((f) => f.value !== null && (
    f.source === "override" || f.source === "library" || f.register_value != null
    || ["client_name", "client_signatory_name", "site_name", "site_address", "audit_start", "audit_end",
      "project_title", "project_start", "project_end", "pricing", "total_fee"].includes(f.name)
  ));
  const stamp = d.status === "approved" ? "APPROVED" : d.status === "rejected" ? "DRAFT · REJECTED" : "DRAFT · NOT APPROVED";
  const viewingAsReviewer = me.can_sign && d.author !== me.id;

  const sop = d.kind === "sop";
  const title = sop && !/\bSOP\b/.test(d.template.title) ? `${d.template.title} SOP` : d.template.title;
  const evidence = sop ? <SopEvidence d={d} /> : (
    <>
      {d.estimate && <EstimateCard seq={d.seq} est={d.estimate} />}
      <Card title="Key values for review">
        <FieldEvidence fields={keyFields} />
      </Card>
      <details className="rounded-card border border-line bg-card px-5 py-4">
        <DisclosureSummary className="font-semibold text-strong">Values and sources ({d.fields.length})</DisclosureSummary>
        <p className="mt-1 text-sm text-muted">Every value in the document and where it came from.</p>
        <div className="mt-3"><FieldEvidence fields={d.fields} /></div>
      </details>
    </>
  );
  const audit = (
    <>
      <p>Draft audit #{d.seq} · Template v{d.template.version}</p>
      {d.revises && (
        <Link href={`/drafts/${d.revises}`} className="font-semibold text-brand-text hover:underline">
          View version {d.version - 1} and its review
        </Link>
      )}
      <p className="break-all">{d.filename} · SHA-256 <Code mono>{d.file_sha256}</Code></p>
      {d.review && <p>{d.review.signature} · Review audit #{d.review.receipt.audit_seq}</p>}
      {d.review?.approved_file_sha256 && (
        <p className="break-all">{d.review.approved_filename} · SHA-256 <Code mono>{d.review.approved_file_sha256}</Code></p>
      )}
    </>
  );
  const preview = (
    <section id="draft-preview" aria-labelledby="draft-preview-title" className="flex min-w-0 scroll-mt-6 flex-col gap-3">
      <h2 id="draft-preview-title">Document preview</h2>
      {d.preview && sop ? (
        <SopPreview blocks={d.preview as unknown as SopBlock[]}
          stamp={d.status === "approved" ? "APPROVED FOR ISSUE TO CLIENT · STILL A DRAFT SOP" : stamp} />
      ) : d.preview ? (
        <DraftPreview blocks={d.preview} stamp={stamp} />
      ) : (
        <ErrorNote>No preview: the template has changed since this draft. The recorded Word file shows it exactly.</ErrorNote>
      )}
      {!sop && <p className="text-xs text-muted">{d.template.notice}</p>}
    </section>
  );

  // What happens next, in one line, in the colour of the status.
  const next = d.status === "approved"
    ? { tone: "bg-ok-bg text-ok-text", text: sop
      ? "Approved for issue to the client as a draft SOP. The client approves the SOP in its own document system."
      : "Approved. The Word file is ready to issue for client signature." }
    : d.status === "rejected"
      ? { tone: "bg-fail-bg text-fail-text", text: `Returned by the QP reviewer: ${d.review?.reason ?? "no reason recorded."}` }
      : d.can_review
        ? { tone: "bg-brand-soft text-brand-text", text: d.template.unchanged
          ? (sop ? "Your signature is needed before this draft SOP can be issued to the client."
            : "Your signature is needed before this draft can be issued for client signature.")
          : sop ? "The knowledge pack changed since this draft. Reject it so the author can generate a version from the current pack."
            : "The master template changed since this draft. Reject it so the author can generate a version from the current template." }
        : { tone: "bg-wait-bg text-wait-text", text: "A QP reviewer signs next. Then the Word file can be issued." };

  return (
    <>
      {viewingAsReviewer
        ? <ReviewBackLink href="/reviews?tab=drafts" />
        : <Link href="/drafts" className="w-fit text-sm font-medium text-brand-text hover:underline"><LinkArrow direction="left" /> Drafts</Link>}
      <PageHeader title={title}
        actions={<>
          <Pill tone={status.tone} className="h-8 px-3 text-sm">{status.label}</Pill>
          {d.review?.approved_filename && (
            <a href={`/drafts/${d.seq}/file?kind=approved`} className={btn.primary}>
              <Download aria-hidden="true" className="size-[18px]" strokeWidth={1.75} /> Approved Word file
            </a>
          )}
          <a href={`/drafts/${d.seq}/file?kind=draft`} className={btn.secondary}>
            <Download aria-hidden="true" className="size-[18px]" strokeWidth={1.75} /> {d.review?.approved_filename ? "Recorded draft" : "Download draft"}
          </a>
          {sop && d.template.unchanged && (
            <a href={`/drafts/${d.seq}/training`} className={btn.secondary}>
              <Download aria-hidden="true" className="size-[18px]" strokeWidth={1.75} /> Training deck
            </a>
          )}
          {d.estimate && (
            <a href={`/drafts/${d.seq}/workbook`} className={btn.secondary}>
              <Download aria-hidden="true" className="size-[18px]" strokeWidth={1.75} /> Workbook
            </a>
          )}
          {d.can_revise && (
            <Link href={sop ? `/drafts/sop/new?revise=${d.seq}` : `/drafts/new?revise=${d.seq}`} className={btn.primary}>Revise draft</Link>
          )}
          {d.revised_by && <Link href={`/drafts/${d.revised_by}`} className={btn.primary}>Open version {d.version + 1}</Link>}
        </>}>
        {d.client_name} · <Code>{d.number}</Code> · Version {d.version} · {d.author_name}, {formatTime(d.recorded_at)}
      </PageHeader>
      <p role="status" className={`rounded-lg px-4 py-3 text-sm font-medium ${next.tone}`}>{next.text}</p>
      {d.update && (
        <Card title="Knowledge pack updated: this document needs an update">
          <div className="flex flex-col gap-3 text-sm">
            <p className="text-body">
              {d.update.from_version
                ? `Built from pack version ${d.update.from_version}. Version ${d.update.to_version} is now SME-approved for the client's regions (${d.update.regions.join(", ")}), with ${d.update.count} change${d.update.count === 1 ? "" : "s"} that apply. Revise the draft to take them up.`
                : d.update.note}
            </p>
            {d.update.changes && <PackChanges changes={d.update.changes} />}
            <Link href={d.update.from_version ? `/library/${d.update.pack}/history?from=${d.update.from_version}&to=${d.update.to_version}` : `/library/${d.update.pack}`}
              className="w-fit font-semibold text-brand-text hover:underline">
              {d.update.from_version ? "See what changed in the knowledge pack" : "Open the knowledge pack"} <LinkArrow />
            </Link>
          </div>
        </Card>
      )}
      {sop && <SopSummary d={d} />}

      {d.can_review ? (
        <ReviewWorkspace draft={preview} evidence={evidence} audit={audit}
          decision={
            <>
              {!d.template.unchanged && (
                <ErrorNote>The current {sop ? "knowledge pack" : "template"} is required for approval. You can still reject this draft.</ErrorNote>
              )}
              <SignForm draftSeq={d.seq} signerName={me.name} approvalBlocked={!d.template.unchanged} meanings={d.meanings} />
            </>
          }
        />
      ) : (
        <div className="grid items-start gap-6 xl:grid-cols-[minmax(0,1fr)_minmax(0,1.05fr)]">
          <div className="flex min-w-0 flex-col gap-5">
            {evidence}
            <ReviewAuditDetails>{audit}</ReviewAuditDetails>
          </div>
          {preview}
        </div>
      )}
    </>
  );
}

function FieldEvidence({ fields }: { fields: DraftDetail["fields"] }) {
  return (
    <dl className="divide-y divide-line-soft text-sm">
      {fields.map((f) => (
        <div key={f.name} className="grid gap-1 py-2 sm:grid-cols-[minmax(0,1fr)_minmax(0,1.3fr)]">
          <dt className="text-muted">{f.label}</dt>
          <dd className="min-w-0 break-words text-strong">
            {f.display || <span className="text-faint">Left out</span>}
            {f.value !== null && <span className="block text-xs text-muted">{SOURCE_LABEL[f.source]}</span>}
            {f.register_value != null && <span className="block text-xs text-muted">Register value: {f.register_value}</span>}
            {f.calculated_value != null && <span className="block text-xs text-muted">Calculated value: {String(f.calculated_value)}</span>}
            {f.rule && <span className="block text-xs text-muted">{f.rule}</span>}
            {f.citation && (
              <Link href={citationHref(f.citation)} className="block text-xs font-medium text-brand-text hover:underline">
                Source: {f.citation.doc} v{f.citation.version} <LinkArrow />
              </Link>
            )}
          </dd>
        </div>
      ))}
    </dl>
  );
}

const CONFIRM = "Q-policy"; // a PQP proposal for one of the client's own decisions

// Three numbers that say where an SOP draft stands.
function SopSummary({ d }: { d: DraftDetail }) {
  const applying = (d.coverage ?? []).filter((c) => c.applies);
  const met = applying.filter((c) => c.met_by.length).length;
  const confirm = (d.warnings ?? []).filter((w) => w.code === CONFIRM).length;
  const stats = [
    { value: `${met} of ${applying.length}`, label: "requirements met", tone: met === applying.length ? "text-ok-text" : "text-wait-text" },
    { value: String(confirm), label: confirm === 1 ? "answer to confirm with the client" : "answers to confirm with the client", tone: confirm ? "text-wait-text" : "text-ok-text" },
    { value: String(d.fields.length), label: "values recorded with their source", tone: "text-strong" },
  ];
  return (
    <section aria-label="Summary" className="grid gap-px overflow-hidden rounded-card border border-line bg-line sm:grid-cols-3">
      {stats.map((s) => (
        <div key={s.label} className="flex flex-col gap-0.5 bg-card px-5 py-4">
          <span className={`text-xl font-semibold leading-tight ${s.tone}`}>{s.value}</span>
          <span className="text-sm text-muted">{s.label}</span>
        </div>
      ))}
    </section>
  );
}

// An SOP draft's evidence: the answers (the PQP proposals the client must confirm tagged in place), any
// other points to check, which requirements the draft meets, and every value with its source.
function SopEvidence({ d }: { d: DraftDetail }) {
  const decisions = d.fields.filter((f) => f.by === "consultant" || (f.source as string) === "answer");
  const toConfirm = new Set((d.warnings ?? []).filter((w) => w.code === CONFIRM).map((w) => w.where));
  const others = (d.warnings ?? []).filter((w) => w.code !== CONFIRM);
  const applying = (d.coverage ?? []).filter((c) => c.applies);
  const ordered = [...decisions].sort((a, b) => Number(toConfirm.has(b.name)) - Number(toConfirm.has(a.name)));
  return (
    <>
      <Card title="Answers">
        <p className="-mt-2 mb-2 text-sm text-muted">
          Given by PQP unless marked.{toConfirm.size > 0 && ` The ${toConfirm.size} tagged are PQP proposals: confirm each with the client before issue. The QP reviewer sees this list.`}
        </p>
        <dl className="divide-y divide-line-soft text-sm">
          {ordered.map((f) => (
            <div key={f.name} className="grid gap-1 py-2.5 sm:grid-cols-[minmax(0,1fr)_minmax(0,1.1fr)] sm:gap-4">
              <dt className="text-body">{f.label}</dt>
              <dd className="flex min-w-0 flex-col items-start gap-1 break-words font-medium text-strong">
                {f.display || <span className="font-normal text-faint">Left out</span>}
                {(toConfirm.has(f.name) || f.by === "client" || (f.source && (f.source as string) !== "answer") || f.note) && (
                  <span className="flex flex-wrap items-center gap-1.5 text-xs font-normal text-muted">
                    {toConfirm.has(f.name) && <Pill tone="wait">Confirm with client</Pill>}
                    {f.by === "client" && <Pill tone="info">Given by the client</Pill>}
                    {f.source && (f.source as string) !== "answer" && <span>{SOURCE_TEXT[f.source as keyof typeof SOURCE_TEXT] ?? f.source}</span>}
                    {f.note && <span>{f.note}</span>}
                  </span>
                )}
              </dd>
            </div>
          ))}
        </dl>
      </Card>
      {others.length > 0 && (
        <Card title={`Other points to check (${others.length})`}>
          <ul className="flex flex-col gap-2 text-sm">
            {others.map((w, i) => <li key={i}><span className="font-semibold text-strong">{w.label}</span>: {w.message}</li>)}
          </ul>
        </Card>
      )}
      <details className="rounded-card border border-line bg-card px-5 py-4">
        <DisclosureSummary className="font-semibold text-strong">
          Requirement coverage ({applying.filter((c) => c.met_by.length).length} of {applying.length} met)
        </DisclosureSummary>
        <p className="mt-1 text-sm text-muted">The regulatory requirements this SOP must address, and the part of the draft that meets each.</p>
        <ul className="mt-3 space-y-1.5 text-sm">
          {applying.map((c) => (
            <li key={c.id}>
              <span className="font-semibold text-strong">{c.source_title.split(":")[0]} {c.locator}</span>
              <span className="text-muted"> · met by {c.met_by.join(", ") || "nothing"}</span>
            </li>
          ))}
        </ul>
      </details>
      <details className="rounded-card border border-line bg-card px-5 py-4">
        <DisclosureSummary className="font-semibold text-strong">Values and sources ({d.fields.length})</DisclosureSummary>
        <p className="mt-1 text-sm text-muted">Every value in the document and where it came from.</p>
        <dl className="mt-3 divide-y divide-line-soft text-sm">
          {d.fields.map((f) => (
            <div key={f.name} className="grid gap-1 py-2 sm:grid-cols-[minmax(0,1fr)_minmax(0,1.3fr)]">
              <dt className="text-muted">{f.label}</dt>
              <dd className="min-w-0 break-words text-strong">{f.display}</dd>
            </div>
          ))}
        </dl>
      </details>
    </>
  );
}

// The price behind a statement of work, for PQP's reviewer: what it costs, what the client pays and the
// margin against the minimum. Internal: drafts are visible only inside PQP, and none of this is in the
// client's document.
function EstimateCard({ seq, est }: { seq: number; est: NonNullable<DraftDetail["estimate"]> }) {
  const t = est.totals;
  const money = (n: number) => `${est.currency === "USD" ? "$" : `${est.currency} `}${Math.round(n).toLocaleString("en-US")}`;
  const pct = (n: number) => `${(n * 100).toFixed(1)}%`;
  return (
    <Card title="Price and margin" aside={<a href={`/drafts/${seq}/workbook`} className="text-sm font-semibold text-brand-text hover:underline">Download the workbook</a>}>
      {est.below_minimum && (
        <p role="note" className="mb-4 rounded-lg bg-fail-bg px-3 py-2 text-sm font-medium text-fail-text">
          The margin is below the {pct(est.minimum_margin)} minimum. Approving this draft approves the price.
        </p>
      )}
      <dl className="grid grid-cols-2 gap-3 text-sm sm:grid-cols-4">
        {([
          [est.pricing === "tm" ? "Estimated fee" : "Fee", money(t.price), t.discount ? `after ${pct(t.discount_rate)} discount` : est.profile.label],
          ["Internal cost", money(t.cost), `${t.days.toLocaleString("en-US")} days of effort`],
          ["Margin", pct(t.margin_pct), money(t.margin)],
          ["Optional extras", money(t.optional_price), "not in the fee"],
        ] as const).map(([label, value, note]) => (
          <div key={label}>
            <dt className="text-xs font-medium text-muted">{label}</dt>
            <dd className={`text-lg font-semibold tabular-nums ${label === "Margin" ? (est.below_minimum ? "text-fail-text" : "text-ok-text") : "text-strong"}`}>{value}</dd>
            <dd className="text-xs text-muted">{note}</dd>
          </div>
        ))}
      </dl>
      {est.by_role.length > 0 && (
        <table className="mt-4 w-full text-sm">
          <thead><tr className="border-b border-line bg-page text-left text-xs font-semibold text-ink-2">
            <th scope="col" className="px-2 py-1.5">Role</th><th scope="col" className="px-2 py-1.5 text-right">Days</th>
            <th scope="col" className="px-2 py-1.5 text-right">Cost</th><th scope="col" className="px-2 py-1.5 text-right">Fee</th>
          </tr></thead>
          <tbody className="divide-y divide-line-soft">
            {est.by_role.map((r) => (
              <tr key={r.code}><td className="px-2 py-1.5">{r.name}</td><td className="px-2 py-1.5 text-right tabular-nums">{r.days}</td>
                <td className="px-2 py-1.5 text-right tabular-nums">{money(r.cost)}</td><td className="px-2 py-1.5 text-right tabular-nums">{money(r.price)}</td></tr>
            ))}
          </tbody>
        </table>
      )}
    </Card>
  );
}
