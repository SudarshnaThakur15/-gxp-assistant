"use server";

// SOP drafting actions. The person is always the current persona; the API checks again that they
// may draft for the client. The flowchart layout is computed here, on the server, with ELK
// (lib/sop-layout.ts) between two evaluations: the first gives the procedure model with its box sizes,
// the second checks the layout and returns the preview with the flowchart drawn from it. The layout
// of a generated draft is always recomputed here, never taken from the browser.

import { refresh } from "next/cache";

import { postJson } from "@/lib/api";
import { getCurrentPersona } from "@/lib/persona";
import type { SopAnswers, SopClient, SopEvaluation, SopSessionView } from "@/lib/sop";
import { layoutProcedure, type Layout } from "@/lib/sop-layout";

export type SopOutcome = { evaluation: SopEvaluation; layout: Layout | null; error?: undefined } | { error: string };

function message(detail: unknown, fallback: string): string {
  if (typeof detail === "string") return detail;
  const d = detail as { message?: string; issues?: { label: string; issue: string }[] } | null;
  const first = d?.issues?.[0];
  return d?.message ? (first ? `${d.message} ${first.label}: ${first.issue}` : d.message) : fallback;
}

// The procedure's branches must be complete before it can be laid out.
function layable(evaluation: SopEvaluation): boolean {
  return !evaluation.issues.some((i) => i.code.startsWith("M-"));
}

export async function evaluateSop(type: string, client: string, answers: SopAnswers, revises?: number): Promise<SopOutcome> {
  const { current } = await getCurrentPersona();
  const body = { persona: current.id, type, client, answers, revises };
  const first = await postJson<SopEvaluation>("/sop/evaluate", body);
  if (!first.ok) return { error: message(first.detail, `The draft could not be checked (${first.status}).`) };
  if (!layable(first.data)) return { evaluation: first.data, layout: null };
  const layout = await layoutProcedure(first.data.procedure);
  const second = await postJson<SopEvaluation>("/sop/evaluate", { ...body, layout });
  if (!second.ok) return { error: message(second.detail, `The draft could not be checked (${second.status}).`) };
  return { evaluation: second.data, layout };
}

export type CreateSopOutcome = { seq: number; error?: undefined } | { error: string };

export async function createSopDraft(type: string, client: string, answers: SopAnswers, revises?: number): Promise<CreateSopOutcome> {
  const checked = await evaluateSop(type, client, answers, revises);
  if (checked.error !== undefined) return { error: checked.error };
  if (!checked.layout) return { error: "The procedure is incomplete, so the flowchart cannot be drawn yet." };
  const { current } = await getCurrentPersona();
  const res = await postJson<{ seq: number }>("/sop/drafts", {
    persona: current.id, type, client, answers, layout: checked.layout, revises,
  });
  if (!res.ok) return { error: message(res.detail, `The draft was not generated (${res.status}).`) };
  refresh();
  return { seq: res.data.seq };
}

// --- SOPs for any client: saved on the server, tied to one client ---------------------------------
// Every change carries the client on the person's screen; the API refuses it if the SOP is another
// client's, so an answer can never land in the wrong client's SOP.

export type SessionOutcome = { view: SopSessionView; layout: Layout | null; error?: undefined } | { error: string };

async function withLayout(id: string, persona: string, client: string, first: SopSessionView): Promise<SessionOutcome> {
  if (!layable(first)) return { view: first, layout: null };
  const layout = await layoutProcedure(first.procedure);
  const second = await postJson<SopSessionView>(`/sop/sessions/${encodeURIComponent(id)}/view`, { persona, client, layout });
  if (!second.ok) return { error: message(second.detail, `The SOP could not be checked (${second.status}).`) };
  return { view: second.data, layout };
}

export async function viewSopSession(id: string, client?: string): Promise<SessionOutcome> {
  const { current } = await getCurrentPersona();
  const first = await postJson<SopSessionView>(`/sop/sessions/${encodeURIComponent(id)}/view`, { persona: current.id, client: client ?? null });
  if (!first.ok) return { error: message(first.detail, `The SOP could not be opened (${first.status}).`) };
  return withLayout(id, current.id, first.data.session.client, first.data);
}

export async function saveSopAnswers(id: string, client: string, patch: SopAnswers | Record<string, null>): Promise<SessionOutcome> {
  const { current } = await getCurrentPersona();
  const saved = await postJson<SopSessionView>(`/sop/sessions/${encodeURIComponent(id)}/answers`, { persona: current.id, client, patch });
  if (!saved.ok) return { error: message(saved.detail, `The answer was not saved (${saved.status}).`) };
  return withLayout(id, current.id, client, saved.data);
}

export async function createSopClient(legalName: string, shortName: string): Promise<{ client: SopClient; error?: undefined } | { error: string }> {
  const { current } = await getCurrentPersona();
  const res = await postJson<{ id: string; legal_name: string; short_name: string; status: "confirmed" }>("/sop/clients", {
    persona: current.id, legal_name: legalName, short_name: shortName,
  });
  if (!res.ok) return { error: message(res.detail, `The client was not added (${res.status}).`) };
  return { client: { id: res.data.id, name: res.data.legal_name, short_name: res.data.short_name, status: "confirmed", created_by_name: current.name } };
}

export async function startSopSession(type: string, client: string): Promise<{ id: string; error?: undefined } | { error: string }> {
  const { current } = await getCurrentPersona();
  const res = await postJson<{ id: string }>("/sop/sessions", { persona: current.id, type, client });
  if (!res.ok) return { error: message(res.detail, `The SOP could not be started (${res.status}).`) };
  refresh();
  return { id: res.data.id };
}

export async function inviteSopClient(id: string, client: string, questions: string[]): Promise<{ token: string; expires_at: string; error?: undefined } | { error: string }> {
  const { current } = await getCurrentPersona();
  const res = await postJson<{ token: string; expires_at: string }>(`/sop/sessions/${encodeURIComponent(id)}/invitations`, { persona: current.id, client, questions });
  if (!res.ok) return { error: message(res.detail, `The link was not created (${res.status}).`) };
  return res.data;
}


export async function generateSopSession(id: string, client: string): Promise<CreateSopOutcome> {
  const opened = await viewSopSession(id, client);
  if (opened.error !== undefined) return { error: opened.error };
  if (!opened.layout) return { error: "The procedure is incomplete, so the flowchart cannot be drawn yet." };
  const { current } = await getCurrentPersona();
  const res = await postJson<{ seq: number }>(`/sop/sessions/${encodeURIComponent(id)}/drafts`, { persona: current.id, client, layout: opened.layout });
  if (!res.ok) return { error: message(res.detail, `The draft was not generated (${res.status}).`) };
  refresh();
  return { seq: res.data.seq };
}
