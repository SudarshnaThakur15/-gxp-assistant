# PQP Knowledge Assistant: what it does

**Status on 2 December 2026.** A working demo with fictional clients. Every template is waiting for review by a
subject-matter expert (SME), so every document it produces is marked as a draft that is not compliance-ready.

This page explains the app in plain language: what a PQP consultant can produce with it, how drafting works, what
is automated and what stays with people, and what comes next. The detailed design documents are listed at the end.

## In one paragraph

The Assistant drafts the documents a pharmaceutical quality consultancy writes again and again for its clients:
standard operating procedures (SOPs), statements of work, audit documents and training decks. It starts from
**knowledge packs**: templates whose wording, questions and regulatory references are written once and approved
by an SME, then reused for every client. The consultant answers a short set of questions (most are already
answered from what PQP knows about the client), and the Assistant assembles a finished Word document with its
flowchart, tables and references. Every draft goes to a Qualified Person (QP) or reviewer for an electronic
signature, and every step is written to a tamper-evident audit trail.

## What a consultant can produce today

| Area | What it produces | Where in the app |
|---|---|---|
| **SOPs** | A client-specific SOP in Word: document control table, contents, purpose and scope, definitions, responsibilities, numbered procedure steps, a swimlane flowchart, records and references. **66 SOP types**, grouped by area of the quality system (governance, documentation, deviations and CAPA, audits, personnel, release, facilities and equipment, materials, production, packaging, laboratory, clinical supply and others). | Work > Drafts > New draft > SOP |
| **Statements of work** | A costed SOW in Word and an Excel workbook with the effort estimate, from a pasted client request or attached files. An assistant proposes the work breakdown and hours; PQP's own rate card sets every price. | Work > Drafts > New draft > Statement of work |
| **Audit documents** | The year's audit programme (Excel and Word), an audit plan, a checklist for the kind of site being audited, and, from the filled-in checklist, the audit report, observation letter and CAPA response form. | Work > Audits |
| **Training decks** | Editable PowerPoint decks with speaker notes, a quiz, a hidden answer slide and a training record: one from any SOP draft, and eight core GxP topics (GMP and GDP awareness, data integrity, documentation, deviations and CAPA, change control and risk, aseptic behaviour, cleaning and hygiene, and more). | Library > Training, and the Training deck button on an SOP draft |
| **Cited answers** | Answers to regulatory and procedural questions, quoting the exact regulation or PQP document. Answers that need a person's judgement are held until a reviewer signs them. | Work > Ask |
| **Knowledge pack review** | Where SMEs read each template, its worked example, its questions and the requirements behind it, leave feedback and sign it off region by region (GB, EU, US). | Library > Knowledge packs |

## How an SOP is drafted

Example: a self-inspection SOP for Bluefield Therapeutics (a fictional US sponsor).

1. **Choose the document.** Drafts > New draft > SOP. The six most common SOPs are one click away; the other 60
   can be browsed by area or found by typing.
2. **Choose the client.** An existing client from the client library, or a new one. If the same SOP is already in
   progress for that client, the Assistant offers to continue it instead of starting again.
3. **Confirm the company facts.** What PQP already knows about the client (its activities, the regulators it
   answers to, its sites, which department owns the procedure, who holds each role, its existing SOPs) is shown
   for one confirmation. A new client answers these once; every later SOP reuses them.
4. **Answer this SOP's questions.** Anything that follows from the client's profile is filled in by rules and
   shown for confirmation. The client's own decisions (how often each area is inspected, how findings are graded,
   how soon a report is issued) come with a suggestion based on industry practice, clearly labelled as not yet
   SME-validated. The consultant can accept it, enter the client's own answer, or **send the questions to the
   client** through a 24-hour link.
5. **Watch the document build.** The Word document and the flowchart update with every answer. The Checks tab
   shows what still blocks the draft, what to confirm with the client, and that every requirement the SOP must
   meet is covered.
6. **Generate the Word draft.** It goes to the QP reviewer with a list of every answer PQP proposed, so the client
   confirms each one before the SOP is issued. A training deck can be made from the same draft.

With the client's profile on file and the suggestions accepted, a complete deviation management SOP (24 questions)
takes about ten clicks.

### The flowchart

Every SOP has a swimlane flowchart built from the same procedure model as the numbered steps, so the diagram and
the text cannot disagree. Each role is a row, the procedure reads left to right, and step numbers match section 5.
Decisions show each outcome on its own line (Yes and No never share a corner), and loops back are dashed. The roles
are the client's own titles, so if a client calls its self-inspector "QA auditor", the lane says so. The chart
prints on one A4 landscape page whenever its labels stay legible; on screen it can be opened full screen, zoomed and
clicked to read any step in full.

### Changing roles and steps

A client's organisation rarely matches the pack exactly. On the Flowchart tab the consultant selects a step and can:

- **give it to another role**, including a new one (for example when Quality Assurance is split between "QA1" and
  "QA2"); the step keeps its approved wording;
- **rename a role** to the client's own title;
- **add a step after it** in the client's own words, for a role of the client's choosing.

The numbered steps, the responsibilities table and the flowchart change together. A step added by the client is
marked as not from the approved pack and listed for the QP reviewer, as is every step that changed role. A Qualified
Person's steps cannot move to another role, and no step of the pack can be removed. Every change can be undone, is
recorded with the draft, and, for a client added in the app, is kept in its profile for its next SOP of the same
type. No AI is involved: the consultant makes each change by clicking.

## What is automated, and what stays with people

| Done by fixed rules (no AI) | Done by an AI model, then checked | Always a person |
|---|---|---|
| The wording of every SOP, contract clause, audit document and training slide (from approved packs) | Reading a client request or attached files for a statement of work, and proposing the work breakdown and hours | Every decision that belongs to the client (classification, deadlines, frequencies) |
| Which requirements apply to a client, and which text and steps follow from them | Answering questions from the document library, with every quotation checked word for word against the source | Approving a knowledge pack (an SME, per region) |
| The flowchart layout, numbering, tables and Word files | Turning a consultant's chat instructions into changes to a statement of work | Signing a draft or a held answer (QP or reviewer, with password re-entry) |
| Every price, total and margin (from PQP's rate card) | | Confirming any hours the AI suggested before a SOW can be generated |
| Applying changes to an SOP's roles and steps, and checking them | | Deciding those changes (who does a step, a client's own step) |
| The audit trail and its tamper check | | Findings and grades in an audit |

The SOP engine calls no AI at all: the same answers always produce the same document. This is deliberate, so
that PQP's approved wording never drifts from one client to the next.

## Safeguards

- **Approved templates only.** A draft uses a knowledge pack only for the regions an SME has approved. Until then,
  every page carries "Draft · not approved: not a compliance-ready document".
- **Every answer has a source.** Each value in a draft records where it came from: the client's profile, a rule,
  an industry-practice suggestion, the consultant or the client.
- **Electronic signatures.** Reviewers re-enter their password for every signature; the signature is linked to the
  exact text signed, and three wrong passwords lock signing (21 CFR Part 11 and EU GMP Annex 11 controls).
- **Audit trail.** Every draft, answer change, signature, rate change and pack decision is recorded in a
  hash-chained log that cannot be edited.
- **Client walls.** When asking questions, consultants see only their own clients' documents. Drafting works from
  a shared client library that every PQP drafter can use.

## Current limits

- **Fictional clients.** Clients, products and the people at the clients are invented; the PQP accounts use PQP's own
  team. PQP's real SOPs are kept out of the system.
- **No SME approval yet.** All 77 knowledge packs (66 SOPs, 2 statements of work, the audit pack and 8 training
  topics) are waiting for review, so every output is a draft for consultant review.
- **Demo hosting.** The API runs on a free hosting plan that sleeps when idle: the first request after a quiet
  period can take about a minute. Open the app a few minutes before a demonstration.
- **Sign-in.** A persona switcher stands in for real sign-in.

## Suggested demonstration (about 10 minutes)

1. **Drafts > New draft > SOP > Deviation management > Kingsley.** Show the company facts filled in from the client
   library and confirmed in one click.
2. Answer two questions with the suggestion and one with a client-specific value; show the document and the
   flowchart change. Open the flowchart full screen, then select a step and give it to a new role (for
   example "Investigator 2"): a new lane appears, and Undo puts it back.
3. Show **Ask the client**: the link that lets the client answer the remaining questions.
4. Open **Checks**: nothing blocks the draft, every requirement is covered, the client confirmations are listed.
5. **Generate Word draft**, download it, then make the **training deck** from it.
6. **Library > Knowledge packs**: how an SME reviews and approves a template once for every client.
7. If time allows: a statement of work from a pasted client email, or an audit checklist.

For the time-saving comparison, PQP should supply its usual time to write each of these documents by hand.

## Planned next

From the review on 2 December 2026, not yet built:

- **One client workspace**: the client details gathered when a project is scoped (who the client is, what it does,
  which regulations apply, which modules PQP will deliver) held in this app, so each document starts from them.
  The app's look and feel to follow PQP's own platform.
- **Reviewing a client's existing SOPs**: upload an SOP, check it against the same requirements the packs use,
  and score it, so gaps and risks are visible.
- **New SOP types on request**: a way for PQP to define a new template from its questions and structure.
- **QP import and release pack**: the checklist, evidence and draft declaration for a batch's import route.

## Further reading

| Document | Covers |
|---|---|
| [README](../README.md) | Setup, the question pipeline, signatures, the audit trail |
| [sop-drafting-engine.md](sop-drafting-engine.md) | The SOP engine's research, design and decisions |
| [knowledge-pack-library.md](knowledge-pack-library.md) | SME review and approval of templates |
| [sow-assistant.md](sow-assistant.md), [sow-estimate.md](sow-estimate.md) | Statements of work and their estimates |
| [audit-documents.md](audit-documents.md) | Audit programme, plan, checklist and report |
| [training-decks.md](training-decks.md) | Training decks |
| [ingestion-lessons.md](ingestion-lessons.md) | How documents are loaded into the knowledge base |
