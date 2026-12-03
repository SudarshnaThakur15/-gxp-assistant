"use server";

import { refresh } from "next/cache";
import { cookies } from "next/headers";
import { redirect } from "next/navigation";

import {
  getChat, getDraft, getPersonas, getQueue, getRun, postJson, settle, type AskResult, type BriefReading, type AssistantDoc, type AssistantTurn, type DraftEvaluation, type DraftInputs, type EstimateInput, type RateCard, type SignResult,
} from "@/lib/api";
import { ACCESS_COOKIE, accessToken } from "@/lib/access";
import { getCurrentPersona, PERSONA_COOKIE } from "@/lib/persona";

// Where each role starts: the QP reviewer's work is the review inbox.
const HOME = { qa_analyst: "/", qa_manager: "/reviews", auditor: "/", team_member: "/team-input" } as const;

export async function switchPersona(id: string, location?: string) {
  const persona = (await getPersonas()).find((p) => p.id === id);
  if (!persona) throw new Error("Unknown persona");

  let target: string = HOME[persona.role];
  const draft = location?.match(/^\/drafts\/(\d+)$/);
  const chat = location?.match(/^\/c\/([a-f0-9]+)(?:#run-(\d+))?$/);
  const answer = location?.match(/^(?:\/runs\/|\/reviews\/|\/reviews\?item=)(\d+)$/);
  if (draft) {
    const visible = await settle(getDraft(id, Number(draft[1])));
    if (visible.data) target = `/drafts/${visible.data.seq}`;
  } else if (chat || answer) {
    const sequence = chat?.[2] ?? answer?.[1];
    const visible = sequence
      ? (await settle(getRun(id, Number(sequence)))).data
      : chat ? (await settle(getChat(id, chat[1]))).data?.turns.at(-1) : undefined;
    if (visible && (!chat || visible.chat.id === chat[1])) {
      target = `/c/${visible.chat.id}#run-${visible.seq}`;
      if (persona.can_sign && visible.outcome === "held") {
        const queue = await settle(getQueue(id));
        if (queue.data?.some((item) => item.ask_seq === visible.seq)) target = `/reviews/${visible.seq}`;
      }
    }
  }

  (await cookies()).set(PERSONA_COOKIE, id, { httpOnly: true, sameSite: "lax", path: "/" });
  redirect(target);
}

// Pages that verify the chain or run the lab do so on every render: refreshing re-runs them.
export async function refreshPage() {
  refresh();
}

export type AskOutcome = { chatId: string; seq: number; error?: undefined } | { error: string };

// A new question, or a follow-up in a chat (the API checks the chat is this person's own).
export async function askQuestion(question: string, chatId: string | null): Promise<AskOutcome> {
  const text = question.trim();
  if (text.length < 3) {
    return { error: "Type a question first." };
  }
  const { current } = await getCurrentPersona();
  const res = await postJson<AskResult>("/ask", { persona: current.id, question: text, chat_id: chatId });
  if (!res.ok) {
    // 404: not a chat this person can continue. 503: the audit entry could not be written, so nothing was released.
    return {
      error: res.status === 404
        ? "This chat can't be continued. Start a new chat."
        : res.status === 429
        ? "The demo's question limit for this hour has been reached. Please try again later."
        : `Something went wrong, so nothing was shown (${res.status}). Please try again in a minute.`,
    };
  }
  refresh();
  return { chatId: res.data.chat.id, seq: res.data.receipt.audit_seq };
}

export type SignState = { result: SignResult | null; error: string | null };

export async function signAnswer(askSeq: number, _prev: SignState, formData: FormData): Promise<SignState> {
  const decision = formData.get("decision");
  const password = String(formData.get("password") ?? "");
  const reason = String(formData.get("reason") ?? "").trim();
  if (decision !== "approve" && decision !== "reject") {
    return { result: null, error: "Choose approve or reject." };
  }
  if (decision === "reject" && !reason) {
    return { result: null, error: "A rejection needs a reason." };
  }
  // The signer is the current persona; the API checks role, own question and access again.
  const { current } = await getCurrentPersona();
  const res = await postJson<SignResult>(`/reviews/${askSeq}`, {
    persona: current.id,
    decision,
    password,
    reason: reason || null,
  });
  if (!res.ok) {
    const detail = res.detail as { message?: string } | string | null;
    const message = typeof detail === "string" ? detail : detail?.message;
    return { result: null, error: message ?? `Signature refused (${res.status}).` };
  }
  redirect(`/runs/${askSeq}`);
}

export type TeamState = { error: string | null; done: boolean };

// Send a question the documents could not answer to a team. Recorded in the audit trail.
export async function askTeam(askSeq: number, _prev: TeamState, formData: FormData): Promise<TeamState> {
  const team = String(formData.get("team") ?? "");
  const question = String(formData.get("question") ?? "").trim();
  if (question.length < 3) return { error: "Write the question for the team.", done: false };
  const { current } = await getCurrentPersona();
  const res = await postJson<{ seq: number }>("/team-requests", { persona: current.id, ask_seq: askSeq, team, question });
  if (!res.ok) return { error: typeof res.detail === "string" ? res.detail : `Not sent (${res.status}).`, done: false };
  refresh();
  return { error: null, done: true };
}

// A team member answers an open request. Recorded in the audit trail.
export async function answerTeam(requestSeq: number, _prev: TeamState, formData: FormData): Promise<TeamState> {
  const answer = String(formData.get("answer") ?? "").trim();
  if (answer.length < 3) return { error: "Write an answer first.", done: false };
  const { current } = await getCurrentPersona();
  const res = await postJson<{ seq: number }>(`/team-requests/${requestSeq}/answer`, { persona: current.id, answer });
  if (!res.ok) return { error: typeof res.detail === "string" ? res.detail : `Not sent (${res.status}).`, done: false };
  refresh();
  return { error: null, done: true };
}

export type AccessState = { error: string | null };

// Hosted demo: the shared access code unlocks the site for 30 days on this browser.
export async function enterAccessCode(_prev: AccessState, formData: FormData): Promise<AccessState> {
  const code = process.env.DEMO_ACCESS_CODE;
  const next = String(formData.get("next") ?? "/");
  const target = next.startsWith("/") && !next.startsWith("//") ? next : "/";
  if (!code) redirect(target);
  if (String(formData.get("code") ?? "").trim() !== code) {
    await new Promise((r) => setTimeout(r, 800)); // slows down guessing
    return { error: "That code isn't right. Ask the person who shared the link." };
  }
  (await cookies()).set(ACCESS_COOKIE, await accessToken(code), {
    httpOnly: true, sameSite: "lax", secure: process.env.NODE_ENV === "production", path: "/", maxAge: 60 * 60 * 24 * 30,
  });
  redirect(target);
}

// --- document drafting -------------------------------------------------------------------
// The person is always the current persona; the API checks again that they may draft for the client.

function apiMessage(detail: unknown, fallback: string): string {
  if (typeof detail === "string") return detail;
  const d = detail as { message?: string } | null;
  return d?.message ?? fallback;
}

export type EvaluateOutcome = { evaluation: DraftEvaluation; error?: undefined } | { error: string };

// Resolve, check and preview the draft as it is filled in. Records nothing.
export async function evaluateDraft(template: string, client: string, inputs: DraftInputs, revises?: number,
  estimate?: EstimateInput | null): Promise<EvaluateOutcome> {
  const { current } = await getCurrentPersona();
  const res = await postJson<DraftEvaluation>("/drafting/evaluate", { persona: current.id, template, client, inputs, revises, estimate: estimate ?? null });
  return res.ok ? { evaluation: res.data } : { error: apiMessage(res.detail, `The draft could not be checked (${res.status}).`) };
}

export type BriefOutcome = { reading: BriefReading; error?: undefined } | { error: string };

// Quick mode: the AI reads the brief into editable fields.
export async function readBrief(template: string, client: string, brief: string): Promise<BriefOutcome> {
  const text = brief.trim();
  if (text.length < 10) return { error: "Write a sentence or two about the audit first." };
  const { current } = await getCurrentPersona();
  const res = await postJson<BriefReading>("/drafting/brief", { persona: current.id, template, client, brief: text });
  if (res.ok) return { reading: res.data };
  return {
    error: res.status === 429
      ? "The demo's hourly limit has been reached. Fill in the fields instead."
      : apiMessage(res.detail, `The brief could not be read (${res.status}). Fill in the fields instead.`),
  };
}

export type CreateOutcome = { seq: number; error?: undefined } | { error: string };

export async function createDraft(template: string, client: string, inputs: DraftInputs, revises?: number,
  estimate?: EstimateInput | null): Promise<CreateOutcome> {
  const { current } = await getCurrentPersona();
  const res = await postJson<{ seq: number }>("/drafts", { persona: current.id, template, client, inputs, revises, estimate: estimate ?? null });
  if (!res.ok) {
    const message = apiMessage(res.detail, `The draft was not generated (${res.status}).`);
    const details = res.detail as { issues?: { label: string; issue: string }[] } | null;
    const firstIssue = details?.issues?.[0];
    return { error: firstIssue ? `${message} ${firstIssue.label} — ${firstIssue.issue}` : message };
  }
  refresh();
  return { seq: res.data.seq };
}

export async function signDraft(seq: number, _prev: SignState, formData: FormData): Promise<SignState> {
  const decision = formData.get("decision");
  const password = String(formData.get("password") ?? "");
  const reason = String(formData.get("reason") ?? "").trim();
  if (decision !== "approve" && decision !== "reject") return { result: null, error: "Choose approve or reject." };
  if (decision === "reject" && !reason) return { result: null, error: "A rejection needs a reason." };
  const { current } = await getCurrentPersona();
  const res = await postJson<SignResult>(`/drafts/${seq}/review`, {
    persona: current.id, decision, password, reason: reason || null,
  });
  if (!res.ok) return { result: null, error: apiMessage(res.detail, `Signature refused (${res.status}).`) };
  refresh();
  return { result: res.data, error: null };
}

// --- the statement of work assistant ---

export type TurnOutcome = { turn: AssistantTurn; error?: undefined } | { error: string };

// One turn of the conversation: with no breakdown yet, the assistant proposes the whole statement of work.
export async function assistantTurn(args: {
  template: string; client: string; message: string; documents: AssistantDoc[];
  history: { role: "consultant" | "assistant"; text: string }[]; inputs: DraftInputs; estimate: EstimateInput | null;
}): Promise<TurnOutcome> {
  const { current } = await getCurrentPersona();
  const res = await postJson<AssistantTurn>("/drafting/assistant", { persona: current.id, ...args });
  if (res.ok) return { turn: res.data };
  if (res.status === 429) return { error: "The demo's hourly limit has been reached. Edit the breakdown yourself, or try again later." };
  return { error: apiMessage(res.detail, `The assistant could not answer (${res.status}).`) };
}

export type RatesOutcome = { ok: true; error?: undefined } | { error: string; problems: string[] };

// Save PQP's rates for every statement of work from now on (recorded in the audit log).
export async function saveRates(card: RateCard): Promise<RatesOutcome> {
  const { current } = await getCurrentPersona();
  const res = await fetch(`${process.env.API_URL ?? "http://localhost:8000"}/settings/rates`, {
    method: "PUT",
    headers: { "content-type": "application/json", ...(process.env.API_SHARED_KEY ? { "x-demo-key": process.env.API_SHARED_KEY } : {}) },
    body: JSON.stringify({ persona: current.id, card }),
  });
  if (res.ok) { refresh(); return { ok: true }; }
  const detail = (await res.json().catch(() => null))?.detail;
  if (detail && typeof detail === "object" && "problems" in detail) return { error: String(detail.message), problems: detail.problems as string[] };
  return { error: typeof detail === "string" ? detail : `The rates were not saved (${res.status}).`, problems: [] };
}
