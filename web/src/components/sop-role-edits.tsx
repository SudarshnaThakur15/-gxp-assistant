"use client";

import { Lock, Plus, Undo2 } from "lucide-react";
import { useState } from "react";

import type { SopEdits, SopNode, SopProcedure } from "@/lib/sop";

// Changes to an SOP's roles and steps, made by clicking on the flowchart (no AI; api/app/sop/edits.py).
// A step can be given to another role (its approved wording stays), a role can be renamed or added for the
// client, and a step can be added in the client's own words after a step. The API applies the changes to
// the procedure model, so the text, the responsibilities table and the flowchart change together.

const NONE: SopEdits = { roles: [], assign: {}, steps: [] };
const STEP_KINDS = ["task", "decision", "subprocess"];
const field = "min-h-10 w-full rounded-lg border border-line-strong bg-white px-3 text-sm text-strong";
const small = "inline-flex min-h-9 items-center gap-1.5 rounded-lg px-3 text-sm font-semibold";

function slug(text: string, prefix: string, taken: Set<string>): string {
  const base = `${prefix}${text.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "").slice(0, 32) || "item"}`;
  let id = base;
  for (let i = 2; taken.has(id); i++) id = `${base}-${i}`;
  return id;
}

export function RoleEdits({ procedure, selected, editable, busy, savesToProfile, onEdits, onRename }: {
  procedure: SopProcedure;
  selected: SopNode | undefined;
  editable: boolean;
  busy: boolean;
  savesToProfile: boolean;                           // a client added in the app; a demo client's profile is fixed data
  onEdits: (next: SopEdits) => void;
  onRename: (role: string, title: string) => void;   // a role of the pack: the roles answer
}) {
  const edits = procedure.edits ?? NONE;
  const lanes = procedure.lanes;
  const laneOf = new Map(lanes.map((l) => [l.id, l]));
  // every role a step can go to: this procedure's lanes, then roles added for this client (here or in its other SOPs)
  const targets = [
    ...lanes.map((l) => ({ id: l.id, title: l.label })),
    ...edits.roles.filter((r) => !laneOf.has(r.id)).map((r) => ({ id: r.id, title: r.title })),
    ...(procedure.client_roles ?? []).filter((r) => !laneOf.has(r.id) && !edits.roles.some((x) => x.id === r.id)),
  ];
  const titleOf = (id: string) => targets.find((t) => t.id === id)?.title ?? laneOf.get(id)?.label ?? "its original role";
  const nodeLabel = (id: string) => procedure.nodes.find((n) => n.id === id);

  const [mode, setMode] = useState<null | "newRole" | "rename" | "addStep">(null);
  const [title, setTitle] = useState("");
  const [stepLabel, setStepLabel] = useState("");
  const [stepText, setStepText] = useState("");
  const [stepRole, setStepRole] = useState("");

  const roleIds = () => new Set([...edits.roles.map((r) => r.id), ...(procedure.client_roles ?? []).map((r) => r.id)]);
  // a role offered from the client's profile joins this SOP's changes the first time a step goes to it
  const withRole = (base: SopEdits, id: string): SopEdits => {
    if (base.roles.some((r) => r.id === id)) return base;
    const lane = laneOf.get(id);
    if (lane && !lane.client) return base;   // a role of the pack
    const known = (procedure.client_roles ?? []).find((r) => r.id === id);
    return known ? { ...base, roles: [...base.roles, { id, title: known.title }] } : base;
  };
  function assign(node: SopNode, lane: string) {
    const assignMap = { ...edits.assign };
    if (lane === node.pack_lane) delete assignMap[node.id]; else assignMap[node.id] = lane;
    onEdits(prune(withRole({ ...edits, assign: assignMap }, lane)));
  }
  function addRole(node: SopNode) {
    const name = title.trim();
    if (!name) return;
    const id = slug(name, "c-", roleIds());
    onEdits({ ...edits, roles: [...edits.roles, { id, title: name }], assign: { ...edits.assign, [node.id]: id } });
    setMode(null); setTitle("");
  }
  function rename(lane: SopProcedure["lanes"][number]) {
    const name = title.trim();
    if (!name) return;
    if (lane.client) onEdits({ ...edits, roles: edits.roles.map((r) => (r.id === lane.id ? { ...r, title: name } : r)) });
    else onRename(lane.role, name);
    setMode(null); setTitle("");
  }
  function addStep(after: SopNode) {
    const label = stepLabel.trim(), text = stepText.trim();
    if (!label || !text) return;
    const id = slug(label, "x-", new Set(edits.steps.map((s) => s.id)));
    const role = stepRole || after.lane;
    onEdits(withRole({ ...edits, steps: [...edits.steps, { id, after: after.id, role, label, text }] }, role));
    setMode(null); setStepLabel(""); setStepText(""); setStepRole("");
  }
  // undo: a step added here also takes away the steps added after it
  function removeStep(id: string) {
    const gone = new Set([id]);
    for (const s of edits.steps) if (gone.has(s.after)) gone.add(s.id);
    const assignMap = Object.fromEntries(Object.entries(edits.assign).filter(([n]) => !gone.has(n)));
    onEdits(prune({ ...edits, steps: edits.steps.filter((s) => !gone.has(s.id)), assign: assignMap }));
  }
  function removeAssign(node: string) {
    const assignMap = { ...edits.assign };
    delete assignMap[node];
    onEdits(prune({ ...edits, assign: assignMap }));
  }
  function removeRole(id: string) {
    const assignMap = Object.fromEntries(Object.entries(edits.assign).filter(([, l]) => l !== id));
    const steps = edits.steps.filter((s) => s.role !== id);
    onEdits({ roles: edits.roles.filter((r) => r.id !== id), assign: assignMap, steps });
  }
  // a role added here with nothing left to do is dropped with its last step
  function prune(next: SopEdits): SopEdits {
    const used = new Set([...Object.values(next.assign), ...next.steps.map((s) => s.role)]);
    return { ...next, roles: next.roles.filter((r) => used.has(r.id)) };
  }

  const changes = [
    ...edits.roles.map((r) => ({ key: `r:${r.id}`, text: `Role added: ${r.title}`, undo: () => removeRole(r.id) })),
    ...Object.entries(edits.assign).map(([n, l]) => {
      const node = nodeLabel(n);
      return { key: `a:${n}`, text: `${node?.step ? `Step ${node.step}` : "A step"} (${node?.label ?? n}) given to ${titleOf(l)}`, undo: () => removeAssign(n) };
    }),
    ...edits.steps.map((s) => {
      const node = nodeLabel(s.id);
      return { key: `s:${s.id}`, text: `Step ${node?.step ?? ""} added: ${s.label} (${titleOf(s.role)})`, undo: () => removeStep(s.id) };
    }),
  ];

  const lane = selected ? laneOf.get(selected.lane) : undefined;
  const isStep = !!selected && STEP_KINDS.includes(selected.kind);
  const locked = !!lane?.locked;
  const canFollow = !!selected && selected.kind !== "decision" && selected.kind !== "end";

  return (
    <div className="flex flex-col gap-3">
      {editable && selected && lane && (
        <div className="flex flex-col gap-3 border-t border-line-soft pt-3">
          {isStep && (
            <label className="grid gap-1 text-sm">
              <span className="font-semibold text-strong">Responsible role</span>
              {locked ? (
                <span className="inline-flex items-center gap-1.5 text-muted"><Lock aria-hidden className="size-3.5" />
                  A Qualified Person&apos;s step stays with the Qualified Person (EU GMP Annex 16).</span>
              ) : (
                <select className={field} value={selected.lane} disabled={busy}
                  onChange={(e) => (e.target.value === "__new" ? (setMode("newRole"), setTitle("")) : assign(selected, e.target.value))}>
                  {targets.map((t) => <option key={t.id} value={t.id}>{t.title}{t.id === selected.pack_lane && selected.lane !== t.id ? " (original)" : ""}</option>)}
                  <option value="__new">New role…</option>
                </select>
              )}
            </label>
          )}
          {mode === "newRole" && isStep && (
            <form className="flex flex-wrap items-end gap-2" onSubmit={(e) => { e.preventDefault(); addRole(selected); }}>
              <label className="grid min-w-48 flex-1 gap-1 text-sm"><span className="text-muted">The client&apos;s title for the new role</span>
                <input id="role-new-title" className={field} value={title} maxLength={80} onChange={(e) => setTitle(e.target.value)} autoFocus placeholder="e.g. QA2 (verification)" /></label>
              <button type="submit" className={`${small} bg-brand text-white`} disabled={busy || !title.trim()}>Add and give this step</button>
              <button type="button" className={small} onClick={() => setMode(null)}>Cancel</button>
            </form>
          )}
          {mode === "rename" && (
            <form className="flex flex-wrap items-end gap-2" onSubmit={(e) => { e.preventDefault(); rename(lane); }}>
              <label className="grid min-w-48 flex-1 gap-1 text-sm"><span className="text-muted">The client&apos;s title for {lane.label}</span>
                <input id="role-rename" className={field} value={title} maxLength={80} onChange={(e) => setTitle(e.target.value)} autoFocus /></label>
              <button type="submit" className={`${small} bg-brand text-white`} disabled={busy || !title.trim()}>Rename</button>
              <button type="button" className={small} onClick={() => setMode(null)}>Cancel</button>
            </form>
          )}
          {mode === "addStep" && (
            <form className="grid gap-2" onSubmit={(e) => { e.preventDefault(); addStep(selected); }}>
              <label className="grid gap-1 text-sm"><span className="text-muted">Short title for the flowchart box</span>
                <input id="step-new-label" className={field} value={stepLabel} maxLength={60} onChange={(e) => setStepLabel(e.target.value)} autoFocus placeholder="e.g. Review the report" /></label>
              <label className="grid gap-1 text-sm"><span className="text-muted">The instruction, in the client&apos;s words</span>
                <textarea id="step-new-text" className={`${field} min-h-20 py-2`} value={stepText} maxLength={400} onChange={(e) => setStepText(e.target.value)} placeholder="Write it as an instruction: Review the report for completeness before it is issued." /></label>
              <label className="grid gap-1 text-sm"><span className="text-muted">Who does it</span>
                <select id="step-new-role" className={field} value={stepRole || selected.lane} onChange={(e) => setStepRole(e.target.value)}>
                  {targets.map((t) => <option key={t.id} value={t.id}>{t.title}</option>)}
                </select></label>
              <p className="text-xs text-muted">The step is marked as the client&apos;s own wording, not from the approved knowledge pack, and listed for the QP reviewer.</p>
              <div className="flex gap-2">
                <button type="submit" className={`${small} bg-brand text-white`} disabled={busy || !stepLabel.trim() || !stepText.trim()}>Add the step</button>
                <button type="button" className={small} onClick={() => setMode(null)}>Cancel</button>
              </div>
            </form>
          )}
          {mode === null && (
            <div className="flex flex-wrap gap-2">
              <button type="button" className={`${small} border border-line`} disabled={busy} onClick={() => { setMode("rename"); setTitle(lane.label); }}>Rename {lane.label}</button>
              {canFollow && (
                <button type="button" className={`${small} border border-line`} disabled={busy} onClick={() => setMode("addStep")}>
                  <Plus aria-hidden className="size-4" /> Add a step after this one</button>
              )}
              {selected.client && (
                <button type="button" className={`${small} border border-line`} disabled={busy} onClick={() => removeStep(selected.id)}>Remove this added step</button>
              )}
            </div>
          )}
          {!canFollow && mode === null && isStep && (
            <p className="text-xs text-muted">A step cannot be added straight after a decision: add it after the step that one of its outcomes leads to.</p>
          )}
        </div>
      )}
      {changes.length > 0 && (
        <div className="border-t border-line-soft pt-3">
          <p className="text-sm font-semibold text-strong">Changes to roles and steps</p>
          <ul className="mt-1 divide-y divide-line-soft text-sm">
            {changes.map((c) => (
              <li key={c.key} className="flex items-center justify-between gap-3 py-1.5">
                <span className="text-body">{c.text}</span>
                {editable && (
                  <button type="button" className={`${small} shrink-0 text-brand-text`} disabled={busy} onClick={c.undo}>
                    <Undo2 aria-hidden className="size-3.5" /> Undo</button>
                )}
              </li>
            ))}
          </ul>
          <p className="mt-1 text-xs text-muted">{savesToProfile
            ? "Saved to the client's profile when the draft is generated, for its next SOP of this type."
            : "This demo client's profile is fixed, so these changes stay with this draft."}</p>
        </div>
      )}
      {editable && !selected && (
        <p className="text-xs text-muted">To change who does a step, add a role or add a step, select the step.</p>
      )}
    </div>
  );
}
