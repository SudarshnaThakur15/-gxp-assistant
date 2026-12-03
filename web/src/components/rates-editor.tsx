"use client";

import { Plus, Trash2 } from "lucide-react";
import { useState, useTransition } from "react";

import { saveRates } from "@/app/actions";
import { btn, panel } from "@/components/library-ui";
import type { RateCard, RateSettings } from "@/lib/api";

// PQP's rate card: entered once, used by every statement of work. Cost is what an hour costs PQP; the
// client rate is the list price per hour. Profiles scale client rates (a framework agreement is cheaper).

const cell = "h-9 w-full rounded-md border border-line-control bg-card px-2 text-sm text-strong focus:border-brand disabled:bg-sunken";
const num = `${cell} text-right tabular-nums`;
type Row = { code: string; name: string; discipline: string; cost: string; rate: string };

export function RatesEditor({ settings }: { settings: RateSettings }) {
  const c = settings.card;
  const [rows, setRows] = useState<Row[]>(Object.entries(c.roles).map(([code, r]) => ({
    code, name: r.name, discipline: r.discipline, cost: String(r.cost), rate: String(r.rate) })));
  const [currency, setCurrency] = useState(c.currency);
  const [label, setLabel] = useState(settings.source === "pqp" ? c.label : "PQP rates");
  const [hours, setHours] = useState(String(c.hours_per_day));
  const [minMargin, setMinMargin] = useState(String(Math.round(c.minimum_margin * 100)));
  const [maxDiscount, setMaxDiscount] = useState(String(Math.round(c.max_discount * 100)));
  const [travel, setTravel] = useState(String(c.travel_per_onsite_day));
  const [framework, setFramework] = useState(String(Math.round((c.profiles.framework?.multiplier ?? 0.9) * 100)));
  const [saving, start] = useTransition();
  const [result, setResult] = useState<{ ok?: string; error?: string; problems?: string[] } | null>(null);
  const edit = settings.can_edit;
  const update = (i: number, patch: Partial<Row>) => setRows(rows.map((r, j) => (j === i ? { ...r, ...patch } : r)));

  function save() {
    const card: RateCard = {
      currency, label, hours_per_day: Number(hours), minimum_margin: Number(minMargin) / 100, max_discount: Number(maxDiscount) / 100,
      travel_per_onsite_day: Number(travel),
      roles: Object.fromEntries(rows.map((r) => [r.code.trim().toUpperCase(), { name: r.name, discipline: r.discipline, cost: Number(r.cost), rate: Number(r.rate) }])),
      profiles: { standard: { label: "Standard rates", multiplier: 1 }, framework: { label: "Framework agreement rates", multiplier: Number(framework) / 100 } },
    };
    setResult(null);
    start(async () => {
      const res = await saveRates(card);
      setResult(res.error !== undefined ? { error: res.error, problems: res.problems } : { ok: "Saved. Every statement of work now uses these rates." });
    });
  }

  return (
    <div className="flex flex-col gap-6">
      <p className={`rounded-lg px-4 py-3 text-sm ${settings.source === "pqp" ? "bg-ok-bg text-ok-text" : "bg-wait-bg text-wait-text"}`}>
        {settings.source === "pqp"
          ? `In force: saved by ${settings.saved_by_name ?? settings.saved_by} on ${new Date(settings.saved_at!).toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" })}.`
          : "These are illustrative demo rates, not PQP's. Enter PQP's own and save: from then on every statement of work uses them."}
      </p>

      <section className={`${panel} overflow-x-auto`} aria-labelledby="roles-heading">
        <h2 id="roles-heading" className="px-5 pt-5">Roles</h2>
        <table className="mt-3 w-full min-w-[44rem] text-sm">
          <thead>
            <tr className="border-b border-line bg-page text-left text-xs font-semibold text-ink-2">
              <th scope="col" className="w-24 px-3 py-2">Code</th><th scope="col" className="px-3 py-2">Role</th>
              <th scope="col" className="w-40 px-3 py-2">Discipline</th>
              <th scope="col" className="w-32 px-3 py-2 text-right">Cost per hour</th>
              <th scope="col" className="w-36 px-3 py-2 text-right">Client rate per hour</th>
              <th scope="col" className="w-28 px-3 py-2 text-right">Day rate</th>
              <th scope="col" className="w-24 px-3 py-2 text-right">Margin</th><th className="w-12"><span className="sr-only">Remove</span></th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line-soft">
            {rows.map((r, i) => {
              const cost = Number(r.cost), rate = Number(r.rate);
              return (
                <tr key={i}>
                  <td className="px-2 py-1.5"><input aria-label="Code" className={cell} value={r.code} disabled={!edit} maxLength={6} onChange={(e) => update(i, { code: e.target.value.toUpperCase() })} /></td>
                  <td className="px-2 py-1.5"><input aria-label={`${r.code} role`} className={cell} value={r.name} disabled={!edit} onChange={(e) => update(i, { name: e.target.value })} /></td>
                  <td className="px-2 py-1.5"><input aria-label={`${r.code} discipline`} className={cell} value={r.discipline} disabled={!edit} onChange={(e) => update(i, { discipline: e.target.value })} /></td>
                  <td className="px-2 py-1.5"><input aria-label={`${r.code} cost per hour`} type="number" min={0} className={num} value={r.cost} disabled={!edit} onChange={(e) => update(i, { cost: e.target.value })} /></td>
                  <td className="px-2 py-1.5"><input aria-label={`${r.code} client rate per hour`} type="number" min={0} className={num} value={r.rate} disabled={!edit} onChange={(e) => update(i, { rate: e.target.value })} /></td>
                  <td className="px-3 py-1.5 text-right tabular-nums text-muted">{(rate * Number(hours || 8)).toLocaleString("en-US")}</td>
                  <td className={`px-3 py-1.5 text-right tabular-nums ${rate && (rate - cost) / rate < Number(minMargin) / 100 ? "text-fail-text" : "text-muted"}`}>
                    {rate ? `${Math.round(((rate - cost) / rate) * 100)}%` : "—"}
                  </td>
                  <td className="px-2 py-1.5">
                    {edit && <button type="button" aria-label={`Remove ${r.code}`} onClick={() => setRows(rows.filter((_, j) => j !== i))}
                      className="inline-flex size-8 items-center justify-center rounded-md text-muted hover:bg-fail-bg hover:text-fail-text"><Trash2 className="size-4" /></button>}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
        {edit && (
          <div className="p-4">
            <button type="button" className={btn.small} onClick={() => setRows([...rows, { code: "", name: "", discipline: "", cost: "", rate: "" }])}>
              <Plus aria-hidden="true" className="size-4" /> Add a role
            </button>
          </div>
        )}
      </section>

      <section className={`${panel} grid gap-4 p-5 sm:grid-cols-2 lg:grid-cols-4`} aria-labelledby="rules-heading">
        <h2 id="rules-heading" className="sm:col-span-2 lg:col-span-4">Pricing rules</h2>
        {([
          ["Currency", <select key="c" className={cell} value={currency} disabled={!edit} onChange={(e) => setCurrency(e.target.value)}>{["USD", "EUR", "GBP", "CHF"].map((x) => <option key={x}>{x}</option>)}</select>],
          ["Name of this rate card", <input key="l" className={cell} value={label} disabled={!edit} onChange={(e) => setLabel(e.target.value)} />],
          ["Hours in a day", <input key="h" type="number" step="0.5" className={num} value={hours} disabled={!edit} onChange={(e) => setHours(e.target.value)} />],
          ["Minimum margin (%)", <input key="m" type="number" className={num} value={minMargin} disabled={!edit} onChange={(e) => setMinMargin(e.target.value)} />],
          ["Largest discount (%)", <input key="d" type="number" className={num} value={maxDiscount} disabled={!edit} onChange={(e) => setMaxDiscount(e.target.value)} />],
          ["Travel per day on site", <input key="t" type="number" className={num} value={travel} disabled={!edit} onChange={(e) => setTravel(e.target.value)} />],
          ["Framework agreement rates (% of list)", <input key="f" type="number" className={num} value={framework} disabled={!edit} onChange={(e) => setFramework(e.target.value)} />],
        ] as const).map(([text, control]) => (
          <label key={text} className="flex flex-col gap-1 text-sm"><span className="text-xs font-medium text-muted">{text}</span>{control}</label>
        ))}
      </section>

      {result?.ok && <p role="status" className="rounded-lg bg-ok-bg px-4 py-3 text-sm text-ok-text">{result.ok}</p>}
      {result?.error && (
        <div role="alert" className="rounded-lg bg-fail-bg px-4 py-3 text-sm text-fail-text">
          <p className="font-semibold">{result.error}</p>
          {result.problems && result.problems.length > 0 && <ul className="mt-1 list-disc pl-5">{result.problems.map((p) => <li key={p}>{p}</li>)}</ul>}
        </div>
      )}
      {edit ? (
        <div className="flex justify-end">
          <button type="button" className={btn.primary} disabled={saving} onClick={save}>{saving ? "Saving…" : "Save rates"}</button>
        </div>
      ) : <p className="text-sm text-muted">Only PQP people who draft documents can change the rates.</p>}
    </div>
  );
}
