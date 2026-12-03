"use server";

// Knowledge pack library actions. The person is always the current persona; the API checks that they
// are PQP staff, and records every action in the audit log.

import { refresh } from "next/cache";

import { postJson } from "@/lib/api";
import { getCurrentPersona } from "@/lib/persona";
import type { SopBlock, SopProcedure } from "@/lib/sop";
import { layoutProcedure, type Layout } from "@/lib/sop-layout";
import type { PreviewBlock } from "@/lib/api";

type Done = { ok: true; error?: undefined } | { error: string };

function message(detail: unknown, fallback: string): string {
  const d = detail as { message?: string } | string | null;
  return typeof d === "string" ? d : d?.message ?? fallback;
}

export type Example =
  | { kind: "sop"; region: string; note: string; preview: SopBlock[]; procedure: SopProcedure; ready: boolean; layout: Layout | null }
  | { kind: "tpl" | "aud" | "trn"; region: string; note: string; preview: PreviewBlock[]; ready: boolean };

// The worked example for a fictional client in one region, with its flowchart laid out.
export async function workedExample(id: string, region: string): Promise<{ example: Example; error?: undefined } | { error: string }> {
  const { current } = await getCurrentPersona();
  const path = `/library/packs/${encodeURIComponent(id)}/example`;
  const first = await postJson<Example & { layout_ok?: boolean }>(path, { persona: current.id, region });
  if (!first.ok) return { error: message(first.detail, `The worked example could not be built (${first.status}).`) };
  if (first.data.kind !== "sop") return { example: first.data };
  const layout = first.data.ready || first.data.procedure ? await layoutProcedure(first.data.procedure) : null;
  const second = await postJson<Example>(path, { persona: current.id, region, layout });
  if (!second.ok) return { error: message(second.detail, `The worked example could not be built (${second.status}).`) };
  return { example: { ...(second.data as Extract<Example, { kind: "sop" }>), layout } };
}

export async function addFeedback(id: string, itemKind: string, itemId: string, body: string, proposed: string): Promise<Done> {
  const { current } = await getCurrentPersona();
  const res = await postJson(`/library/packs/${encodeURIComponent(id)}/feedback`, {
    persona: current.id, item_kind: itemKind, item_id: itemId, body, proposed_text: proposed || null,
  });
  if (!res.ok) return { error: message(res.detail, `The feedback was not saved (${res.status}).`) };
  refresh();
  return { ok: true };
}

export async function setFeedbackStatus(feedbackId: number, status: string, reason: string, resolvedIn: number | null): Promise<Done> {
  const { current } = await getCurrentPersona();
  const res = await postJson(`/library/feedback/${feedbackId}/status`, { persona: current.id, status, reason: reason || null, resolved_in: resolvedIn });
  if (!res.ok) return { error: message(res.detail, `The status was not changed (${res.status}).`) };
  refresh();
  return { ok: true };
}

export async function deleteReference(referenceId: number, reason: string): Promise<Done> {
  const { current } = await getCurrentPersona();
  const res = await postJson(`/library/references/${referenceId}/delete`, { persona: current.id, reason });
  if (!res.ok) return { error: message(res.detail, `The file was not deleted (${res.status}).`) };
  refresh();
  return { ok: true };
}

export type DecisionState = { error: string | null; signature: string | null };

// An SME decision is an electronic signature: password re-entered, meaning shown and recorded.
export async function decidePack(id: string, version: number, _prev: DecisionState, form: FormData): Promise<DecisionState> {
  const { current } = await getCurrentPersona();
  const decision = String(form.get("decision") ?? "");
  const regions = form.getAll("region").map(String);
  const reason = String(form.get("reason") ?? "").trim();
  const password = String(form.get("password") ?? "");
  if (!regions.length) return { error: "Choose the regions you decide for.", signature: null };
  if (decision === "changes_requested" && !reason) return { error: "Say which changes are needed.", signature: null };
  const res = await postJson<{ signature: string; receipt: { audit_seq: number } }>(`/library/packs/${encodeURIComponent(id)}/decisions`, {
    persona: current.id, version, regions, decision, password, reason: reason || null,
  });
  if (!res.ok) return { error: message(res.detail, `The decision was not recorded (${res.status}).`), signature: null };
  refresh();
  return { error: null, signature: `${res.data.signature}. Recorded as audit #${res.data.receipt.audit_seq}.` };
}
