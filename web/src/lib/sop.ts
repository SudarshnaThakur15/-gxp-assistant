// Types for SOP drafting (the API's app/sop engine), shared by server and client components.

import type { Layout, ProcEdge, ProcNode } from "@/lib/sop-layout";

export type SopSegment = { text: string; field?: string; filled?: boolean; strong?: boolean; kind?: string };
export type SopStep = { node: string; step: string; kind: string; role: string; segments: SopSegment[]; then: string[] };

export type SopBlock =
  | { kind: "notice"; text: string }
  | { kind: "title"; text: string; sub: string; label?: string }
  | { kind: "control"; rows: { label: string; text: string; wide?: boolean }[] }
  | { kind: "toc"; items: { level: 1 | 2; text: string; section: string | null }[] }
  | { kind: "h2"; text: string; section?: string }
  | { kind: "h3"; text: string; section?: string }
  | { kind: "p"; segments: SopSegment[] }
  | { kind: "bullets"; items: SopSegment[][]; field?: string }
  | { kind: "roles"; items: { title: string; role: string; duties: SopSegment[]; steps: string[] }[] }
  | { kind: "terms"; items: { term: string; definition: string; source: string }[] }
  | { kind: "records"; items: { record: string; steps: string[] }[] }
  | { kind: "refs"; items: { title: string; version: string; where: string; note: string | null }[] }
  | { kind: "related"; items: { title: string; doc: SopSegment }[] }
  | { kind: "table"; caption: string | null; header: string[]; rows: string[][]; field?: string; id?: string }
  | { kind: "steps"; items: SopStep[] }
  | {
      kind: "diagram";
      status: "ready" | "pending" | "invalid";
      caption: string;
      key?: string;
      svg?: string;
      width?: number;
      height?: number;
      print_pt?: number;
      print_pages?: number;
      issues?: string[];
    };

export type SopColumn = { key: string; label: string; type: "text" | "number" | "choice"; options?: Record<string, string> };
export type SopRow = Record<string, string | number | null>;
export type SopValue = string | number | boolean | string[] | SopRow[] | Record<string, string> | null;

export type SopQuestion = {
  id: string;
  layer: string;
  group: string;
  text: string;
  help: string | null;
  type: "choice" | "multi" | "bool" | "text" | "number" | "table" | "roles" | "sop_refs";
  options: Record<string, string> | null;
  columns: SopColumn[] | null;
  policy: boolean;
  required: boolean;
  visible: boolean;
  value: SopValue;
  source: "answer" | "register" | "rule" | "default" | null;
  by: "client" | "consultant" | null;
  note?: string | null;
  default?: { value: SopValue; class: string; note?: string; mode: "offer" | "apply" };
  issue?: string;
  warning?: string;
  roles?: { role: string; name: string; title: string | null }[];
  sop_types?: Record<string, string>;
};

export type SopIssue = { code: string; where: string | null; label: string; message: string };
export type SopCoverage = {
  id: string; source: string; source_title: string; locator: string; quote: string; class: string;
  applies: boolean; met_by: string[]; checked_in_corpus: boolean;
};

export type SopNode = ProcNode & { text: string; label: string; lines: string[]; client?: boolean; pack_lane?: string | null };
// changes to roles and steps made on the flowchart (api/app/sop/edits.py)
export type SopEdits = {
  roles: { id: string; title: string; duties?: string }[];
  assign: Record<string, string>;
  steps: { id: string; after: string; role: string; label: string; text: string }[];
};
export type SopProcedure = {
  model_sha: string;
  title: string;
  title_w: number;
  page: { w: number; h: number };
  lanes: { id: string; role: string; label: string; lines: string[]; min_h: number; client?: boolean; locked?: boolean }[];
  edits?: SopEdits | null;
  client_roles?: { id: string; title: string }[];
  phases: { id: string; title: string; number: string; label_w: number }[];
  nodes: SopNode[];
  edges: ProcEdge[];
};

export type SopPack = {
  id: string; title: string; version: string; status: string; archetype: string; summary: string; notice: string; sha256: string;
};

export type SopEvaluation = {
  pack: SopPack & { files: Record<string, string>; engine: string };
  client: string;
  client_name: string;
  questions: SopQuestion[];
  rules: { flags: Record<string, unknown>; cite: string[]; fired: { table: string; row: number; basis: string | null }[] };
  procedure: SopProcedure;
  preview: SopBlock[];
  coverage: SopCoverage[];
  issues: SopIssue[];
  warnings: SopIssue[];
  layout_ok: boolean;
  ready: boolean;
};

// `checked`: a consultant has checked an answer the client gave through its link (the client's answer, unchanged)
export type SopAnswer = { value: SopValue; by: "client" | "consultant"; note?: string | null; checked?: boolean };
export type SopAnswers = Record<string, SopAnswer>;

export type SopClient = {
  id: string; name: string; short_name: string; status: "confirmed" | "pending"; created_by_name: string | null;
};
export type SopTypes = { types: SopPack[]; clients: SopClient[] };

// An SOP in progress (saved on the server, tied to one client) and what the consultant sees of it.
export type SopInvitationState = {
  questions: string[]; created_at: string; expires_at: string; submitted_at: string | null; created_by_name: string;
  status: "open" | "answered" | "expired";
};
export type SopSessionView = SopEvaluation & {
  session: {
    id: string; client: string; type: string; created_by: string; created_by_name: string; updated_at: string;
    draft_seq: number | null; can_edit: boolean; answers: SopAnswers;
  };
  client_record: {
    id: string; legal_name: string; short_name: string; status: "confirmed" | "pending"; source: "register" | "library";
    created_by: string | null; created_by_name: string | null;
  };
  invitation: SopInvitationState | null;
};
export type SopSessionSummary = {
  id: string; client: string; client_name: string; client_status: string; type: string; title: string;
  created_by_name: string; updated_at: string; answered: number; invitation: "open" | "answered" | "expired" | null;
};

// What an invited client sees: only the questions sent to it.
export type SopInvitationView = {
  client: string; legal_name: string; sop: string; expires_at: string;
  status: "open" | "submitted" | "expired" | "closed";   // closed: PQP has generated the SOP
  questions: SopQuestion[];
};

export type { Layout };

export const SOURCE_TEXT: Record<NonNullable<SopQuestion["source"]>, string> = {
  answer: "Answered",
  register: "Client profile",
  rule: "Derived by a rule",
  default: "Pack default",
};

export const CLASS_TEXT: Record<string, string> = {
  U: "required in every regime covered",
  R: "regulatory, regime-specific",
  P: "industry practice, not SME-validated",
  C: "the client's decision",
  A: "an assumption",
};
