import type { DraftSource, DraftStatus } from "@/lib/api";

export const DRAFT_STATUS: Record<DraftStatus, { tone: "wait" | "ok" | "fail"; label: string }> = {
  pending_review: { tone: "wait", label: "Waiting for QP review" },
  approved: { tone: "ok", label: "Approved internally" },
  rejected: { tone: "fail", label: "Rejected" },
};

export const SOURCE_LABEL: Record<DraftSource, string> = {
  fixed: "Template",
  register: "Client register",
  entered: "Entered",
  brief: "From the brief",
  calculated: "Calculated",
  override: "Edited calculation",
  library: "Library",
};
