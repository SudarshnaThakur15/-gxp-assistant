// Who does each step of a document's life, from request to signed document, for the How it works page.
// Each step sits in the lane of whoever does it. Kept by hand: update it when a step is built or changes.
// Status on 2 December 2026, from the code and the design documents.

export type LaneId = "p" | "c" | "a" | "e" | "s";

export const LANES: { id: LaneId; name: string; note: string; color: string; tint: string; onColor: string }[] = [
  { id: "p", name: "PQP person", note: "consultant, auditor, SME", color: "var(--color-brand)", tint: "var(--color-brand-soft)", onColor: "var(--color-white)" },
  { id: "c", name: "Client", note: "through a link or outside", color: "var(--color-pqp-violet)", tint: "var(--color-violet-soft)", onColor: "var(--color-white)" },
  { id: "a", name: "AI model", note: "checked before use", color: "var(--color-wait)", tint: "var(--color-wait-bg)", onColor: "var(--color-strong)" },
  { id: "e", name: "Deterministic code", note: "same input, same output", color: "var(--color-ok-text)", tint: "var(--color-ok-bg)", onColor: "var(--color-white)" },
  { id: "s", name: "Signature and record", note: "e-signature, audit trail", color: "var(--color-ink)", tint: "var(--color-sunken)", onColor: "var(--color-white)" },
];

export type Step = {
  lane: LaneId;
  title: string;
  detail?: string;
  /** the file this step produces */
  out?: string;
  /** a decision: drawn with a heavy left edge */
  decision?: boolean;
  /** not built yet */
  planned?: boolean;
  /** where it can go next: step number (1-based), label, and whether the arrow goes back */
  next?: [number, string, boolean?][];
  /** the route ends here */
  end?: boolean;
  tag?: "Once" | "Later";
};

export type Lifecycle = {
  id: "sop" | "sow" | "audit" | "pack";
  tab: string;
  title: string;
  summary: string;
  /** a lane this lifecycle never uses, and why */
  empty?: Partial<Record<LaneId, string>>;
  steps: Step[];
};

export const LIFECYCLES: Lifecycle[] = [
  {
    id: "sop", tab: "SOP", title: "How an SOP is made",
    summary: "A consultant drafts a client's SOP from an approved knowledge pack. No AI is involved: the same answers always give the same document.",
    empty: { a: "No AI in SOP drafting" },
    steps: [
      { lane: "p", title: "Choose the SOP", detail: "One of 66 types, by area or by typing (plain text search)." },
      { lane: "p", title: "Choose the client", detail: "From the shared client library, or add a new client." },
      { lane: "e", title: "Open the draft", detail: "Offers to continue the same SOP if one is in progress. Loads the pack and the client's profile; decides which questions apply." },
      { lane: "p", title: "Confirm the company facts", detail: "Prefilled from the profile: activities, regulators, sites, owner, role titles, existing SOPs. Change any." },
      { lane: "p", title: "Ask the client?", detail: "Send chosen questions to the client, or answer them in the meeting.", decision: true, next: [[6, "Yes"], [8, "No"]] },
      { lane: "c", title: "Client answers by link", detail: "A 24-hour link for the chosen questions. Each answer is marked as given by the client." },
      { lane: "p", title: "Check the client's answers", detail: "Each one stays open until a consultant has checked it." },
      { lane: "e", title: "Fill in what follows", detail: "Rules derive answers from the profile, and pack defaults apply. Each is shown for confirmation." },
      { lane: "p", title: "Decide the client's policies", detail: "Accept the industry-practice suggestion (labelled, not SME-validated) or enter the client's own. Who gave each answer is kept." },
      { lane: "e", title: "Assemble the SOP", detail: "Approved wording only: control table, contents, definitions, responsibilities, numbered steps, records, references, requirement coverage." },
      { lane: "e", title: "Lay out and check the flowchart", detail: "Steps ordered by ELK, lanes and connectors placed by code. The API refuses a box outside its lane or a label over a step." },
      { lane: "e", title: "Anything blocking?", detail: "Missing answers, role titles, layout problems.", decision: true, next: [[9, "Yes", true], [13, "No"]] },
      { lane: "p", title: "Generate the Word draft" },
      { lane: "e", title: "Write the Word file", detail: "Same renderer as the preview. Company facts saved back to the client library; pack version and approvals recorded.", out: "Word draft" },
      { lane: "s", title: "Audit entry", detail: "Append-only and hash-chained: every answer with its source, template and file fingerprints." },
      { lane: "s", title: "QP review and e-signature", detail: "Another person who covers the client re-enters their password. Approve, or reject with a reason. Three wrong passwords lock signing.", decision: true, next: [[17, "Rejected"], [18, "Approved"]] },
      { lane: "p", title: "Revise", detail: "A new version, linked to the rejected one.", next: [[9, "New version", true]] },
      { lane: "e", title: "Approved Word file", detail: "Issued to the client for its own approval.", out: "Word" },
      { lane: "e", title: "Training deck", detail: "PowerPoint built from the recorded draft: notes, quiz, answer slide, training record.", out: "PowerPoint" },
      { lane: "c", title: "Client issues the SOP", detail: "Approval, effective date and training in its own document system, outside the app.", end: true },
      { lane: "e", title: "Flag for update", detail: "Later: when a newer pack version is approved for the client's regions, the draft is flagged with the changes that apply.", end: true, tag: "Later" },
    ],
  },
  {
    id: "sow", tab: "Statement of work", title: "How a statement of work is made",
    summary: "An assistant reads the client's request and proposes the work; the engine checks every proposal and computes every number from PQP's own rates.",
    steps: [
      { lane: "p", title: "Set PQP's rates", detail: "Once, on Settings > Rates. The AI never sees a rate.", tag: "Once" },
      { lane: "s", title: "Rates recorded", detail: "Every save of the rate card is an audit event.", end: true },
      { lane: "p", title: "Paste the client's request", detail: "Email or meeting notes, plus PDF, Word or text files. Choose the client." },
      { lane: "a", title: "Propose the whole SOW", detail: "Chooses the template; proposes buckets, line items, deliverables, client dependencies, roles and hours with their basis, from PQP's building blocks." },
      { lane: "e", title: "Check the proposal", detail: "Keeps a field only if the request's own words support it; keeps known roles only; recomputes every figure from the rate card." },
      { lane: "e", title: "Add facts from the library", detail: "From approved documents the person may see, such as the previous audit at the site, each with its citation." },
      { lane: "p", title: "Review and change", detail: "In the chat or the estimate editor.", decision: true, next: [[8, "Chat instruction"], [10, "Done"]] },
      { lane: "a", title: "Turn the instruction into changes", detail: "Named operations on the breakdown." },
      { lane: "e", title: "Apply or refuse each change", detail: "Each one reported back in the chat.", next: [[7, "Back to review", true]] },
      { lane: "p", title: "Confirm the suggested hours", detail: "Hours the AI suggested stay marked until a person confirms them." },
      { lane: "e", title: "Ready?", detail: "Every line has a deliverable, no unconfirmed hours, fields valid. A margin under the minimum is flagged for the reviewer.", decision: true, next: [[7, "No", true], [12, "Yes"]] },
      { lane: "p", title: "Generate" },
      { lane: "e", title: "Word SOW and workbook", detail: "Fixed contract wording; the client sees its price only. Workbook: effort, cost, margin and pro forma with live formulas.", out: "Word + Excel" },
      { lane: "s", title: "Audit entry", detail: "Template and file fingerprints, every value with its source." },
      { lane: "s", title: "Reviewer e-signature", detail: "Approve, including a flagged price, or reject with a reason.", decision: true, next: [[16, "Rejected"], [17, "Approved"]] },
      { lane: "p", title: "Revise", detail: "A new version, linked to the rejected one.", next: [[7, "New version", true]] },
      { lane: "e", title: "Approved Word file", out: "Word" },
      { lane: "c", title: "Client signs", detail: "Outside the app.", end: true },
    ],
  },
  {
    id: "audit", tab: "Audit documents", title: "How the audit documents are made",
    summary: "The year's programme, then for each audit a plan and a checklist, and after it the report, letter and CAPA form. No AI, and nothing is stored: each document is made from what is uploaded.",
    empty: { a: "No AI in audit documents", s: "Not recorded; signed outside the app" },
    steps: [
      { lane: "p", title: "Start the programme", detail: "Choose the client and the start date; download the inputs." },
      { lane: "e", title: "Prefill the suppliers", detail: "From the client register.", out: "Excel inputs" },
      { lane: "p", title: "Fill in suppliers and areas", detail: "Category, last audit and its result, open regulatory action, quality signals; self-inspection areas with their risk." },
      { lane: "e", title: "Schedule the year", detail: "The first rule that applies sets each due date. Urgent audits first, the rest in the least loaded month. Audit days from the kind of site.", out: "Excel + Word" },
      { lane: "p", title: "Approve the programme", detail: "On its approval block, outside the app." },
      { lane: "p", title: "Set up one audit", detail: "Kind of site, markets, QP on site, areas, dates, mode, team." },
      { lane: "e", title: "Audit plan", detail: "A timed agenda from 09:00 to 17:00, time per area in proportion to its requirements, documents to request in advance.", out: "Word" },
      { lane: "e", title: "Checklist", detail: "Every requirement that applies to the site, quoted word for word from the SOP packs, in 15 audit areas.", out: "Excel" },
      { lane: "p", title: "Carry out the audit", detail: "Grade every row; write each finding and the documents reviewed. Findings and grades are the auditor's own." },
      { lane: "e", title: "Check the filled checklist", detail: "Lead auditor and first day given; a finding for every Major grade; every grade on the list.", decision: true, next: [[9, "Problems listed", true], [11, "Ready"]] },
      { lane: "e", title: "Report, letter and CAPA form", detail: "Findings copied as written; conclusion and letter from fixed sentences; response dates from the grades.", out: "Word zip" },
      { lane: "p", title: "Lead auditor reviews and signs", detail: "Outside the app; sent to the site." },
      { lane: "c", title: "Site returns its CAPA plan", detail: "On the CAPA response form.", end: true },
    ],
  },
  {
    id: "pack", tab: "Knowledge pack", title: "How a knowledge pack is approved",
    summary: "The template every document is built from. Its wording and quotations are checked by code, and an SME approves each version for each region before drafts lose their 'not compliance-ready' notice.",
    steps: [
      { lane: "p", title: "Write or change the pack", detail: "PQP's build team: wording, questions, rules, procedure model and cited requirements, in versioned files." },
      { lane: "e", title: "Verify every quotation", detail: "Each requirement's quote must be found word for word in its source regulation. No AI writes a quote." },
      { lane: "e", title: "Pack checks", detail: "Conditions and references valid, procedure complete, worked examples generate, flowchart lays out on one page.", decision: true, next: [[1, "Fail", true], [4, "Pass"]] },
      { lane: "e", title: "Register a new version", detail: "Fingerprint per region. Only the regions a change affects go back to review; the others carry over." },
      { lane: "s", title: "Version recorded", detail: "Audit events: version created, approvals carried over." },
      { lane: "p", title: "SME reviews", detail: "Template, worked example for a fictional client per region (screen and Word), questions, requirements, comparison with the last version." },
      { lane: "p", title: "Feedback and reference templates", detail: "Comments on single items; model documents uploaded. Every upload, opening and deletion is audited." },
      { lane: "a", title: "Propose changes from feedback", detail: "Planned: PQP's private model suggests small typed edits, each run through the pack checks and accepted by a person.", planned: true },
      { lane: "s", title: "SME decision, e-signed per region", detail: "Password re-entered; the meaning of the decision stated.", decision: true, next: [[1, "Changes requested", true], [10, "Approved"]] },
      { lane: "e", title: "Approved for that region", detail: "Drafts for clients in approved regions lose the notice; documents built from older versions are flagged for update." },
      { lane: "p", title: "Consultants draft from it", detail: "SOPs, statements of work, audit documents and training decks.", end: true },
    ],
  },
];

export type Edge = { from: number; to: number; label: string; back: boolean; dashed: boolean };

// The arrows: a step's own `next` list, or else straight on to the following step unless the route ends.
export function edgesOf(steps: Step[]): Edge[] {
  const out: Edge[] = [];
  steps.forEach((s, i) => {
    if (s.next) {
      for (const [to, label, back] of s.next) {
        const t = to - 1, isBack = !!back || t <= i;
        out.push({ from: i, to: t, label, back: isBack, dashed: isBack });
      }
    } else if (!s.end && i + 1 < steps.length) {
      out.push({ from: i, to: i + 1, label: "", back: false, dashed: !!(s.planned || steps[i + 1].planned) });
    }
  });
  return out;
}
