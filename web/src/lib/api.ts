import "server-only";

import type { DocumentUpdate, LibraryEntry, LibraryPack, PackComparison } from "@/lib/library";
import type { SopCoverage, SopInvitationView, SopIssue, SopSessionSummary, SopTypes } from "@/lib/sop";

// The Python API owns all data access; the web app only calls it server-side.
const API_URL = process.env.API_URL ?? "http://localhost:8000";
// Hosted demo: the API answers only callers holding this key.
const KEY: Record<string, string> = process.env.API_SHARED_KEY ? { "x-demo-key": process.env.API_SHARED_KEY } : {};

export async function getJson<T>(path: string): Promise<T> {
  const res = await fetch(`${API_URL}${path}`, { headers: KEY });
  if (!res.ok) {
    throw new Error(`API ${path} returned ${res.status}`);
  }
  return res.json();
}

// For actions: the caller decides what an error status means.
export async function postJson<T>(
  path: string,
  body: unknown,
): Promise<{ ok: true; data: T } | { ok: false; status: number; detail: unknown }> {
  const res = await fetch(`${API_URL}${path}`, {
    method: "POST",
    headers: { "content-type": "application/json", ...KEY },
    body: JSON.stringify(body),
  });
  const json = await res.json().catch(() => null);
  return res.ok ? { ok: true, data: json as T } : { ok: false, status: res.status, detail: json?.detail ?? null };
}

export function getRaw(path: string): Promise<Response> {
  return fetch(`${API_URL}${path}`, { headers: KEY });
}

export function postRaw(path: string, body: unknown): Promise<Response> {
  return fetch(`${API_URL}${path}`, { method: "POST", headers: { "content-type": "application/json", ...KEY }, body: JSON.stringify(body) });
}

const q = encodeURIComponent;

export type DbHealth = {
  status: string;
  database: string;
  server_version: string;
  pooled: boolean;
  pgvector: string | null;
  vector_distance_check: number | null;
  write_read_roundtrip: boolean;
  latency_ms: number;
};

export type Persona = {
  id: string;
  name: string;
  title: string;
  role: "qa_analyst" | "qa_manager" | "auditor" | "team_member";
  can_sign: boolean;
  teams: { id: string; name: string }[]; // the teams they answer questions for
  organisation: string;
  clients: string[];
};

export type AuditVerification = {
  ok: boolean;
  entries: number;
  broken_at: number | null;
  reason: string | null;
  head_hash: string | null;
};

export type Outcome = "released" | "not_found" | "held" | "approved" | "rejected" | "refused";
export type Filter = "released" | "held" | "decided" | "refused";

export type Citation = {
  n: number;
  doc: string;
  version: string;
  section: string;
  page: number | null;
  quotes: string[];
  title?: string | null;
};

export type Check = {
  id: string;
  title: string;
  severity: "hard" | "review";
  status: "pass" | "fail" | "fixed" | "skip";
  detail: string | null;
};

export type RunSummary = {
  seq: number;
  recorded_at: string;
  question: string;
  test: boolean;
  chat_id: string;
  turn: number;
  requested_by: { id: string; name: string };
  outcome: Outcome;
  label: string;
  tier: string;
  reason: string | null;
  model: string | null;
  ruleset_version: string;
};

export type RunList = { counts: Record<"all" | Filter, number>; runs: RunSummary[] };

export type Llm = {
  model: string;
  provider: string;
  input_tokens?: number;
  output_tokens?: number;
  rate_limit_wait_s?: number;
};

export type Gate = {
  n: number;
  gate: string;
  by: string;
  result: string;
  rules?: { rule: string; title: string }[];
  ai_intent?: string | null;
  ai_reason?: string | null;
  followup?: string | null; // a follow-up, as the AI rewrote it into one self-contained question
  read_as?: string | null; // the question with its document references resolved to exact codes
  llm?: Llm | null;
  prompt?: { version: string; fingerprint: string } | null;
  passages?: { doc: string; version: string; section: string; score: number; injection_flagged: boolean }[];
  excluded?: { reason: string; document: string | null }[];
  best_similarity?: number | null;
  claims?: number;
  summary?: { checks: number; failed: string[] };
  reasons?: string[];
  audit_seq?: number;
  audit_hash?: string;
};

export type HistoryEvent = {
  seq: number;
  recorded_at: string;
  actor: string;
  event_type: string;
  hash: string;
  text: string;
};

export type Review = {
  audit_seq: number;
  audit_hash: string;
  outcome: string;
  signature: string;
  reason: string | null;
  content_hash: string;
};

export type RunDetail = {
  seq: number;
  recorded_at: string;
  hash: string;
  prev_hash: string;
  question: string;
  test: boolean;
  chat: { id: string; turn: number };
  standalone_question: string | null; // a follow-up, as it was actually searched and answered
  pack: { subject: string } | null; // an investigation pack for this open deviation
  pack_offer: string | null; // a refused root-cause or CAPA question: the deviation a pack could cover
  requested_by: { id: string; name: string };
  outcome: Outcome;
  label: string;
  decision: string;
  answer_type: string;
  tier: string;
  reasons: string[];
  error: string | null;
  answer: { text: string; withheld: boolean; citations?: Citation[]; notices?: string[]; sections?: PackSection[] } | null;
  rule_sources: Citation[]; // a refusal: the approved documents its rule rests on
  checks: Check[];
  trace: Gate[];
  model: string | null;
  ruleset: { version: string; fingerprint: string };
  ms: Record<string, number>;
  review: Review | null;
  can_review: boolean;
  history: HistoryEvent[];
  team_input: TeamInput | null; // a question the documents could not answer, sent to a team
};

export type PackSection = {
  section: "subject" | "similar_case" | "earlier_cause" | "earlier_capa" | "procedure";
  items: { text: string; n: number }[];
};

export type TeamInput = {
  request_seq: number;
  team: { id: string; name: string };
  question: string;
  asked_at: string;
  status: "waiting" | "answered";
  answer: { text: string; by: string; by_name?: string; recorded_at: string } | null;
};

export type TeamRequest = {
  seq: number;
  recorded_at: string;
  ask_seq: number;
  chat_id: string;
  team: { id: string; name: string };
  question: string;
  asked_by: { id: string; name: string };
  test: boolean;
  status: "waiting" | "answered";
  answer: { seq: number; recorded_at: string; text: string; by: { id: string; name: string } } | null;
  can_answer: boolean;
};

// A clause or section of a controlled document, resolved against the library when the page loaded.
export type DocRef = {
  doc: string;
  section: string;
  label: string;
  resolved: boolean;
  version?: string;
  title?: string;
  quote?: string | null;
  external?: string;
};

export type Q9Info = {
  principles: { ref: DocRef; how: string }[];
  tiers: { tier: string; risk: string; what: string; formality: string; who: string; route: string }[];
  tier_rules: { id: string; rule: string; outcome: string }[];
  grid: Record<string, Record<Outcome, number>>;
  outcomes: Outcome[];
  off_route: number;
};

export type ControlStatus = "covered" | "partial" | "gap" | "by_design";
export type ControlRow = {
  issuer: "EU" | "ICH" | "FDA";
  reg: DocRef;
  requirement: string;
  status: ControlStatus;
  company: DocRef[];
  system: string[];
  evidence: [string, string] | null;
  note: string | null;
};
export type ControlsInfo = { rows: ControlRow[]; counts: Record<ControlStatus, number> };

export type PlatformRisk = {
  id: string;
  risks: {
    id: string;
    component: string;
    failure: string;
    effect: string;
    severity: number;
    before: { o: number; d: number; rpn: number };
    after: { o: number; d: number; rpn: number };
    measures: { rule: string | null; title: string; caught: number | null }[];
    note: string | null;
  }[];
};

// A conversation: each message is its own run, with its own checks, decision and record.
export type Chat = {
  id: string;
  title: string;
  requested_by: { id: string; name: string };
  turns: RunDetail[];
};

export type QueueItem = {
  ask_seq: number;
  requested_by: string;
  question: string;
  standalone_question: string | null;
  chat_id: string;
  tier: string;
  reasons: string[];
  text: string;
  citations: Citation[];
  content_hash: string;
};

export type AuditEntry = {
  seq: number;
  recorded_at: string;
  actor: string;
  event_type: string;
  payload: Record<string, unknown> | null;
  prev_hash: string;
  hash: string;
};

// What POST /ask returns to the requester (pipeline.public_view).
export type AskResult = {
  decision: "released" | "held_for_review" | "refused";
  decision_label: string;
  answer_type: string;
  chat: { id: string; turn: number };
  standalone_question: string | null;
  tier: string;
  reasons: string[];
  message: string;
  citations: Citation[];
  notices: string[];
  receipt: { audit_seq: number; audit_hash: string; ruleset_version: string };
  gates: { n: number; gate: string; by: string; result: string }[];
  ms: Record<string, number>;
};

export type SignResult = {
  ask_seq: number;
  outcome: "approved" | "rejected";
  signature: string;
  content_hash: string;
  receipt: { audit_seq: number; audit_hash: string };
};

// Fetch first, render after: keeps JSX out of try/catch.
export async function settle<T>(
  promise: Promise<T>,
): Promise<{ data: T; error: null } | { data: null; error: string }> {
  try {
    return { data: await promise, error: null };
  } catch (error) {
    return { data: null, error: (error as Error).message };
  }
}

export const getDbHealth = () => getJson<DbHealth>("/health/db");
export const getPersonas = () => getJson<Persona[]>("/personas");
export const verifyAudit = () => getJson<AuditVerification>("/audit/verify");
export const getRuns = (persona: string, filter?: string) =>
  getJson<RunList>(`/runs?persona=${q(persona)}${filter ? `&filter=${q(filter)}` : ""}`);
export const getRun = (persona: string, seq: number) => getJson<RunDetail>(`/runs/${seq}?persona=${q(persona)}`);
export const getTeamRequests = (persona: string) => getJson<TeamRequest[]>(`/team-requests?persona=${q(persona)}`);
export const getTeamCount = (persona: string) => getJson<{ waiting: number }>(`/team-requests/count?persona=${q(persona)}`);
export const getQ9 = () => getJson<Q9Info>("/q9");
export const getControls = () => getJson<ControlsInfo>("/controls");
export const getPlatformRisk = () => getJson<PlatformRisk>("/platform-risk");
export const getChat = (persona: string, id: string) => getJson<Chat>(`/chats/${q(id)}?persona=${q(persona)}`);
export const getReviewCount = (persona: string) => getJson<{ waiting: number }>(`/reviews/count?persona=${q(persona)}`);
export const getQueue = (persona: string) => getJson<QueueItem[]>(`/reviews?persona=${q(persona)}`);
export const getAudit = (persona: string, limit: number, before?: number) =>
  getJson<AuditEntry[]>(`/audit?persona=${q(persona)}&limit=${limit}${before ? `&before=${before}` : ""}`);

export type DocVersion = { version: string; status: string; effective_date: string | null };

export type DocumentSummary = {
  code: string;
  title: string;
  version: string;
  status: string;
  doc_type: string;
  effective_date: string | null;
  owner: string | null;
  client_id: string | null;
  client_name: string | null; // whose document it is; none = PQP's own, or public
  public: boolean; // a published regulation or guideline
  regulatory_status: string | null;
  record_state: string | null;
  source_format: string;
  sections: number;
  versions: DocVersion[];
};

export type DocumentDetail = Omit<DocumentSummary, "sections"> & {
  review_date: string | null;
  required_qualifier: string | null;
  source_url: string | null;
  fingerprint: string | null;
  sections: { path: string; heading: string | null; page: number | null; text: string }[];
};

export type AssuranceInfo = {
  ruleset: { version: string; fingerprint: string };
  screen_rules: { id: string; title: string; note: string; sources?: string[] }[];
  checks: { id: string; title: string; severity: "hard" | "review"; note: string }[];
  tier_rules: { id: string; rule: string; outcome: string }[];
  pack_checks: { id: string; title: string; severity: "hard" | "review"; note: string }[];
  stats: {
    counts: Record<string, number>;
    failed_checks: Record<string, number>;
    rulesets: Record<string, number>;
    audit: { entries: number; ok: boolean };
  };
};

export type LabCase = {
  id: string;
  kind: string;
  name: string;
  question: string;
  claims: { text: string; source: string; quote: string }[];
  expected: string;
  actual: string;
  expected_trigger: string | null;
  triggered: string[];
  notices: string[];
  as_expected: boolean;
};

export type Lab = { ruleset_version: string; cases: LabCase[]; passed: number; total: number };

export const getDocuments = (persona: string) => getJson<DocumentSummary[]>(`/documents?persona=${q(persona)}`);
export const getDocument = (persona: string, code: string, version?: string) =>
  getJson<DocumentDetail>(`/documents/${q(code)}?persona=${q(persona)}${version ? `&version=${q(version)}` : ""}`);
export const getAssurance = () => getJson<AssuranceInfo>("/assurance");
export const getLab = () => getJson<Lab>("/assurance/lab");

export type Trust = {
  counts: Record<string, number>;
  boundary: {
    ai_model: string;
    ai_provider: string;
    ai_note: string;
    embedding_model: string;
    embedding_note: string;
    database: string;
    ruleset_version: string;
  };
  audit: { ok: boolean; entries: number; head_hash: string | null };
  safeguards: { name: string; how: string; ok: boolean | null }[];
  recent_calls: {
    seq: number;
    recorded_at: string;
    question: string;
    asked_by: string;
    model: string | null;
    tokens: number;
    ai_did: string;
    rules_did: string;
    person_did: string;
  }[];
};

type Decision = "released" | "held_for_review" | "refused";

export type Proof =
  | { available: false }
  | {
      available: true;
      recorded_at: string;
      runs: number;
      ruleset: { version: string; fingerprint: string };
      model: string;
      flaky: string[];
      rates: Record<"overall" | "tune" | "clean_holdout" | "contaminated_holdout", string>;
      results: {
        id: string;
        split: string;
        contaminated: boolean;
        persona: string;
        question: string;
        expected: Decision;
        actual: Decision;
        answer_type: string;
        tier: string;
        pass: boolean;
        failures: string[];
        audit_seq: number;
      }[];
      matrix: Record<Decision, Record<Decision, number>>;
      unsafe_releases: number;
    };

export type Sources = {
  documents: { format: string; tenant: string; client: string | null; status: string; count: number }[];
  last_run: {
    audit_seq: number;
    recorded_at: string;
    ingested: string[];
    unchanged: number;
    metadata_updated: string[];
    withdrawn: string[];
    rejected: { source: string; problems: string[] }[];
    failed: unknown[];
  } | null;
};

export const getTrust = (persona: string) => getJson<Trust>(`/trust?persona=${q(persona)}`);
export const getProof = () => getJson<Proof>("/proof");
export const getSources = () => getJson<Sources>("/sources");

// --- document drafting ----------------------------------------------------------------

export type DraftSource = "fixed" | "register" | "entered" | "calculated" | "library" | "brief" | "override";
export type Segment = { text: string; field?: string; filled?: boolean };
export type PreviewBlock =
  | { kind: "h1" | "h2" | "h3" | "p" | "center"; segments: Segment[] }
  | { kind: "table"; header: Segment[][]; rows: Segment[][][] }
  | { kind: "bullets"; items: Segment[][] }
  | { kind: "signatures"; parties: { party: Segment[]; name: Segment[]; title: Segment[] }[] }
  | { kind: "grid"; header: string[]; rows: { style: "group" | "stage" | "row" | "pm" | "total" | "grand"; cells: string[]; span?: number }[];
      numeric?: number[]; widths?: number[]; variant?: "summary" };

// --- the work breakdown behind a statement of work (app/estimate.py) ---
export type EstimateWhere = "remote" | "onsite";
export type EstimateLineInput = {
  id: string;
  name: string;
  deliverable: string;
  dependency: string;
  where: EstimateWhere;
  qty: number;
  unit: string;
  optional: boolean;
  effort: Record<string, number>;   // hours per unit, by role code
  fixed_price: number;
  fixed_cost: number;
  comment: string;
  suggested?: boolean;    // hours the assistant suggested, not yet confirmed by a person
  basis?: string;         // where the suggested hours and quantity come from
  qty_from?: string;      // follows a field of the document (e.g. the audit days)
  where_from?: string;
  when?: Record<string, string | number | boolean>;
};
export type EstimateBucketInput = { id: string; name: string; start_week: number; weeks: number; lines: EstimateLineInput[] };
export type EstimateInput = { profile: string | null; discount: number; pm_share: number; buckets: EstimateBucketInput[] };
export type EstimateLine = EstimateLineInput & {
  active: boolean; hours: number; days: number; price: number; cost: number; margin: number;
  effort_total: Record<string, number>; pm_hours?: number;
};
export type EstimateRole = { code: string; name: string; discipline: string; rate: number; cost: number; list_rate: number; day_rate: number };
export type EstimateTotals = {
  hours: number; days: number; list_price: number; discount: number; discount_rate: number; price: number; cost: number;
  margin: number; margin_pct: number; optional_price: number; onsite_days: number; travel_budget: number;
};
export type Estimate = {
  input: EstimateInput;
  currency: string;
  rate_label: string;
  hours_per_day: number;
  pricing: "fixed" | "tm";
  profile: { id: string; label: string; multiplier: number };
  profiles: { id: string; label: string }[];
  pm_role: string;
  max_discount: number;
  minimum_margin: number;
  roles: EstimateRole[];
  used_roles: string[];
  by_role: { code: string; name: string; hours: number; days: number; day_rate: number; cost: number; price: number }[];
  buckets: (Omit<EstimateBucketInput, "lines"> & {
    lines: EstimateLine[]; pm: { hours: number; days: number; price: number; cost: number };
    hours: number; days: number; price: number; cost: number; margin: number;
  })[];
  optional: (EstimateLine & { bucket: string })[];
  totals: EstimateTotals;
  below_minimum: boolean;
  issues: { line: string | null; issue: string }[];
  to_confirm: string[];
  timeline: { id: string; name: string; start_week: number; weeks: number; start?: string; end?: string }[];
  payments: { kind: "milestones" | "monthly"; rows: { label: string; amount: number }[]; note?: string };
};
export type EstimateSummary = Pick<Estimate, "input" | "totals" | "currency" | "below_minimum" | "minimum_margin" | "profile" | "pricing" | "by_role">;

export type DraftField = {
  name: string;
  label: string;
  group: string | null;
  type: "text" | "date" | "email" | "reference" | "choice" | "site" | "money" | "count";
  ask: string | null;
  hint: string | null;
  long: boolean;
  optional: boolean;
  options: Record<string, string> | null;
  applies: boolean;
  value: string | number | null;
  display: string;
  source: DraftSource;
  issue?: string;
  rule?: string;
  register_value?: string | null;
  calculated_value?: string | number | null;
  citation?: { doc: string; version: string; section: string | null };
  dismissed?: boolean;
};

export type DraftEvaluation = {
  template: { id: string; title: string; version: string; status: string; notice: string };
  client: string;
  fields: DraftField[];
  issues: { field: string; label: string; issue: string }[];
  ready: boolean;
  preview: PreviewBlock[];
  estimate?: Estimate | null;
};

export type DraftInput = { value?: string | number | null; source?: "brief"; dismissed?: boolean };
export type DraftInputs = Record<string, DraftInput>;

export type DraftTemplates = {
  templates: { id: string; title: string; version: string; status: string; summary: string; notice: string; problems: string[] }[];
  clients: { id: string; name: string; short_name: string }[];
  rate_label: string;
  register_notice: string;
};

export type DraftStatus = "pending_review" | "approved" | "rejected";

export type DraftSummary = {
  seq: number;
  recorded_at: string;
  number: string;
  version: number;
  template: string;
  client: string;
  client_name: string;
  author: string;
  author_name: string;
  status: DraftStatus;
  can_review: boolean;
  update?: DocumentUpdate | null;   // built from an earlier knowledge pack version than one now approved
};

export type DraftDetail = {
  seq: number;
  hash: string;
  recorded_at: string;
  number: string;
  version: number;
  template: { id: string; title: string; version: string; notice: string; unchanged: boolean };
  client: string;
  client_name: string;
  author: string;
  author_name: string;
  filename: string;
  file_sha256: string;
  fields: (Pick<DraftField, "name" | "label" | "group" | "type" | "value" | "display" | "source" | "citation" | "register_value" | "calculated_value" | "dismissed" | "rule">
    & { by?: "client" | "consultant" | null; note?: string | null })[];
  preview: PreviewBlock[] | null;   // an SOP draft (kind "sop") carries SopBlock[] here
  kind?: "sop";
  warnings?: SopIssue[];
  coverage?: SopCoverage[] | null;
  status: DraftStatus;
  can_review: boolean;
  can_revise: boolean;
  meanings: { approve: string; reject: string };   // the signature's meaning, exactly as it is recorded
  update?: DocumentUpdate | null;
  revises: number | null;
  revised_by: number | null;
  estimate?: EstimateSummary;   // internal: cost and margin, for PQP's reviewer only
  review?: {
    outcome: "approved" | "rejected";
    reason: string | null;
    signature: string;
    approved_filename: string | null;
    approved_file_sha256: string | null;
    receipt: { audit_seq: number; audit_hash: string };
  };
};

export type BriefReading = {
  inputs: DraftInputs;
  read: string[];
  dropped: { field: string; label: string; value: string }[];
};

export const getDraftTemplates = (persona: string) => getJson<DraftTemplates>(`/drafting/templates?persona=${q(persona)}`);
export const getDrafts = (persona: string) => getJson<DraftSummary[]>(`/drafts?persona=${q(persona)}`);
export const getDraft = (persona: string, seq: number) => getJson<DraftDetail>(`/drafts/${seq}?persona=${q(persona)}`);
export const getDraftCount = (persona: string) => getJson<{ waiting: number }>(`/drafts/count?persona=${q(persona)}`);
export const getSopTypes = (persona: string) => getJson<SopTypes>(`/sop/types?persona=${q(persona)}`);
export const getSopSessions = (persona: string) => getJson<SopSessionSummary[]>(`/sop/sessions?persona=${q(persona)}`);

// The page an invited client opens: null when the link is not valid.
export async function getInvitation(token: string): Promise<SopInvitationView | null> {
  if (!/^[A-Za-z0-9_-]{20,100}$/.test(token)) return null;
  const res = await fetch(`${API_URL}/sop/invitations/${token}`, { headers: KEY });
  if (res.status === 404) return null;
  if (!res.ok) throw new Error(`API invitation returned ${res.status}`);
  return res.json();
}

export const getLibrary = (persona: string) => getJson<LibraryEntry[]>(`/library?persona=${q(persona)}`);
export const getLibraryPack = (persona: string, id: string) => getJson<LibraryPack>(`/library/packs/${q(id)}?persona=${q(persona)}`);
// --- audit documents: checklist, then report, observation letter and CAPA form (files through /audits/*) ---
export type AuditOptions = {
  site_types: { id: string; title: string; areas: string[] }[];
  areas: { id: string; title: string }[];
  markets: string[];
  grades: { id: string; label: string }[];
  clients: { id: string; name: string; sites: { name: string; address: string }[] }[];
  status: string;
  notice: string;
};
export const getAuditOptions = (persona: string) => getJson<AuditOptions>(`/audits/options?persona=${q(persona)}`);

// --- training decks (core GxP topics; a draft's deck is downloaded through /drafts/[seq]/training) ---
export type TrainingTopic = {
  id: string; title: string; subtitle: string; audience: string; minutes: number;
  status: string; slides: number; questions: number;
};
export const getTrainingTopics = (persona: string) => getJson<TrainingTopic[]>(`/training/topics?persona=${q(persona)}`);

export const getPackComparison = (persona: string, id: string, from: number, to: number) =>
  getJson<PackComparison>(`/library/packs/${q(id)}/compare?persona=${q(persona)}&from_version=${from}&to_version=${to}`);

// --- the statement of work assistant and PQP's rates ---
export type AssistantDoc = { name: string; text: string; chars?: number };
export type AssistantTurn = {
  template: string;
  inputs: DraftInputs;
  evaluation: DraftEvaluation;
  reply: string;
  changes: string[];
  dropped: string[];
  questions: string[];
};
export type RateRole = { name: string; discipline: string; cost: number; rate: number };
export type RateCard = {
  currency: string; label: string; hours_per_day: number; minimum_margin: number; max_discount: number;
  travel_per_onsite_day: number; roles: Record<string, RateRole>; profiles: Record<string, { label: string; multiplier: number }>;
};
export type RateSettings = {
  card: RateCard; source: "illustrative" | "pqp"; saved_by: string | null; saved_by_name?: string; saved_at: string | null; can_edit: boolean;
};
