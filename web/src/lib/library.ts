// Types of the knowledge pack library (API: app/library.py; docs/knowledge-pack-library.md).

export type RegionState = "in_review" | "approved" | "changes_requested";

// sop: SOP knowledge pack; tpl: statement-of-work template; aud: the audit pack; trn: a core training topic.
export type PackKind = "sop" | "tpl" | "aud" | "trn";

export type LibraryEntry = {
  id: string; kind: PackKind; code: string; title: string; doc_type: string; summary: string; area: string;
  label: string; version: number; since: string; regions: string[]; status: Record<string, RegionState>;
  last_decision: string | null; open_feedback: number; search: string;
};

export type PackItem = { kind: string; id: string; label: string; regions: string[] | null; section: string | null };

export type PackFeedback = {
  id: number; version: number; item_kind: string; item_id: string; item_label: string; author: string; author_name: string;
  created_at: string; body: string; proposed_text: string | null; status: "open" | "accepted" | "not_accepted" | "resolved";
  status_reason: string | null; status_by_name: string | null; status_at: string | null; resolved_in: number | null;
  item_changed_in?: number | null;   // FB-05: the first later version in which its item changed
};

export type PackReference = {
  id: number; filename: string; content_type: string; size_bytes: number; sha256: string; note: string | null;
  uploaded_by_name: string; uploaded_at: string; deleted_by_name: string | null; deleted_at: string | null; delete_reason: string | null;
};

export type PackDecision = {
  id: number; region: string; decision: "approved" | "changes_requested"; signer_name: string; meaning: string; reason: string | null;
  carried_from: number | null; signed_at: string; audit_seq: number;
};

export type PackQuestion = {
  id: string; text: string; help: string | null; type: string; options: Record<string, string> | null; required: boolean;
  policy?: boolean; layer?: string; group?: string | null; label?: string; source?: string; rule?: string | null;
  when: string | null; regions: string[] | null;
  default: { value: unknown; class: string; note?: string; mode: string } | null;
};

export type LibraryPack = Omit<LibraryEntry, "search" | "since" | "last_decision" | "open_feedback"> & {
  sha256: string; region_names: Record<string, string>; can_act: boolean;
  decisions: Record<string, { decision: string; signer_name: string; carried_from: number | null; signed_at: string }>;
  versions: { version_no: number; label: string; regions: string[]; summary: string; created_at: string; sha256: string; decisions: PackDecision[] }[];
  items: PackItem[];
  feedback: PackFeedback[];
  references: PackReference[];
  to_update: DocumentToUpdate[];
  template: {
    sections?: { id: string; title: string; parent?: string; generate?: string; when: string | null; regions: string[] | null;
      blocks: { id: string; text: string; when: string | null; regions: string[] | null; basis: string[] }[] }[];
    steps?: { id: string; kind: string; lane: string; phase: string; label: string | null; text: string; when: string | null; regions: string[] | null }[];
    phases?: { id: string; title: string }[];
    roles?: { id: string; name: string }[];
    // target: the item a comment on this block is about (null: none, e.g. a heading; absent: the block's own wording)
    body?: { id: string; kind: string; text: string; target?: { kind: string; id: string; label: string } | null }[];
  };
  questions: PackQuestion[];
  requirements: { id: string; source: string; source_title: string; locator: string; quote: string; class: string; regions: string[] | null; applies_when: string | null }[];
};

export const STATE_TEXT: Record<RegionState, string> = {
  in_review: "In SME review",
  approved: "Approved",
  changes_requested: "Changes requested",
};
export const STATE_TONE: Record<RegionState, "wait" | "ok" | "fail"> = { in_review: "wait", approved: "ok", changes_requested: "fail" };
export const REGION_SHORT: Record<string, string> = { GB: "GB", EU: "EU", US: "US", ALL: "All regions" };
export const REGION_NAME: Record<string, string> = { GB: "Great Britain", EU: "European Union", US: "United States", ALL: "All regions" };
export const STATE_SHORT: Record<RegionState, string> = { in_review: "In review", approved: "Approved", changes_requested: "Changes requested" };

// Document types as the library shows them: short, and in the plural for filters.
const TYPE_SHORT: Record<string, [string, string]> = {
  "Standard operating procedure": ["SOP", "SOPs"],
  "Statement of work": ["Statement of work", "Statements of work"],
  "Audit documents": ["Audit pack", "Audit documents"],
  "Training topic": ["Training topic", "Training topics"],
};
export const typeLabel = (docType: string, plural = false) => TYPE_SHORT[docType]?.[plural ? 1 : 0] ?? docType;

// One status for a whole pack: changes requested anywhere wins, then anything still in review.
export function overallState(status: Record<string, RegionState>): RegionState {
  const states = Object.values(status);
  if (states.includes("changes_requested")) return "changes_requested";
  return states.length && states.every((s) => s === "approved") ? "approved" : "in_review";
}

// Stage 2: comparing versions (VER-02) and documents built from an earlier version (VER-05).
export type DiffRun = { op: "same" | "removed" | "added"; text: string };
export type PackChange = {
  kind: string; id: string; group: string; label: string; regions: string[] | null; change: "added" | "removed" | "changed";
  text: string | null; fields: { field: string; before: string | null; after: string | null; diff: DiffRun[] }[];
};
export type PackComparison = { pack: string; from: number; to: number; changes: PackChange[]; regions_changed: string[]; counts: Record<string, number> };
export type DocumentUpdate = {
  pack: string; from_version: number | null; to_version: number; regions: string[]; count: number | null; note?: string; changes?: PackChange[];
};
export type DocumentToUpdate = DocumentUpdate & { seq: number; number: string; client_name: string; status: string; recorded_at: string };
