"use client";

import { Check, CircleAlert, CircleCheck, Lock, PenLine, ShieldCheck, TriangleAlert } from "lucide-react";
import Link from "next/link";
import { useActionState, useState } from "react";

import { decidePack, type DecisionState } from "@/app/library-actions";
import { btn, field, IconTile, packIcon, panel, RegionBadge } from "@/components/library-ui";
import { STATE_TEXT, typeLabel, type LibraryPack } from "@/lib/library";

const NO_DECISION: DecisionState = { error: null, signature: null };

// An SME decision as three steps: the regions, the decision, the signature. The decision is an
// electronic signature: the password is re-entered and the meaning is shown before signing.
export function PackSignForm({ pack, me }: { pack: LibraryPack; me: string }) {
  const [state, formAction, pending] = useActionState(decidePack.bind(null, pack.id, pack.version), NO_DECISION);
  const [regions, setRegions] = useState<string[]>(pack.regions.filter((r) => pack.status[r] !== "approved"));
  const [decision, setDecision] = useState<"approved" | "changes_requested">("approved");
  const names = regions.map((r) => pack.region_names[r] ?? r);
  const list = names.length > 1 ? `${names.slice(0, -1).join(", ")} and ${names.at(-1)}` : names[0] ?? "";
  const openComments = pack.feedback.filter((f) => f.status === "open").length;
  const toggle = (r: string) => setRegions((now) => now.includes(r) ? now.filter((x) => x !== r) : pack.regions.filter((x) => x === r || now.includes(x)));

  if (state.signature) {
    return (
      <div className={`flex flex-col items-center gap-4 px-6 py-12 text-center ${panel}`}>
        <IconTile icon={CircleCheck} tone="ok" size="lg" />
        <div className="flex max-w-lg flex-col gap-1">
          <h2>Signed</h2>
          <p role="status" className="text-sm text-body">{state.signature}</p>
        </div>
        <div className="flex flex-wrap justify-center gap-3">
          <Link href={`/library/${pack.id}`} className={btn.primary}>Back to the pack</Link>
          <Link href="/library" className={btn.secondary}>All knowledge packs</Link>
        </div>
      </div>
    );
  }

  const step = (n: number, title: string, hint: string, children: React.ReactNode, last = false) => (
    <div className="flex gap-5">
      <div className="flex flex-col items-center gap-2">
        <span className={`inline-flex size-8 shrink-0 items-center justify-center rounded-full text-sm font-semibold ${last ? "border-2 border-brand bg-card text-brand-text" : "bg-brand text-white"}`}>{n}</span>
        {!last && <span aria-hidden="true" className="w-0.5 flex-1 rounded-full bg-line-soft" />}
      </div>
      <fieldset className={`flex min-w-0 flex-1 flex-col gap-4 pt-1 ${last ? "" : "pb-8"}`}>
        <legend className="contents">
          <span className="flex flex-col gap-1">
            <span className="text-base font-semibold text-strong">{title}</span>
            <span className="text-sm text-muted">{hint}</span>
          </span>
        </legend>
        {children}
      </fieldset>
    </div>
  );

  return (
    <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_21rem]">
      <form action={formAction} aria-busy={pending} className={`p-6 sm:p-8 ${panel}`}>
        {step(1, "Choose regions", "Decide only for the regions you can judge. The others stay as they are.", (
          <div className="grid gap-3 sm:grid-cols-[repeat(auto-fit,minmax(10.5rem,1fr))]">
            {pack.regions.map((r) => {
              const on = regions.includes(r);
              return (
                <label key={r} className={`flex cursor-pointer flex-col gap-3 rounded-xl border p-4 ${on ? "border-brand bg-brand-soft shadow-[inset_0_0_0_1px_var(--color-brand)]" : "border-line bg-card hover:bg-page"}`}>
                  <span className="flex items-center justify-between">
                    <RegionBadge region={r} className={on ? "bg-card" : "bg-sunken"} />
                    <input type="checkbox" name="region" value={r} checked={on} onChange={() => toggle(r)} className="size-[18px] accent-brand" />
                  </span>
                  <span className="flex flex-col gap-0.5">
                    <span className="text-sm font-semibold text-strong">{pack.region_names[r] ?? r}</span>
                    <span className="text-sm text-muted">{STATE_TEXT[pack.status[r]]}</span>
                  </span>
                </label>
              );
            })}
          </div>
        ))}

        {step(2, "Your decision", "Applies to every region you picked.", (
          <>
            <div className="grid gap-3 sm:grid-cols-2">
              {([
                ["approved", "Approve", "Content reviewed and approved for drafting.", CircleCheck, "ok"],
                ["changes_requested", "Request changes", "Not approved. Say what needs to change.", CircleAlert, "fail"],
              ] as const).map(([id, label, hint, Icon, tone]) => {
                const on = decision === id;
                const ring = tone === "ok" ? "border-ok bg-ok-bg/50 shadow-[inset_0_0_0_1px_var(--color-ok)]" : "border-fail bg-fail-bg/50 shadow-[inset_0_0_0_1px_var(--color-fail)]";
                return (
                  <label key={id} className={`flex cursor-pointer items-start gap-3 rounded-xl border p-4 ${on ? ring : "border-line bg-card hover:bg-page"}`}>
                    <IconTile icon={Icon} tone={tone} />
                    <span className="flex flex-1 flex-col gap-0.5">
                      <span className="text-sm font-semibold text-strong">{label}</span>
                      <span className="text-sm text-muted">{hint}</span>
                    </span>
                    <input type="radio" name="decision" value={id} checked={on} onChange={() => setDecision(id)}
                      className={`mt-0.5 size-[18px] ${tone === "ok" ? "accent-ok" : "accent-fail"}`} />
                  </label>
                );
              })}
            </div>
            <label className="flex flex-col gap-1.5 text-sm font-medium text-strong">
              <span className="flex justify-between gap-2">
                {decision === "approved" ? "Comment" : "Changes needed"}
                <span className="text-sm font-normal text-faint">{decision === "approved" ? "Optional when approving" : "Required"}</span>
              </span>
              <textarea name="reason" rows={3} maxLength={2000} required={decision === "changes_requested"} className={`${field} resize-y font-normal`} />
            </label>
          </>
        ))}

        {step(3, "Sign", "Your password confirms it is you.", (
          <>
            <div className="flex items-start gap-3 rounded-xl border border-line-soft bg-page/70 p-4">
              <IconTile icon={PenLine} tone="neutral" size="sm" />
              <p className="text-sm text-body">
                Signing as <strong className="font-semibold text-strong">{me}</strong>. Meaning:{" "}
                <em>{decision === "approved"
                  ? `content reviewed and approved for drafting${list ? ` for clients in ${list}` : ""}.`
                  : "not approved; the changes needed are recorded with your signature."}</em>
                {decision === "approved" && " Drafts for clients whose regions are all approved no longer carry the not-compliance-ready notice."}
              </p>
            </div>
            <label className="flex flex-col gap-1.5 text-sm font-medium text-strong">
              Signing password
              <span className="relative">
                <Lock aria-hidden="true" className="pointer-events-none absolute left-3.5 top-1/2 size-[18px] -translate-y-1/2 text-muted" strokeWidth={1.75} />
                <input name="password" type="password" required autoComplete="current-password" className={`${field} h-11 pl-10 font-normal`} />
              </span>
            </label>
            {state.error && <p role="alert" className="rounded-lg bg-fail-bg px-4 py-3 text-sm text-fail-text">{state.error}</p>}
            <div className="flex flex-wrap items-center justify-end gap-3 pt-2">
              <Link href={`/library/${pack.id}`} className={`${btn.secondary} h-11`}>Cancel</Link>
              <button type="submit" disabled={pending || !regions.length} className={`${btn.primary} h-11 px-5`}>
                <ShieldCheck aria-hidden="true" className="size-[18px]" strokeWidth={1.75} />
                {pending ? "Signing…" : `Sign for ${regions.length} region${regions.length === 1 ? "" : "s"}`}
              </button>
            </div>
          </>
        ), true)}
      </form>

      <aside aria-label="What you are signing" className="flex flex-col gap-4">
        <section className={`overflow-hidden ${panel}`}>
          <div className="flex items-center gap-3 border-b border-line-soft p-5">
            <IconTile icon={packIcon(pack.kind)} />
            <div className="flex min-w-0 flex-col">
              <h2>{pack.title}</h2>
              <p className="text-sm text-faint">{typeLabel(pack.doc_type)} · {pack.code}</p>
            </div>
          </div>
          <dl className="px-5 py-1 text-sm">
            {([
              ["Version", `${pack.version} (${pack.label})`],
              ["Fingerprint", <span key="sha" title={pack.sha256} className="font-mono text-xs">{pack.sha256.slice(0, 12)}…</span>],
              ["Regions", regions.length ? regions.join(", ") : "None chosen"],
              ["Decision", decision === "approved"
                ? <span key="d" className="inline-flex h-6 items-center gap-1 rounded-full bg-ok-bg px-2 text-xs font-semibold text-ok-text"><Check aria-hidden="true" className="size-3.5" />Approve</span>
                : <span key="d" className="inline-flex h-6 items-center gap-1 rounded-full bg-fail-bg px-2 text-xs font-semibold text-fail-text"><CircleAlert aria-hidden="true" className="size-3.5" />Request changes</span>],
            ] as const).map(([label, value]) => (
              <div key={label} className="flex items-center gap-3 border-b border-line-soft py-3 last:border-0">
                <dt className="text-faint">{label}</dt>
                <dd className="ml-auto text-right font-medium text-strong">{value}</dd>
              </div>
            ))}
          </dl>
        </section>
        {openComments > 0 && (
          <section className="flex gap-3 rounded-card border border-wait/30 bg-wait-bg p-4">
            <TriangleAlert aria-hidden="true" className="size-5 shrink-0 text-wait" strokeWidth={1.75} />
            <div className="flex flex-col gap-1">
              <h2 className="text-sm text-wait-text">{openComments} comment{openComments === 1 ? " is" : "s are"} still open</h2>
              <p className="text-sm text-wait-text">You can sign anyway; {openComments === 1 ? "it stays" : "they stay"} on record.</p>
              <Link href={`/library/${pack.id}?tab=comments`} className="mt-1 text-sm font-semibold text-wait-text underline">See the comments</Link>
            </div>
          </section>
        )}
        <p className="flex items-start gap-2 px-1 text-xs text-faint">
          <Lock aria-hidden="true" className="mt-0.5 size-3.5 shrink-0" />
          Your password is never stored. The decision and its meaning go into the audit trail.
        </p>
      </aside>
    </div>
  );
}
