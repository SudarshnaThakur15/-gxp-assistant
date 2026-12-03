"use client";

import { CalendarRange, Download, FileUp, LoaderCircle } from "lucide-react";
import { useMemo, useRef, useState } from "react";

import { btn, field } from "@/components/library-ui";
import { Card, Pill } from "@/components/ui";
import type { AuditOptions } from "@/lib/api";

type Outcome = { ok: string } | { error: string; issues: string[] } | null;

async function save(res: Response, fallback: string) {
  const blob = await res.blob();
  const name = /filename="([^"]+)"/.exec(res.headers.get("content-disposition") ?? "")?.[1] ?? fallback;
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  URL.revokeObjectURL(url);
}

// POST and download the file, or return what went wrong
async function fetchFile(path: string, init: RequestInit, fallback: string, filename: string): Promise<{ res?: Response; error?: string; issues?: string[] }> {
  try {
    const res = await fetch(path, init);
    if (!res.ok) {
      const data = await res.json().catch(() => null);
      return { error: data?.error ?? fallback, issues: data?.issues ?? [] };
    }
    await save(res.clone(), filename);
    return { res };
  } catch {
    return { error: `${fallback} Try again.`, issues: [] };
  }
}

function Result({ outcome }: { outcome: Outcome }) {
  if (!outcome) return null;
  if ("ok" in outcome) return <p className="mt-4 rounded-card border border-ok/30 bg-ok-bg px-4 py-3 text-sm text-ok-text">{outcome.ok}</p>;
  return (
    <div className="mt-4 rounded-card border border-fail/30 bg-fail-bg px-4 py-3 text-sm text-fail-text">
      <p className="font-semibold">{outcome.error}</p>
      {outcome.issues.length > 0 && (
        <ul className="mt-2 list-disc pl-5">
          {outcome.issues.slice(0, 20).map((i) => <li key={i}>{i}</li>)}
          {outcome.issues.length > 20 && <li>and {outcome.issues.length - 20} more</li>}
        </ul>
      )}
    </div>
  );
}

function Upload({ id, label, busy, onFile }: { id: string; label: string; busy: boolean; onFile: (f: File | undefined) => void }) {
  const input = useRef<HTMLInputElement>(null);
  return (
    <>
      <input ref={input} type="file" accept=".xlsx" className="sr-only" id={id}
        onChange={(e) => { onFile(e.target.files?.[0]); if (input.current) input.current.value = ""; }} />
      <label htmlFor={id} className={`${btn.primary} cursor-pointer`} aria-disabled={busy}>
        {busy ? <LoaderCircle aria-hidden="true" className="size-[18px] animate-spin" /> : <FileUp aria-hidden="true" className="size-[18px]" strokeWidth={1.75} />}
        {busy ? "Working…" : label}
      </label>
    </>
  );
}

const nextJanuary = () => `${new Date().getFullYear() + 1}-01-01`;
const label = "flex flex-col gap-1.5 text-sm font-semibold text-strong";

export function AuditTool({ options }: { options: AuditOptions }) {
  const [siteType, setSiteType] = useState(options.site_types[0]?.id ?? "");
  const defaults = useMemo(() => options.site_types.find((s) => s.id === siteType)?.areas ?? [], [options, siteType]);
  const [areas, setAreas] = useState<string[]>(defaults);
  const [markets, setMarkets] = useState<string[]>(["GB"]);
  const [qp, setQp] = useState(false);
  const [client, setClient] = useState("");
  const [site, setSite] = useState("");
  const [reference, setReference] = useState("");
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const [mode, setMode] = useState("Onsite");
  const [lead, setLead] = useState("");
  const [auditors, setAuditors] = useState("");
  const [contact, setContact] = useState("");
  const [programmeStart, setProgrammeStart] = useState(nextJanuary());
  const [busy, setBusy] = useState<string | null>(null);
  const [outcomes, setOutcomes] = useState<Record<string, Outcome>>({});

  const clientRow = options.clients.find((c) => c.id === client);
  const siteRow = clientRow?.sites.find((s) => s.name === site);
  const euGb = markets.some((m) => m === "EU" || m === "GB");
  const audit = { site_type: siteType, markets, areas, qp_certification: qp && euGb, client: clientRow?.name ?? "",
    auditee: siteRow?.name ?? "", site: siteRow?.address ?? "", reference };

  function chooseType(id: string) {
    setSiteType(id);
    setAreas(options.site_types.find((s) => s.id === id)?.areas ?? []);
  }
  const toggle = (list: string[], set: (v: string[]) => void, id: string) =>
    set(list.includes(id) ? list.filter((x) => x !== id) : [...list, id]);

  async function run(key: string, path: string, init: RequestInit, fallback: string, filename: string, ok: (r: Response) => string) {
    setBusy(key);
    setOutcomes((o) => ({ ...o, [key]: null }));
    const got = await fetchFile(path, init, fallback, filename);
    setOutcomes((o) => ({ ...o, [key]: got.res ? { ok: ok(got.res) } : { error: got.error ?? fallback, issues: got.issues ?? [] } }));
    setBusy(null);
  }
  const json = (body: unknown): RequestInit => ({ method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) });
  const upload = (file: File): RequestInit => { const f = new FormData(); f.append("file", file); return { method: "POST", body: f }; };
  const spin = (key: string) => busy === key
    ? <LoaderCircle aria-hidden="true" className="size-[18px] animate-spin" />
    : <Download aria-hidden="true" className="size-[18px]" strokeWidth={1.75} />;

  return (
    <>
      {options.status !== "approved" && (
        <p className="rounded-card border border-wait/30 bg-wait-bg px-4 py-3 text-sm text-wait-text">{options.notice}</p>
      )}

      <Card title="Audit programme" aside={<Pill tone="neutral">Excel and Word</Pill>}>
        <p className="max-w-3xl text-base leading-relaxed text-body">
          Download the inputs, list the suppliers with their category and last audit, and mark the areas to self-inspect with their risk.
          Upload it to get a dated programme for the year: urgent audits first, the rest spread across the months, each with the reason for its date.
        </p>
        <div className="mt-4 flex flex-wrap items-end gap-4">
          <label className={label}>
            Client
            <select value={client} onChange={(e) => { setClient(e.target.value); setSite(""); }} className={field}>
              <option value="">None, fill in later</option>
              {options.clients.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
            </select>
          </label>
          <label className={label}>
            Programme starts
            <input type="date" value={programmeStart} onChange={(e) => setProgrammeStart(e.target.value)} className={field} />
          </label>
          <button type="button" className={btn.secondary} disabled={busy !== null}
            onClick={() => run("template", "/audits/programme/template", json({ client, start: programmeStart, site_type: siteType }),
              "The template could not be made.", "audit programme inputs.xlsx",
              () => "Downloaded the inputs. Suppliers from the client register are already listed.")}>
            {spin("template")} Download inputs
          </button>
          <Upload id="programme-upload" label="Upload filled inputs" busy={busy === "programme"}
            onFile={(f) => f && run("programme", "/audits/programme", upload(f), "The programme inputs could not be read.", "audit programme.zip",
              (r) => `Drafted the programme: ${r.headers.get("x-audits")} audits, ${r.headers.get("x-days")} audit days`
                + (r.headers.get("x-overdue") !== "0" ? `, ${r.headers.get("x-overdue")} overdue at the start.` : "."))} />
        </div>
        <Result outcome={outcomes.template ?? null} />
        <Result outcome={outcomes.programme ?? null} />
      </Card>

      <Card title="One audit: plan and checklist" aside={<Pill tone="neutral">Word and Excel</Pill>}>
        <div className="grid gap-5 lg:grid-cols-2">
          <div className="flex flex-col gap-4">
            <label className={label}>
              Kind of site
              <select value={siteType} onChange={(e) => chooseType(e.target.value)} className={field}>
                {options.site_types.map((s) => <option key={s.id} value={s.id}>{s.title}</option>)}
              </select>
            </label>
            <fieldset className="flex flex-col gap-1.5">
              <legend className="mb-1.5 text-sm font-semibold text-strong">Markets the site supplies</legend>
              <div className="flex flex-wrap gap-4">
                {options.markets.map((m) => (
                  <label key={m} className="flex items-center gap-2 text-sm text-body">
                    <input type="checkbox" className="size-[18px] accent-brand" checked={markets.includes(m)}
                      onChange={() => toggle(markets, setMarkets, m)} /> {m}
                  </label>
                ))}
              </div>
            </fieldset>
            {euGb && (
              <label className="flex items-center gap-2 text-sm text-body">
                <input type="checkbox" className="size-[18px] accent-brand" checked={qp} onChange={() => setQp(!qp)} />
                A Qualified Person at the site certifies batches
              </label>
            )}
            {clientRow && clientRow.sites.length > 0 && (
              <label className={label}>
                Site to audit ({clientRow.name})
                <select value={site} onChange={(e) => setSite(e.target.value)} className={field}>
                  <option value="">Fill in later</option>
                  {clientRow.sites.map((s) => <option key={s.name} value={s.name}>{s.name}</option>)}
                </select>
              </label>
            )}
            <div className="grid gap-4 sm:grid-cols-2">
              <label className={label}>
                Audit reference
                <input value={reference} onChange={(e) => setReference(e.target.value)} maxLength={60} className={field} placeholder="e.g. BLF-AUD-0142" />
              </label>
              <label className={label}>
                Mode
                <select value={mode} onChange={(e) => setMode(e.target.value)} className={field}>
                  <option>Onsite</option><option>Remote</option>
                </select>
              </label>
              <label className={label}>
                First audit day
                <input type="date" value={start} onChange={(e) => { setStart(e.target.value); if (!end || end < e.target.value) setEnd(e.target.value); }} className={field} />
              </label>
              <label className={label}>
                Last audit day
                <input type="date" value={end} min={start} onChange={(e) => setEnd(e.target.value)} className={field} />
              </label>
              <label className={label}>
                Lead auditor
                <input value={lead} onChange={(e) => setLead(e.target.value)} maxLength={120} className={field} />
              </label>
              <label className={label}>
                Auditee contact
                <input value={contact} onChange={(e) => setContact(e.target.value)} maxLength={200} className={field} />
              </label>
            </div>
            <label className={label}>
              Other auditors
              <input value={auditors} onChange={(e) => setAuditors(e.target.value)} maxLength={300} className={field} />
            </label>
          </div>
          <fieldset>
            <legend className="mb-2 text-sm font-semibold text-strong">Areas to audit</legend>
            <div className="grid gap-2 sm:grid-cols-2">
              {options.areas.map((a) => (
                <label key={a.id} className="flex items-start gap-2 text-sm text-body">
                  <input type="checkbox" className="mt-0.5 size-[18px] shrink-0 accent-brand" checked={areas.includes(a.id)}
                    onChange={() => toggle(areas, setAreas, a.id)} />
                  <span>{a.title}{defaults.includes(a.id) ? "" : <span className="text-muted"> (not usual for this site)</span>}</span>
                </label>
              ))}
            </div>
          </fieldset>
        </div>
        <div className="mt-5 flex flex-wrap items-center gap-3">
          <button type="button" className={btn.primary} disabled={busy !== null || !markets.length || !areas.length || !start}
            title={start ? undefined : "Give the first audit day"}
            onClick={() => run("plan", "/audits/plan", json({ ...audit, start, end, mode, lead, auditors, contact }),
              "The audit plan could not be made.", "audit plan.docx", () => "Downloaded the audit plan.")}>
            {busy === "plan" ? <LoaderCircle aria-hidden="true" className="size-[18px] animate-spin" /> : <CalendarRange aria-hidden="true" className="size-[18px]" strokeWidth={1.75} />}
            Download audit plan
          </button>
          <button type="button" className={btn.secondary} disabled={busy !== null || !markets.length || !areas.length}
            onClick={() => run("checklist", "/audits/checklist", json({ ...audit, start, end, mode, lead, auditors, contact }), "The checklist could not be made.", "audit checklist.xlsx",
              () => "Downloaded the checklist. Grade every row during the audit, then upload it below.")}>
            {spin("checklist")} {busy === "checklist" ? "Making the checklist…" : "Download checklist"}
          </button>
        </div>
        <Result outcome={outcomes.plan ?? null} />
        <Result outcome={outcomes.checklist ?? null} />
      </Card>

      <Card title="Report, observation letter and CAPA response form" aside={<Pill tone="neutral">Word</Pill>}>
        <p className="max-w-2xl text-base leading-relaxed text-body">
          Upload the filled checklist. Each observation quotes the requirement it is graded against and gets a response date
          from its grade. The findings and grades stay exactly as you wrote them.
        </p>
        <div className="mt-5">
          <Upload id="audit-upload" label="Upload filled checklist" busy={busy === "report"}
            onFile={(f) => f && run("report", "/audits/report", upload(f), "The checklist could not be read.", "audit documents.zip",
              (r) => { const n = r.headers.get("x-observations"); return `Drafted the report, observation letter and CAPA response form${n ? ` (${n} observation${n === "1" ? "" : "s"})` : ""}.`; })} />
        </div>
        <Result outcome={outcomes.report ?? null} />
      </Card>
    </>
  );
}
