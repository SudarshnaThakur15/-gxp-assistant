"use server";

// The invited client's answers. No PQP person is signed in here: the token in the link is the only
// key, and the API accepts answers only to the questions sent with it, only for 24 hours, and only
// until the client has sent them.

import { postJson } from "@/lib/api";
import type { SopInvitationView, SopValue } from "@/lib/sop";

export type InvitationOutcome = { view: SopInvitationView; error?: undefined } | { error: string; issues?: { label: string; issue: string }[] };

function failure(detail: unknown, fallback: string): { error: string; issues?: { label: string; issue: string }[] } {
  const d = detail as { message?: string; issues?: { label: string; issue: string }[] } | null;
  return { error: d?.message ?? fallback, issues: d?.issues };
}

const valid = (token: string) => /^[A-Za-z0-9_-]{20,100}$/.test(token);

export async function answerInvitation(token: string, question: string, value: SopValue): Promise<InvitationOutcome> {
  if (!valid(token)) return { error: "This link is not valid." };
  const res = await postJson<SopInvitationView>(`/sop/invitations/${token}/answers`, { patch: { [question]: { value } } });
  return res.ok ? { view: res.data } : failure(res.detail, "Your answer was not saved. Try again.");
}

export async function submitInvitation(token: string): Promise<{ ok: true; error?: undefined } | { error: string; issues?: { label: string; issue: string }[] }> {
  if (!valid(token)) return { error: "This link is not valid." };
  const res = await postJson<{ status: string }>(`/sop/invitations/${token}/submit`, {});
  return res.ok ? { ok: true } : failure(res.detail, "Your answers were not sent. Try again.");
}
