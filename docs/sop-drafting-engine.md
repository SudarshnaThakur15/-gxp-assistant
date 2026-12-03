# SOP drafting engine: findings, architecture and assumptions

**Status:** phase 1 built (quality risk management, Appendix B), with the flowchart, document layout and conversational start revised on 27 November 2026; see "Implementation status" in §22. The rest is the agreed design.
**Date:** 26 November 2026. Every regulatory citation was checked against its official text on this date (Appendix A says how).
**Scope:** the Drafts section (`/drafts`, `api/app/drafting.py`, `drafting/`), extended from one contract template (the audit statement of work) to standard operating procedures (SOPs).

How to read it:

- **Part A, Findings (sections 3 to 13)**, is written so that a pharmaceutical quality expert can check it without reading any code.
- **Part B, Architecture (sections 14 to 22)**, is how we would build it.
- **Part C, Open items (sections 23 to 25)**, lists our assumptions, the questions for a subject matter expert (SME) and the decisions we need from you before building.

## Contents

- [0. Summary](#0-summary)
- [1. Scope, method and evidence rules](#1-scope-method-and-evidence-rules)
- [2. Starting point: what the Drafts section does today](#2-starting-point-what-the-drafts-section-does-today)
- **Part A: Findings**
  - [3. How an SOP is created today](#3-how-an-sop-is-created-today)
  - [4. SOP taxonomy](#4-sop-taxonomy-deliverable-1)
  - [5. Procedure archetypes, comparison and patterns](#5-procedure-archetypes-comparison-and-patterns-deliverable-2)
  - [6. What every SOP contains: the common document schema](#6-what-every-sop-contains-the-common-document-schema-deliverable-3)
  - [7. Inputs and questionnaire patterns](#7-inputs-and-questionnaire-patterns-deliverables-4-and-5)
  - [8. Decision logic](#8-decision-logic-deliverable-6)
  - [9. Roles and responsibilities](#9-roles-and-responsibilities)
  - [10. Dependencies between SOPs](#10-dependencies-between-sops-deliverable-7)
  - [11. Regulatory reference map](#11-regulatory-reference-map-deliverable-11)
  - [12. Contradictions, exceptions and where automation fails](#12-contradictions-exceptions-and-where-automation-fails)
  - [13. Public, consultant and client knowledge](#13-public-consultant-and-client-knowledge)
- **Part B: Architecture**
  - [14. Design principles](#14-design-principles)
  - [15. Knowledge packs: reasoning done once, at design time](#15-knowledge-packs-reasoning-done-once-at-design-time)
  - [16. Runtime pipeline](#16-runtime-pipeline-deliverable-13)
  - [17. Procedure model and diagram schema](#17-procedure-model-and-diagram-schema-deliverable-8)
  - [18. Diagram engine](#18-diagram-engine-deliverables-9-and-10)
  - [19. Where the LLM is used, and where it is not](#19-where-the-llm-is-used-and-where-it-is-not)
  - [20. Validation and human review](#20-validation-and-human-review-deliverable-12)
  - [21. Fit with the existing code, data and audit trail](#21-fit-with-the-existing-code-data-and-audit-trail)
  - [22. Build plan](#22-build-plan)
- **Part C: Open items**
  - [23. Assumptions register](#23-assumptions-register)
  - [24. Questions for a pharmaceutical SME](#24-questions-for-a-pharmaceutical-sme-deliverable-14)
  - [25. Decisions](#25-decisions)
- [Appendix A: Sources](#appendix-a-sources)
- [Appendix B: Phase 1 SOP, quality risk management](#appendix-b-phase-1-sop-quality-risk-management-qs-03)

Where each of the 14 requested deliverables lives: taxonomy §4 · comparative analysis §5 · document schema §6 · SOP-specific inputs §7.4 · questionnaire patterns §7.3 · decision frameworks §8 · dependency map §10 · procedure and diagram schemas §17 · interactive diagrams §18 (built in phase 1, §22) · diagram architecture §18 · regulatory mapping §11 · validation and human review §20 · end-to-end architecture §16 and §21 · SME questions §24.

---

## 0. Summary

### What we found

1. **SOPs vary far less in structure than in content.** Almost every quality-system SOP we examined follows one of seven procedure shapes ("archetypes", §5). Most of the difference between two companies' versions of the same SOP sits in a small set of *policy parameters*: who does each step, how events are classified, deadlines, who must be told, and which system holds the record. This is a well-supported hypothesis, not a proven fact (assumption A1). It is what makes a mostly deterministic engine viable.
2. **Regulations set the envelope, not the text.** EU GMP, 21 CFR 211, ICH Q7 and WHO GMP require procedures on named topics. They also require procedures to be approved, signed and dated by authorised people, uniquely identified, regularly reviewed and written as clear instructions (§6.1). None of them prescribes section headings, a classification scheme or internal closure deadlines. Those are industry practice or the client's decision, and the engine must never present them as requirements.
3. **A few obligations are hard, specific to one regime and easy to get wrong.** These must become explicit decision points in the procedure, switched on by the client's profile (§8):
   - US Field Alert Reports within 3 working days (21 CFR 314.81(b)(1)).
   - US biological product deviation reports within 45 days (21 CFR 600.14).
   - EU/GB reporting of quality defects that may cause a recall or supply restriction (EU GMP 8.15).
   - QP awareness of deviations (Annex 16 §3; EU GMP 8.1).
   - Manufacturer-to-MAH notice of supply constraints (EU GMP 5.71).
4. **The EU documentation and computerised-system texts are moving.** Revised Chapter 4, revised Annex 11 and the new Annex 22 (AI) are still consultation drafts on 26 November 2026. The consultation closed on 7 October 2025, and the inspectors' working group targets a final text for Q4 2026. Draft Annex 22 keeps large language models (LLMs) out of critical GMP uses and requires a qualified person "in the loop" for any other GMP use. An SOP drafting tool must therefore keep a named person responsible for every output, as the existing app already does for answers and drafts.
5. **ELK.js, the requested layout engine, has no swimlane support.** An ELK maintainer confirmed this (§18.3). Role lanes need a two-stage layout: ELK orders the steps, then our code places them in lanes and routes the connectors. This is the main technical risk and gets a spike first.

### What we propose

A template-and-rules engine that generalises the existing SOW drafting design (§2):

- Approved wording lives in versioned *SOP type packs*.
- A questionnaire collects facts once per client and policy decisions per SOP.
- Deterministic rules select the content.
- **One procedure model per SOP produces both the numbered procedure text and the swimlane diagram**, so the two cannot disagree.
- The LLM is used only in small, checked slots (reading a consultant's notes, client-specific narrative), and the draft is complete without it.
- The costly reasoning is done once at design time and reviewed by an SME, not repeated by the production model: interpreting regulations, deciding which requirements apply, writing standard wording and designing procedures (§15).

### Decisions taken (26 November 2026)

First SOP: **quality risk management** (Appendix B). Jurisdictions: **GB, EU and US**. LLM: a **self-hosted open-weight model**. Diagrams: **swimlanes**. Questionnaire answers come from **the client and PQP consultants**, and each answer records who gave it. **No SME is available yet**, so packs stay pending SME approval and every draft is marked not compliance-ready. Boundary: **drafting only** (generate, review, export). §25 has the details and the working rules.

### Decisions taken (27 November 2026)

Flowcharts run **left to right, with the roles as rows**, on **one A4 landscape page** whenever the labels stay legible, with lightly coloured boxes. Drafting **starts as a conversation**: what the person is looking for, which document, which client, then that document's own questions; the full forms stay as an alternative. SOP documents gain a **document control table, a table of contents and tables** for definitions, responsibilities, records and references, in one type hierarchy. The remaining SOP types are built in **nine batches, most crucial first**, starting with the quality system backbone (§22); every type is eventually covered. §25 has the details.

---

## 1. Scope, method and evidence rules

**In scope.** GMP quality-system SOPs for the kinds of organisations a quality consultancy serves:

- sponsors and virtual companies;
- contract manufacturers;
- importers and QP certification sites;
- QC laboratories;
- distributors.

They are written under UK (Great Britain), EU and US requirements, with ICH and WHO as the international baseline.

**Out of scope for now:**

- medical devices (21 CFR 820, now the Quality Management System Regulation, effective 2 February 2026);
- veterinary GMP (separate EU implementing regulations since 16 July 2026);
- pharmacovigilance and clinical-site SOPs, except where a GMP SOP hands over to them;
- equipment- or product-specific work instructions (§12).

**Method.**

1. We read the regulations already in `corpus/public/`: 21 CFR 211; EU GMP Annexes 1, 11, 13 and 16; draft Annex 22; Part IV; ICH Q9(R1) and Q10; MHRA IMP and clinical-trial GMP pages.
2. We checked every other citation against the official text on 26 November 2026: EudraLex Volume 4, eCFR, FDA, ICH, WHO, PIC/S and MHRA. Where a source could not be read directly, Appendix A says so.
3. We surveyed SOPs that public bodies publish, to see how they are structured (§6.2).
4. We compared SOP types to separate shared patterns from specific ones (§5).

**Confidentiality.** No client SOP or consultancy methodology document was used. PQP's own approved SOPs stay metadata-only and contributed nothing here. Everything below is from public sources or is labelled as our assumption.

### Evidence classes used throughout

| Class | Meaning | Example |
|---|---|---|
| **U** | Universal requirement: required in every regime we cover (EU/GB, US, ICH, WHO) | Written procedures for handling complaints |
| **R** | Regulatory requirement specific to one regime, or with regime-specific detail | US Field Alert Report within 3 working days |
| **P** | Industry practice: common, but required by no text we found | A "Purpose" section; a 30-day closure target |
| **C** | Customer-specific: a fact about the client, or a decision only the client can make | Deviation classification criteria |
| **A** | Our assumption, to be validated (listed in §23) | Most variation is in policy parameters |

**Confidence.** **High** means verified text, or consistent across all sources. **Medium** means consistent practice or partial evidence. **Low** means a hypothesis.

**Strength of a source.** The requirement catalogue (§15) stores a source's wording and its binding status separately, because the same word carries different weight in different documents:

- **Binding law:** 21 CFR; EU directives and regulations; the UK Human Medicines Regulations 2012.
- **GMP and GDP guidelines:** EudraLex Volume 4 and PIC/S PE 009. They interpret the law and inspectors work from them. They say "should", and are read as expectations.
- **Guidance:** FDA guidance, ICH, WHO, and the MHRA and PIC/S data integrity guidance.
- **Drafts.**

FDA states that "should" in its guidance "means that something is suggested or recommended, but not required" (Data Integrity Q&A, 2018, section I).

---

## 2. Starting point: what the Drafts section does today

The existing engine (`api/app/drafting.py`, `drafting/templates/audit-sow.yaml`) already follows the principles an SOP engine needs:

| Today (audit SOW) | Why it matters for SOPs |
|---|---|
| Fixed wording with named gaps. Drafting never changes the fixed text; `when` blocks choose between fixed alternatives | Approved SOP wording must not drift between clients |
| Every field declares its source: `fixed`, `register`, `entered`, `calculated` or `library`, and a person confirms it | Separates facts, decisions and derived values |
| Deterministic checks before a draft exists (required fields, formats, no placeholders, cross-field rules) | Fail closed |
| One renderer for the live preview and the Word file | The reviewer signs exactly what they saw |
| The LLM only reads a consultant's brief into fields, and every value is checked against the brief's words (`brief_supports`) | A bounded, verifiable LLM role |
| Audit entry with the template's and the Word file's SHA-256; e-signature with a stated meaning; append-only `draft_files` | Traceable, tamper-evident drafting record |

What an SOP needs that the SOW engine lacks:

1. a questionnaire with conditional questions and a client profile reused across documents;
2. conditions richer than equality;
3. generated structures: roles tables, definitions, references and numbered procedure steps;
4. a procedure model and diagrams;
5. links from each requirement to the text that meets it, with a coverage check;
6. consistency across a client's whole SOP suite (one classification scheme, one set of deadlines);
7. versioned, multi-file content packs.

The proposal keeps every existing principle and adds these seven.

---

# Part A: Findings

## 3. How an SOP is created today

We reconstructed the SOP lifecycle in which a consultant takes part. The sources were the regulatory expectations on documents (EU GMP Chapter 4; 21 CFR 211.100(a); ICH Q7 6.10) and public practice. The stages and who owns them are industry practice (class P). SMEs should confirm them (§24, A-questions).

| # | Stage | What happens | Knowledge needed | Who | Can the engine do it? |
|---|---|---|---|---|---|
| 1 | Trigger | Gap analysis, audit or inspection finding (e.g. a 483 response), new activity or licence, QMS build, periodic review | The client's situation | Consultant and client | No: it is an input |
| 2 | Scope the suite | Which SOPs, the boundaries between them (deviation vs OOS vs complaint), build order | Taxonomy, dependencies, client type | Consultant | Partly: suggest a suite from the profile (§10) |
| 3 | Gather facts | Organisation, roles, systems, current practice, existing SOP index | Client-specific | Consultant interviews client | Questionnaire, plus extraction from notes or documents |
| 4 | Map requirements | Which regulations apply to this client's activities and markets | Public regulations plus interpretation | Consultant | Yes, by rules over a verified catalogue |
| 5 | Decide policy | Classification scheme, deadlines, approval levels, notification duties | Practice plus the client's risk appetite | Client, advised by consultant | No. It is a decision, so the engine offers labelled defaults only |
| 6 | Draft | Structure, standard sections, procedure steps, forms, flowchart | Templates, standard wording, procedure patterns | Consultant | Mostly, by assembling from packs |
| 7 | Align | Cross-references, consistent terms and deadlines across SOPs, training impact | The client's SOP index | Consultant | Yes, by checks |
| 8 | Review | Process owner ("can it be followed as written?"), QA ("is it compliant?"), sometimes RA or QP | Judgement | Client and consultant | Checks support it; judgement stays human |
| 9 | Approve and implement | Approval in the client's document system, training, effective date, superseded version withdrawn | The client's DMS | Client | No: the engine hands over (A3) |
| 10 | Maintain | Periodic review; revisions under change control | — | Client | Later (revision mode, phase 3) |

Stages 4, 6 and 7 are knowledge-heavy but the same for every client, so they can be compiled at design time (§15). Stages 3 and 5 are client-specific, so they become questionnaires. Stage 8 is judgement and must stay human. Stage 9 happens in the client's own document system: the platform drafts, it does not make an SOP effective (A3).

## 4. SOP taxonomy (deliverable 1)

One axis is not enough to drive the software, so the taxonomy has three:

- **Area of the quality system:** where the SOP sits. This follows the EU GMP Part I chapters and the six systems of FDA Compliance Program 7356.002 (Quality; Facilities and Equipment; Materials; Production; Packaging and Labeling; Laboratory Control).
- **Procedure archetype:** how the procedure behaves (§5). It drives the questionnaire modules and the diagram patterns.
- **Organisation type:** whether the SOP applies at all (§8, table D-02).

**Document hierarchy.** EU GMP Chapter 4 (Principle) separates two kinds of document:

- **Instructions:** specifications; manufacturing formulae and processing, packaging and testing instructions; procedures; protocols; technical agreements.
- **Records and reports:** records, certificates of analysis and reports.

It defines procedures ("otherwise known as Standard Operating Procedures, or SOPs") as documents that "give directions for performing certain operations". The engine drafts SOPs. It references policies, forms and work instructions but does not draft equipment-specific instructions in the first waves.

### 4.1 The taxonomy

**Applies to:**

- M: manufacturer, including contract manufacturers
- V: virtual company or sponsor without its own manufacturing
- I: importer or QP certification site
- L: QC laboratory
- D: wholesaler or distributor (GDP)
- A: API manufacturer
- MAH: marketing authorisation holder
- all: every organisation type

**Archetype codes** (§5):

| Code | Archetype |
|---|---|
| C | Case |
| W | Change and approval workflow |
| P | Periodic programme |
| L | Lifecycle (qualification and validation) |
| S | Status flow |
| T | Task instruction |
| G | Governance |

**Anchors** are the main written requirement. Every citation was checked against the official text, except those marked † (cited at chapter level from the guideline's table of contents; the paragraph was not re-checked) and ‡ (read only through search summaries, because EUR-Lex blocks automated access). Section 11 has the fuller map.

| Code | SOP type | Arch. | Applies to | Anchor |
|---|---|---|---|---|
| **QS** | **Quality system governance** | | | |
| QS-01 | Quality manual and quality policy (a policy document, not an SOP; kept because the engine will draft other documents too) | G | all | ICH Q10 1.8, 2.2 |
| QS-02 | Management review | P | all | EU GMP 1.6; ICH Q10 2.6, 3.2.4, 4.1; GDP 1.4 |
| QS-03 | Quality risk management | G | all | EU GMP 1.12–1.13; ICH Q9(R1) |
| QS-04 | Product quality review | P | M, A, MAH | EU GMP 1.10–1.11; 21 CFR 211.180(e); ICH Q7 2.50–2.51 |
| QS-05 | Quality metrics and trending | P | all | ICH Q10 3.2.1 |
| QS-06 | Escalation of significant quality events to management | C | all | ICH Q7 2.18; ICH Q10 2.5(c); EU GMP 2.9 (escalation among shared responsibilities) |
| QS-07 | Regulatory inspection hosting and commitments (one pack with AU-04) | C | all | ICH Q7 2.18; ICH Q10 3.2.4 (inspection results and commitments are review inputs) |
| QS-08 | Data governance and data integrity | G | all | MHRA GxP DI guidance (2018) 6.5; PIC/S PI 041-1 §5; WHO TRS 1033 Annex 4; draft EU GMP Ch.4 4.10–4.18 (draft) |
| **DC** | **Documentation** | | | |
| DC-01 | Document control ("SOP on SOPs") | W | all | EU GMP 4.1–4.6, 4.32; 21 CFR 211.22(c)–(d), 211.100(a); ICH Q7 6.10–6.11; WHO TRS 986 Annex 2 15.2–15.5; GDP 4.2 |
| DC-02 | Good documentation practice | T | all | EU GMP 4.8–4.9; 21 CFR 211.100(b); ICH Q7 2.15, 6.14; MHRA DI 3.10 (ALCOA+); WHO TRS 1033 Annex 4 §10 |
| DC-03 | Record retention, archiving and destruction | G | all | EU GMP 4.10–4.12; 21 CFR 211.180; ICH Q7 6.12–6.13; GDP 4.2 (at least five years); Annex 11 §17 |
| DC-04 | Control of blank forms and templates | T | all | FDA DI Q&A (2018) Q6; MHRA DI 6.7; PIC/S PI 041-1 8.1–8.4 |
| DC-05 | Logbooks | T | M, L | EU GMP 4.31 |
| DC-06 | Master batch record and specification control | W | M, A | EU GMP Ch.4 (specification and instruction sections) †; 21 CFR 211.186 |
| **EV** | **Events, investigations and improvement** | | | |
| EV-01 | Deviation management | C | all | EU GMP 1.4(xiv), 1.8(vii), 5.15; 21 CFR 211.100(b), 211.192; ICH Q7 2.16; Annex 16 §3; GDP 1.2(v) |
| EV-02 | Investigation and root cause analysis (built inside EV-01) | C | all | EU GMP 1.4(xiv), 8.16–8.17; ICH Q10 3.2.2 |
| EV-03 | Corrective and preventive action (CAPA) | C | all | ICH Q10 3.2.2; EU GMP 1.4(xiv), 8.18; GDP 1.2(vi); FDA Quality Systems guidance (2006) III.D |
| EV-04 | Change control | W | all | EU GMP 1.4(xii)–(xiii); Annex 15 11.1–11.7; ICH Q10 3.2.3; ICH Q7 13.10–13.17; 21 CFR 211.100(a); GDP 1.2; Annex 11 §10 |
| EV-05 | Out-of-specification and out-of-trend investigation | C | M, L, A | EU GMP 6.7(iv), 6.9, 6.35; 21 CFR 211.192; FDA OOS guidance (Rev. 1, 2022) |
| EV-06 | Complaints | C | all | EU GMP 8.5–8.9; 21 CFR 211.198; ICH Q7 15.10–15.12; GDP 2.2(v) |
| EV-07 | Quality defects and recall, including mock recall | C | M, I, V (MAH), D | EU GMP 8.10–8.31 (8.30 periodic evaluation); 21 CFR Part 7 Subpart C; ICH Q7 15.13–15.15; GDP 2.2(iv) |
| EV-08 | Regulatory reporting of quality events (a sub-procedure) | C | MAH or applicant, M | 21 CFR 314.81(b)(1), 600.14; EU GMP 8.15, 5.71 |
| EV-09 | Returned goods | S | M, D | 21 CFR 211.204; GDP 2.2(x)–(xi) |
| EV-10 | Suspected falsified products | C | D, M, I | EU GDP Ch.6 †; Directive 2011/62/EU † |
| EV-11 | Temperature excursions in storage and transport | C | D, V, I | EU GDP Ch.9 † |
| EV-12 | Data integrity incidents | C | all | PIC/S PI 041-1 §5; WHO TRS 1033 Annex 4 4.10 |
| **AU** | **Audits and external oversight** | | | |
| AU-01 | Self-inspection (internal audit) | P | all | EU GMP 1.4(xvii), 9.1–9.3; ICH Q7 2.40–2.41; GDP 2.2(viii); FDA Quality Systems guidance IV.D.2 |
| AU-02 | Supplier qualification and monitoring, including supplier audits | L | M, V, I, A | EU GMP 5.27–5.29, 5.45, 4.29; ICH Q7 2.22; GDP 2.2(vi); Annex 11 §3 |
| AU-03 | Outsourced activities and quality (technical) agreements | W | all | EU GMP Ch.7 (Principle, 7.1, 7.5, 7.7–7.8, 7.14–7.17); FDA quality agreements guidance (2016); GDP 1.3 |
| AU-04 | Hosting client audits and regulatory inspections (one pack with QS-07) | C | all | ICH Q7 2.18 (notifying management of inspections); the rest is practice |
| **PE** | **Personnel** | | | |
| PE-01 | Training and qualification, including training effectiveness | P | all | EU GMP 1.8(v), 2.10–2.14 (2.11: effectiveness "periodically assessed"); 21 CFR 211.25(a); GDP 2.2(iii); Annex 11 §2 |
| PE-02 | Organisation, job descriptions, deputies, delegation, signature lists | G | all | EU GMP 2.2–2.3, 4.29 (signature lists); GDP 2.2 (delegate duties, not responsibilities) |
| PE-03 | Hygiene, gowning and health | T | M, L | EU GMP Ch.2 hygiene section †; Annex 1 (gowning) †; 21 CFR 211.28 |
| PE-04 | Use of consultants | G | M | EU GMP 2.23 |
| **RL** | **Release** | | | |
| RL-01 | Batch record review and disposition | S | M, A | 21 CFR 211.192; ICH Q7 2.22 |
| RL-02 | QP certification and batch release | S | M, I (EU, GB) | Annex 16 (including §3 unexpected deviations and §4 release) |
| RL-03 | Release and import certification of investigational products | S | I, V | Annex 13 (GB) or Regulation (EU) 2017/1569 (EU, NI); MHRA IMP import guidance (corpus) |
| **FE** | **Facilities, equipment and computerised systems** | | | |
| FE-01 | Validation master plan, qualification and requalification | L | M, L | Annex 15 1.4–1.5, 4.1–4.2 |
| FE-02 | Calibration | P | M, L | EU GMP 4.29; 21 CFR 211.68(a), 211.160(b) |
| FE-03 | Preventive maintenance | P | M, L | EU GMP 4.29; 21 CFR 211.67 |
| FE-04 | Equipment cleaning and cleaning validation | T, L | M | 21 CFR 211.67(b); Annex 15 cleaning validation section † |
| FE-05 | Premises cleaning, sanitation and pest control | T, P | M, D, L | 21 CFR 211.56(b); EU GMP 4.29 |
| FE-06 | Environmental monitoring | P | M (sterile) | Annex 1 †; EU GMP 4.29; 21 CFR 211.42(c)(10)(iv) (aseptic areas) |
| FE-07 | Contamination control strategy | G | M (sterile) | Annex 1 2.3–2.6 |
| FE-08 | Computerised systems: validation, access, audit-trail review, backup and restore, periodic evaluation, incidents, continuity, archiving | L, P | all with GxP systems | Annex 11 §§1–17; 21 CFR Part 11; 21 CFR 211.68(b); FDA DI Q&A Q7–Q8 |
| **MA** | **Materials** | | | |
| MA-01 | Receipt, quarantine, sampling and release of starting and packaging materials | S | M, A | EU GMP Ch.4 and Ch.5 †; 21 CFR 211.80 ff.; ICH Q7 2.17 |
| MA-02 | Storage, stock rotation and status labelling | T | M, D | 21 CFR 211.142 |
| MA-03 | Dispensing | T | M | EU GMP Ch.5 † |
| MA-04 | Rejected material and destruction | S | M, D | GDP 2.2(x) |
| **PR** | **Production and process control** | | | |
| PR-01 | Batch record execution, line clearance, in-process controls, yields | T | M | 21 CFR 211.100–211.115; EU GMP Ch.5 † |
| PR-02 | Process validation and ongoing process verification | L | M | Annex 15 §5 (5.30) |
| PR-03 | Cross-contamination control based on toxicological evaluation | G | M (shared facilities) | EU GMP 5.18–5.22 |
| PR-04 | Aseptic process simulation and sterile operations | L, P | M (sterile) | Annex 1 †; 21 CFR 211.113(b) |
| PR-05 | Reprocessing | C | M | 21 CFR 211.115 |
| PR-06 | Telling the MAH about supply constraints | C | M (contract manufacturer) | EU GMP 5.71 |
| **PK** | **Packaging and labelling** | | | |
| PK-01 | Label issuance, reconciliation and line clearance | T | M | 21 CFR 211.122–211.130 |
| PK-02 | Artwork change | W | M, V (MAH) | Usually run through change control (P) |
| PK-03 | Safety features and serialisation (EU, NI) | T | M, I, D | Delegated Regulation (EU) 2016/161 † |
| **LB** | **Laboratory** | | | |
| LB-01 | Sampling, testing and data review | T | L | EU GMP 6.11, 6.16; 21 CFR 211.160 |
| LB-02 | Analytical method validation, verification and transfer | L | L | EU GMP 6.15; ICH Q2(R2) and Q14 (EU effective 14 June 2024) |
| LB-03 | Laboratory instrument qualification and calibration | P | L | 21 CFR 211.160(b); EU GMP 6.7 |
| LB-04 | Stability programme | P | M, A, L | 21 CFR 211.166; EU GMP 6.26–6.36; ICH Q1 (consolidated revision pending, §11.3) |
| LB-05 | Reference and retention samples | P | M, I | 21 CFR 211.170; EU GMP Annex 19 (revised; EU in force 24 September 2026) |
| **DS** | **Storage and distribution (GDP)** | | | |
| DS-01 | Responsible Person duties; qualifying suppliers and customers | G | D | GDP 2.2 |
| DS-02 | Transport and temperature control | T, C | D, V | GDP Ch.9 † |
| DS-03 | GDP self-inspection (built inside the self-inspection pack, AU-01) | P | D | GDP 2.2(viii); GDP Ch.8 |
| **CT** | **Clinical supply interface** | | | |
| CT-01 | Investigational product labelling, release, shipping, returns, destruction | S | V, I | Annex 13 (GB) or Regulation (EU) 2017/1569 |
| CT-02 | Emergency unblinding and recall of investigational products | C | V | Annex 13 (GB) † |
| CT-03 | Sponsor oversight of GMP vendors | L | V | ICH E6(R3) (EU effective 23 July 2025); EU GMP Ch.7 |

Summary of the taxonomy: 13 areas and 69 SOP types, built as 66 packs: investigation (EV-02) is part of the deviation pack, GDP self-inspection (DS-03) is part of the self-inspection pack, and QS-07 and AU-04 share one pack (decision 13). Each type has one primary archetype; five (FE-04, FE-05, FE-08, PR-04, DS-02) combine two in one document. The first build waves should come from QS, DC, EV, AU and PE (§22). Every organisation type needs them, they are the most patterned, and they matter most for the consultancy's typical engagements: remediation after an inspection, QMS builds for virtual companies, and import and QP certification.

---

## 5. Procedure archetypes, comparison and patterns (deliverable 2)

### 5.1 Seven archetypes

| Code | Archetype | Shape of the procedure | Trigger | How many decisions | Typical lanes | Examples |
|---|---|---|---|---|---|---|
| **C** | Case (an unplanned event) | detect → record → contain → classify → investigate → assess impact → act (CAPA) → approve → close → check effectiveness → trend | An event is discovered | High: classification, depth of investigation, batch impact, who must be told | Initiator, area manager, QA, investigator or SME, QP or management, external party | Deviation, OOS, complaint, quality defect and recall, data integrity incident, temperature excursion, supplier nonconformance |
| **W** | Change and approval workflow (planned) | propose → assess impact (functions in parallel) → decide → plan → implement → verify → review effectiveness → close, with rework loops | A proposal | Medium: category, regulatory filing, approval route | Originator or owner, affected functions, QA, change board, regulatory affairs, MAH | Change control, document control, artwork change, quality agreements |
| **P** | Periodic programme | plan a risk-based schedule → prepare → execute → record → evaluate → report → follow up → feed management review | The calendar | Low to medium: grading of findings, out-of-limit results | Programme owner, executor, QA, management | Self-inspection, management review, product quality review, calibration, maintenance, environmental monitoring, stability, supplier re-evaluation, periodic review of computerised systems, mock recall |
| **L** | Lifecycle (qualification and validation) | plan → specify → assess risk → approve protocol → execute → handle deviations → report → approve and release for use → maintain (change control, requalification) → retire | A project or new item | Medium: gates and acceptance criteria | Owner, validation, SME, QA | Equipment qualification, computerised system validation, process, cleaning and method validation, supplier qualification |
| **S** | Status flow | states with authorised transitions (quarantine → released or rejected; certified; returned; destroyed) | Material or a batch moves | Low: a rule per transition | Warehouse, QC, QA or QP, RP | Receipt and release, batch disposition, QP certification, returns, destruction |
| **T** | Task instruction | prerequisites → safety → numbered steps → checks (second person) → record → stop and report anything unexpected | A routine task | Very low | Operator, verifier | Good documentation practice, line clearance, gowning, cleaning, dispensing, logbooks |
| **G** | Governance | statements of responsibility, authority and rules, with little sequence | — | Low | — | Organisation and job descriptions, risk management framework, data governance, retention |

The archetype decides four things in the engine:

- which extra sections the SOP gets (§6.4);
- which question modules apply (§7.3);
- which procedure fragments the skeleton is built from (§17.4);
- which diagram is drawn: a swimlane flow for C, W, P, L and T; a state view for S, later; none for G, which gets a responsibilities table instead.

### 5.2 Comparison of ten SOP types

Variance is how much the content differs between two clients (A1). Citations as in §4.

| SOP | Arch. | Key decisions inside the procedure | Hard regulatory points | External parties | Who sets the deadlines | Main outbound dependencies | Variance |
|---|---|---|---|---|---|---|---|
| Deviation | C | Classification; depth of investigation; batches affected; CAPA needed; QP, MAH or authority to be told | Root cause and human-error justification (EU 1.4(xiv)); extend to other batches and keep a written record (211.192); critical deviations investigated (Q7 2.16); QP awareness (Annex 16 §3); deviation approved in writing (EU 5.15) | QP, contract giver, FDA or competent authority | Client (C), except the regulatory reporting clocks (R) | CAPA, change control, batch disposition, trending, product quality review | High |
| CAPA | C | CAPA needed; plan approval; effectiveness check; extension | Sources and risk-proportionate investigation (Q10 3.2.2); effectiveness monitored (EU 1.4(xiv), 8.18) | — | Client | Change control, training, document control | Medium |
| Change control | W | Category; affected areas; regulatory filing needed; approvers; conditions before implementation; effectiveness | Prior approval and post-implementation evaluation (EU 1.4(xii)–(xiii), Annex 15 11.5–11.7); filing assessment (Q10 3.2.3(b)); quality unit approval (Q7 13.12; 211.100(a)); notify customers of API changes (Q7 13.17) | MAH or contract giver, authorities | Client | Validation, regulatory affairs, document control, training, suppliers | High |
| Document control | W | Document type; reviewers; training before effective date; periodic review | Approved, signed, dated, identified, effective date (EU 4.3); regular review (EU 4.5; WHO 15.5); superseded versions controlled (WHO 15.5; Q7 6.11; GDP 4.2); inventory (EU 4.32) | — | Client (review interval) | Training, change control, every SOP | Medium: conventions |
| Complaints | C | Quality defect? Adverse event (to pharmacovigilance)? Falsified product? Investigation? Recall? Reply to the complainant | Written procedure (EU 8.5; 211.198(a)); quality unit review and decision on investigation; check whether the complaint is a reportable adverse drug experience (211.198(a)); report quality defects that may cause recall or supply restriction (EU 8.15) | Complainant, MAH, pharmacovigilance, authorities | Client, plus regulatory clocks (R) | Deviation, recall, pharmacovigilance, CAPA, trending | Medium |
| Recall | C | Recall or not; class; depth; who is told; effectiveness checks; termination | EU 8.20–8.31 (8.26 tell the authorities before a recall; 8.30 test the arrangements periodically, in and out of hours); US 7.42 strategy (depth, public warning, effectiveness check levels A–E), 7.46, 7.53, 7.55 | Authorities, distributors, customers | Mostly regulators (R) and client | Complaints, distribution records, QP, mock recall | Medium |
| OOS | C | Assignable laboratory error? Phase II needed? Batch impact; Field Alert Report | FDA OOS guidance: Phase I laboratory, Phase II full-scale; 211.192; EU 6.7(iv), 6.9, 6.35; FAR within 3 working days for NDA and ANDA products (314.81(b)(1); OOS guidance V.C) | FDA, authorities | Practice (P) and regulators (R) | Deviation, CAPA, stability | Medium to low: the method structure is fairly standard |
| Self-inspection | P | Scope coverage; auditor independence; grading of findings; follow-up | Pre-arranged programme covering named areas, independent and detailed, recorded with follow-up (EU 9.1–9.3); approved schedule (Q7 2.40) | — | Client (frequency) | CAPA, management review | Medium |
| Training | P | Curriculum; method; effectiveness check; retraining triggers | Initial and continuing training, effectiveness periodically assessed, records kept (EU 2.11); training in operations and CGMP (211.25(a)) | — | Client | Document control, every SOP | Medium |
| Supplier qualification | L | Supplier category and risk; audit needed; quality agreement; approval; re-evaluation | Documented selection, qualification and approval, supervision proportionate to risk (EU 5.27); quality agreement or specification (5.28); active substance supply chain traceability (5.29); quality unit approves contract manufacturers (Q7 2.22) | Suppliers | Client (risk categories) | Change control, complaints, material release | High |

### 5.3 Reusable patterns

Each pattern below is something the engine can encode once and reuse. The evidence column cites verified text. "Applies to" names archetypes or SOP types; "Exceptions" are known cases where the pattern does not hold.

| ID | Pattern | Evidence | Applies to | Exceptions and limits | Class | Confidence |
|---|---|---|---|---|---|---|
| PT-01 | **Controlled-document envelope.** Every SOP has a unique identifier, version, defined effective date and approval by authorised people (signed and dated), is reviewed regularly, and superseded versions are kept out of use | EU GMP 4.3, 4.5; WHO 15.3–15.5; ICH Q7 6.10–6.11; GDP 4.2; PIC/S PI 041-1 8.4. Unique identification and effective date are explicit only in the EU text | Every SOP | An electronic document system often holds the metadata (effective date, signatures) outside the document body, so the engine must render the envelope from the client's conventions | U | High |
| PT-02 | **Standard section core** (Purpose, Scope, Responsibilities, Definitions, Procedure, References, Revision history) | Public survey (§6.2): every one of these functions appears in 14 or 15 of 15 public SOPs. No regulator prescribes headings. WHO 15.4 asks for "title, nature and purpose" | Every SOP | Client templates differ in order and naming (e.g. "Policy", "Applicability", "Who should use this SOP") | P | High that the core is common; it is not a requirement |
| PT-03 | **Instructional, unambiguous, site-specific wording** | EU GMP 4.4 ("imperative mandatory style"), 1.8(iv) ("instructional form in clear and unambiguous language, specifically applicable to the facilities provided"); WHO 15.4 | Procedure sections | The imperative style is required only in EU text. "Should" copied from guidance must become an instruction in the SOP | R (EU), P (elsewhere) | High |
| PT-04 | **Case lifecycle:** record → contain → classify → investigate in proportion to risk → assess impact → CAPA → approve → close → check effectiveness → trend | EU GMP 1.4(xiv), 1.8(vii), 8.16–8.19; 21 CFR 211.192; ICH Q7 2.16; ICH Q10 3.2.2 | Archetype C | OOS has a fixed two-phase structure (FDA OOS guidance). Complaints add an outside reply and a check for adverse events. Recall adds authorities and the distribution chain. Low-risk events may skip formal root cause analysis | U | High for the steps; Medium for their exact order (containment can come before recording) |
| PT-05 | **Classification drives the branches:** the class sets depth of investigation, approval level, deadlines and notifications | ICH Q9(R1) 5.1 (formality is a continuum, set by uncertainty, importance and complexity); ICH Q10 3.2.2 ("level of effort, formality, and documentation … commensurate with the level of risk"); ICH Q7 2.16 singles out critical deviations; ICH Q7 13.13 (changes may be classified, e.g. minor or major) | C, W | **No regulation prescribes the number of classes or their criteria.** The scheme is the client's policy | U (proportionality); C (the scheme) | High; Low for any particular scheme |
| PT-06 | **Internal deadlines are client policy; regulatory reporting clocks are not** | 21 CFR 211 and EU GMP Part I set no internal closure deadline in any clause we read. Hard clocks exist only for regulatory reports: FAR 3 working days (314.81(b)(1)); BPDR within 45 calendar days (600.14); EU "in a timely manner" (8.15) | C, W | Clients' quality agreements may impose contractual clocks (R through contract, C in value) | C; R for reporting | High |
| PT-07 | **Planned change: approve before, evaluate after** | EU GMP 1.4(xii)–(xiii); Annex 15 11.2, 11.4–11.7; ICH Q10 3.2.3; ICH Q7 13.10–13.17; GDP 1.2 | W; also document revisions and computerised systems (Annex 11 §10) | Emergency or temporary changes and "like-for-like" replacements are handled differently by different clients. Regulators do not settle them (SME question C7) | U | High |
| PT-08 | **Check whether the regulatory filing changes** | ICH Q10 3.2.3(b); EU GMP 1.4(xii); Annex 15 11.3; ICH Q12 (established conditions are legally binding and changes need a submission) | Change control (W) | A contract manufacturer does not file; it tells the MAH (EU GMP 7.14 communication processes; Q7 13.17) | U (the assessment); R (filing routes per region) | High |
| PT-09 | **Independent quality approval** | 21 CFR 211.22(c)–(d), 211.100(a); ICH Q7 2.13, 2.21–2.22 (main responsibilities "should not be delegated"); EU GMP 2.9 (heads of Production, QC and QA share "the authorisation of written procedures and other documents") | Approval of every SOP; decisions inside C and W procedures | The EU text spreads authorisation over the heads of departments; the US text names the quality control unit. Small companies combine roles (§9.3) | U, with regional detail | High |
| PT-10 | **Training before use** | EU GMP 1.8(v) ("operators are trained"), 2.10–2.11; 21 CFR 211.25(a); GDP 2.2(iii) | Every SOP | "Effective only after the training window" is practice. The rules require trained staff, not a particular mechanism | U (training); P (mechanism) | High; Medium for the mechanism |
| PT-11 | **Periodic programme at a risk-based frequency** | EU GMP 9.1 (pre-arranged programme), 1.10 (product quality review "normally … annually"); 21 CFR 211.180(e) ("at least annually"); ICH Q7 2.40, 2.50; Annex 15 4.1–4.2 (justified requalification periods); Annex 11 §11 | Archetype P | Frequencies are regulated only for the product quality review. Everything else is client policy justified by risk | U (programme); R (product quality review); C (frequencies) | High |
| PT-12 | **Stage gates with documents approved before and after** | Annex 15 (validation master plan 1.4–1.5; protocols and reports) †; ICH Q7 2.22 (quality unit reviews and approves validation protocols and reports) | Archetype L | Computerised systems follow GAMP-style lifecycles (industry guidance, paywalled), and FDA's Computer Software Assurance guidance (final, February 2026) is for devices | U | High |
| PT-13 | **Timely escalation to management** | ICH Q7 2.18; ICH Q10 2.5(c); EU GMP 8.1 (QP made aware "in a timely manner") | C | The thresholds are client policy | U (principle); C (thresholds) | High |
| PT-14 | **External notification is conditional and depends on the regime** | 314.81(b)(1); 600.14; Part 7 (7.46 tell FDA immediately of a firm-initiated recall); EU GMP 8.15, 8.26, 5.71; Q7 15.15; contract terms (EU GMP 7.14) | C, W | Applies only when the client holds the application or licence, or is the contract acceptor. The engine must know the client's role for each product and market | R | High that the duties exist; details need regime-by-regime care |
| PT-15 | **Records and retention defined in each SOP** | EU GMP 4.10–4.12 (batch records: one year after expiry or five years after QP certification, whichever is longer); 21 CFR 211.180 (at least one year after expiry); ICH Q7 6.12–6.13; GDP 4.2 (at least five years) | Every SOP that creates records | Clients often keep records longer than the minimum | R (minimums); C (actual periods) | High |
| PT-16 | **Cross-SOP triggers** (CAPA from deviations, complaints, recalls, audits, inspections and trends; product quality review and management review take data from all of them) | ICH Q10 3.2.2 (CAPA sources), 3.2.4 and 4.1 (review inputs); EU GMP 1.10 (review topics) | C, W, P | Boundaries vary (e.g. some clients put OOS inside the deviation SOP) | U | High |
| PT-17 | **Roles split into doer, owner, reviewer and approver, with segregation** | Partly regulatory (PT-09). "Author is not the approver" is practice | Every SOP | Small companies; roles combined (§9.3) | P, with R parts | Medium |
| PT-18 | **Record at the time, attributable, correctable without obscuring** | 21 CFR 211.100(b) ("documented at the time of performance"); ICH Q7 2.15, 6.14; EU GMP 4.8–4.9; MHRA DI 3.10 (ALCOA+) | T, and every step that creates a record | — | U | High |
| PT-19 | **Human error is not accepted without justification** | EU GMP 1.4(xiv), 8.17 ("formally justified") | Investigations (C) | Elsewhere it is not stated in the text but is widely expected (P) | R (EU); P (elsewhere) | High (EU) |
| PT-20 | **A flowchart is optional and keyed to the step numbers** | Public survey: 6 of 15 SOPs have a flowchart. The most structured ones (EMA) number the boxes to match the steps and show the role in a step table. **None used role swimlanes** | Archetypes C, W, P, L, T | Swimlanes are common in process modelling (BPMN lanes), but we did not observe them in public SOPs | P | Medium |

Two patterns change the design:

- **PT-05 and PT-06.** Classification schemes and deadlines are client policy. The engine therefore asks for them once at suite level (§7.2, layer L5) and offers defaults labelled "industry practice, confirm" (§14, principle 3).
- **PT-20.** The same procedure model renders as a swimlane diagram, as an EMA-style numbered flowchart with the role on each box, or as a Step | Action | Responsibility table. The client or consultant picks the style (§18).

---

## 6. What every SOP contains: the common document schema (deliverable 3)

### 6.1 The regulatory envelope

This is what the texts require of a procedure as a document, whatever it is about. Every row is a verified citation. The last column is how the engine meets it.

| Requirement | Sources | Class | How the engine meets it |
|---|---|---|---|
| Approved, signed and dated by appropriate, authorised people | EU GMP 4.3; WHO 15.3; GDP 4.2 (procedures approved by the Responsible Person); 21 CFR 211.100(a) and 211.22(c) (quality control unit approval for production and process control procedures and for procedures affecting identity, strength, quality and purity); ICH Q7 2.21–2.22 | U | An approval block built from the role mapping. The engine produces a *draft*: the client's authorised people approve it in the client's own system (A3) |
| Unambiguous content, uniquely identifiable, defined effective date | EU GMP 4.3; WHO 15.4 ("title, nature and purpose should be clearly stated") | U for unambiguous; R (EU) for identifier and effective date | Control-block fields: document number from the client's numbering scheme; effective date left for the client's system |
| Orderly, easy to check, imperative mandatory style | EU GMP 4.4; 1.8(iv) | R (EU); P elsewhere | Procedure text generated in the imperative from node templates (§17.5); style check T-03 (§20.1) |
| Regular review and kept up to date | EU GMP 4.5; WHO 15.5 | U | A review date from the client's interval (C: public SOPs use 2, 3 or 5 years) |
| Superseded versions kept out of use; revision history | WHO 15.5; ICH Q7 6.11 ("maintenance of revision histories"); GDP 4.2 ("version control should be applied to procedures"); PIC/S PI 041-1 8.4 (unique identifier including version). *Not* in EU GMP 4.5 (2011); it appears in draft Chapter 4 4.54 | U | A revision-history section; supersedes field |
| Not handwritten; space for data entry where needed | EU GMP 4.6 | R (EU) | Generated documents; form fields for data entry |
| Inventory of documents | EU GMP 4.32 | R (EU) | The client's SOP index (input L8) doubles as the reference list for cross-references |
| Staff trained on the procedure | EU GMP 1.8(v), 2.10–2.11; 21 CFR 211.25(a) | U | A training section and a training-before-use step (PT-10) |
| Electronic signatures show the printed name, date and time, and meaning, and are linked to the record | 21 CFR 11.50, 11.70; Annex 11 §14; ICH Q7 6.18 | R where electronic | Already implemented for drafts (`app/review.py` manifestation), but that covers the *consultancy's* internal approval only |

### 6.2 The structure SOPs actually have: public evidence

We examined 15 SOPs published by public bodies:

- three from the EMA;
- one from FDA CBER and one from FDA CDER;
- the WHO effective-vaccine-management model SOP, with its writing guide;
- four from NHS bodies and universities;
- five quality-system procedures from one US clinical quality programme: deviations, CAPA, document control, procedure development and procedure management.

Those five share one template, so they are not independent samples. Industry manufacturing SOPs are rarely public, which limits the evidence (A7). URLs are in Appendix A.

| Section (its function, under any heading) | Present in | Notes |
|---|---|---|
| Purpose or objective | 14 of 15 | WHO's writing guide asks for "Policy statement… Objective… Responsibility… Associated materials and equipment… Procedure… Distribution" |
| Scope | 14 of 15 | Sometimes merged with purpose or responsibilities; NHS uses "Applicability" or "Who should use this SOP" |
| Responsibilities | 15 of 15 (13 as a heading) | **No RACI tables.** Either a narrative list or a Responsibility column in a Step / Action / Responsibility table (EMA) |
| Definitions and abbreviations | 14 of 15 | |
| Procedure | 15 of 15 | Numbered clauses (decimal), or a numbered step table |
| References or related documents | 15 of 15 | |
| Revision or change history | 15 of 15 | Table (12) or "changes since last revision" text (3) |
| Attachments, forms or annexes | 14 of 15 | |
| Records | 6 of 15 | |
| Flowchart | 6 of 15 | Numbered boxes matching the step numbers (EMA), phase bands, or linear chains. **No role swimlanes** |
| Materials and equipment; safety | 6 and 5 of 15 | Mostly one template, mostly "N/A" |
| Training (as a heading) | 1 of 15 | |

Further findings from the survey:

- **No regulator prescribes headings.** EU Chapter 4, 21 CFR 211 and WHO TRS 986 Annex 2 were checked for this specifically.
- **ISO 10013:2021**, the guidance on documented information, lists in its public table of contents "Identification and description" (5.1.4) and an informative Annex A, "Examples of documented information structures". The text itself is paywalled. The standard no longer prescribes a fixed document hierarchy.
- **A client's own SOP-on-SOPs can prescribe a template.** One programme in the sample mandates eleven headings and says "Do not delete any section headings… Write NA". So a client's document-control SOP is, in effect, the specification for its SOP format, and the engine must take it as input (layer L3, §7.2).
- **Review intervals in the sample range from 2 to 5 years**, so the interval is a client parameter.

### 6.3 Universal sections

The universal sections are below. A client's presentation profile (§6.5) can rename or reorder them without changing their content.

| # | Section | Content comes from | Required? | Class |
|---|---|---|---|---|
| 0 | Control block: title, number, version, effective date (left blank for the client's system), review date, supersedes, owner, applicability (sites), page x of y, DRAFT watermark, approval block (role, name, signature, date, meaning) | Profile (L1–L3), numbering rule | Always | U (approval, identity), R (EU effective date), P (layout) |
| 1 | Purpose | Clause library and profile | Always | P (WHO 15.4: purpose stated) |
| 2 | Scope: what is included and excluded; applicability; boundaries to other SOPs | Clause library, profile, dependency map (§10) | Always | P |
| 3 | Responsibilities | **Generated** from the lanes of the procedure model and the client's role mapping: each role is listed with the steps it is responsible for | Always | U (responsibilities must be clear: EU GMP 2.3; GDP 2.2), P (form) |
| 4 | Definitions and abbreviations | **Generated** from glossary terms actually used in the text, each with its source | When terms are used | P |
| 5 | Procedure | **Generated** from the procedure model (§17); phases become sub-headings; rendered as numbered clauses or as a Step / Action / Responsibility table | Always | U (instructions), P (form) |
| 6 | Records and forms | **Generated** from records named at procedure steps, plus retention periods from the profile | When records exist | R (retention minimums), C |
| 7 | References | **Generated**: regulations from requirement mappings (filtered to in-force texts and the client's jurisdictions) and related SOPs resolved against the client's index | Always | P |
| 8 | Training | Clause library and profile | Configurable | P (requirement to train: U) |
| 9 | Revision history | Version data | Always | U (WHO 15.5; Q7 6.11; GDP 4.2) |
| App. | Flowchart; classification tables; deadline tables; forms | Procedure model and policy answers | Per archetype | P |

### 6.4 Sections added by archetype

| Archetype | Extra sections |
|---|---|
| C Case | Classification criteria (table) · Deadlines (table) · Notification and escalation matrix · Investigation tools · Trending and reporting |
| W Workflow | Categories and their criteria · Impact assessment checklist · Approval matrix · Regulatory assessment · Implementation and effectiveness review |
| P Periodic | Programme and frequency · Coverage plan · Grading of findings or results · Reporting and follow-up |
| L Lifecycle | Stages and their deliverables · Acceptance criteria · Requalification and periodic review |
| S Status | Status definitions and labels · Transition authority table · How status is held in the system of record |
| T Task | Materials and equipment · Safety precautions · Step table with checks · What to do if something goes wrong |
| G Governance | Policy statements · Authority and delegation · Organisation chart reference |

### 6.5 How the schema extends

Each section in a pack is declared once and is extended in three layers:

1. **The universal core** (§6.3).
2. **The archetype layer**, which adds sections (§6.4).
3. **The SOP-type layer**, which adds, removes (with a stated reason) or specialises sections.

A client **presentation profile** maps the result onto the client's template: heading names and order, numbering style, header and footer fields, procedure style (clauses or step table), and diagram style. Content and presentation stay separate, so one pack serves every client.

```yaml
# drafting/sop/types/deviation/sop.yaml  (sketch)
id: EV-01
title: Deviation management
archetype: C
version: 0.1.0
status: sme_review            # authored → sme_review → approved → retired
applies_when: {all: []}        # every organisation type (§8, D-02)
sections:
  - use: core.purpose
    clauses: [dev.purpose.v1]
  - use: core.scope
    clauses: [dev.scope.v1, dev.scope.boundaries.v1]
  - use: archetype.C.classification      # table built from policy.deviation.classes
  - use: core.procedure
    procedure: procedure.json            # §17
  - use: archetype.C.deadlines
  - id: dev.batch_disposition             # SOP-type layer: an extra section
    title: Batches affected by a deviation
    when: {exists: profile.releases_batches}
    clauses: [dev.disposition.v1, dev.disposition.qp.v1]
questions: [L5.classification, L5.deadlines, dev.module]   # §7
requirements: [EU-GMP-1.4.xiv, US-CFR-211.192, ICH-Q7-2.16, EU-GMP-ANX16-3, ...]
depends_on: {requires: [DC-01, PE-01], triggers: [EV-03, EV-04], feeds: [QS-02, QS-04]}
```

---

## 7. Inputs and questionnaire patterns (deliverables 4 and 5)

### 7.1 Four kinds of input

The SOW engine already separates where values come from. For SOPs the same idea needs four kinds, because they are checked and owned differently:

| Kind | Example | Who owns it | How it is checked | Source tag |
|---|---|---|---|---|
| **Fact** | Legal name, sites, products, systems in use | The client confirms it once | Format checks; confirmed in every document, like the register today | `register`, `profile`, `entered` |
| **Policy decision** | Classification criteria, deadlines, who approves | The client decides; the consultant advises | **Never silently defaulted.** A default may be offered, labelled with its class (usually P), and must be confirmed explicitly | `policy` |
| **Derived value** | Which references apply; the review date; the document number | Rules | Recomputed on every evaluation (as `calculated` today) | `rule` |
| **Narrative** | How the site actually performs a step | Client, through the consultant | Extracted from notes or documents and checked against their words (as `brief_supports` today), or written by a person | `extracted`, `generated`, `entered` |

### 7.2 Input layers: ask once, reuse everywhere

| Layer | Contents | Asked | Reused by |
|---|---|---|---|
| L1 Organisation profile | Legal entity; sites; organisation types (M/V/I/L/D/A); licences held (manufacturing or import authorisation, wholesale authorisation, FDA registration); markets; for each product: dosage form, sterile or not, biologic, ATMP, IMP, application type and holder | Once per client | Every SOP |
| L2 Roles | Which canonical roles exist (§9); job titles; combined roles; deputies | Once per client | Every SOP |
| L3 Document conventions | Client template (often defined by the client's own SOP-on-SOPs, §6.2); numbering; versioning; signature mode (wet ink, electronic, hybrid); document system; language and spelling; review interval; training method | Once per client | Every SOP |
| L4 Systems | Quality event system modules, ERP, LIMS, MES, paper forms | Once per client | Steps that name a system of record |
| L5 Shared policies | Classification schemes; standard deadlines; escalation ladder; notification matrix; working-day calendar | Once per client, at suite level | Every case and workflow SOP. **This is what keeps a suite consistent** |
| L6 SOP module | Questions specific to one SOP type (§7.4) | Per SOP | That SOP |
| L7 Procedure parameters | Step owners that differ from the defaults; forms; system for each step | Per SOP | That SOP |
| L8 Existing documents | The client's SOP index (codes and titles), the current version of an SOP being revised | Once, then kept up to date | Cross-references; revision mode |

**An SOP asks only the profile questions that can change it.** A profile question is asked in an SOP when the pack's rules, wording, requirements or steps read it, when the engine needs it for the document control block, or when it decides whether or how one of those is asked. "Can change" means some answer would change the SOP, not that the client's current answer does: markets stays in self-inspection for a US-only client, because an EU answer would change it. The rest are not shown; the client's profile keeps their values for the SOPs that use them, and a fact is first asked by the first SOP that needs it. The pack loader works this out from the pack's content, so it follows every edit, and `pack_check` lists the profile questions each pack asks.

L1 to L4 extend the existing client register (`drafting/registers/clients.yaml`). L8 can reuse the existing DMS import in `app/ingest.py`, under the same tenant walls and with the same rule that client documents never leave the client's tenant.

### 7.3 Question definition and reusable question patterns

Every question is data, not code:

```yaml
- id: L5.deviation.deadline.report
  text: How soon after discovery must a deviation be recorded?
  why: Sets the reporting deadline used in step "Record the deviation" (procedure node dev.record)
  type: duration                      # duration | choice | multi | text | number | date | role | table | sop_ref
  units: [hours, working_days, calendar_days]
  default: {value: 1, unit: working_days, class: P,
            note: "Common practice; no regulation sets this. Confirm with the client."}
  required_if: {exists: answers.L5.deviation.classes}
  visible_if: {}
  answered_by: client                 # client | consultant | either
  scope: suite                        # suite (L5) | sop (L6) | profile (L1-L4)
  maps_to: [param:timelines.deviation.report]
```

**Rules for questions:**

- Each answer records who gave it: the client or a PQP consultant (decision 5), with an optional note such as "from the client's email of 3 March". A policy decision recorded from a consultant shows as "proposed by consultant, client to confirm" and is listed for the reviewer.

- A question exists only if something uses it (`maps_to` is checked).
- A default always carries its evidence class.
- A question with `answered_by: client` can be answered by the consultant only with a recorded source, such as "from the client's email of 3 March".

**Question patterns** (reusable shapes; a pack instantiates them):

| ID | Pattern | Captures | Form | Used by |
|---|---|---|---|---|
| QP-01 | Applicability gate | Does X apply to this client? | Yes, no or unknown (unknown blocks generation) | Every decision table (§8) |
| QP-02 | Jurisdiction selector | Markets and the client's role per product and market | Table of product × market × role | D-01, D-04 |
| QP-03 | Role mapper | Canonical role → client title, a person or post, deputy | Table; flags combined roles | Every SOP |
| QP-04 | Classification scheme builder | Classes, names, criteria, examples | Table with labelled defaults | Every C SOP (L5) |
| QP-05 | Routing per class | For each class: depth of investigation, CAPA mandatory?, who approves, who is told, closure deadline | Matrix of class × attribute | C procedures (§8.4) |
| QP-06 | Deadline set | Durations with units and calendar (working or calendar days) | Durations | C, W |
| QP-07 | Notification matrix | Who must be told, of what, by when, how (internal, QP, MAH or contract giver, authority) | Matrix | C, W |
| QP-08 | System of record | Where each record lives (system name, module, or paper form number) | Choice and text | Every SOP |
| QP-09 | Approval matrix | Which role approves which decision, by category | Matrix | W, C |
| QP-10 | Escalation ladder | Overdue or severity thresholds, then to whom | Ordered list | C, W |
| QP-11 | Cross-reference resolver | Map each dependency to the client's SOP code, or "not yet written" | Picker over the client's SOP index | Every SOP (§10) |
| QP-12 | Boundary and exclusion | What is out of scope, and which SOP handles it | Multi-select of SOP types | Scope sections |
| QP-13 | Records and retention | Forms, location, retention period | Table | Every SOP |
| QP-14 | Frequency and schedule | Risk-based frequency per item or area | Table | P |
| QP-15 | Effectiveness check | When required, method, timing, criteria | Rules | CAPA, change control |

### 7.4 SOP-specific inputs (first-wave SOPs in detail)

Abbreviations: Q = question pattern; default class = the evidence class of the offered default ("none" means no default is offered: the client must decide).

**EV-01 Deviation management**

| Input | Why | Q | Default offered (class) | Answered by |
|---|---|---|---|---|
| Events handled by other SOPs (OOS, complaints, changes, temperature excursions, incidents) | Scope boundaries (PT-16) | QP-12 | OOS in a laboratory SOP; complaints separate (P) | Consultant, confirmed by client |
| Definition of "deviation" | Definitions section | — | ICH Q7 glossary: "Departure from an approved instruction or established standard" (U) | Client |
| Are planned deviations allowed? If so, under what controls? | Contested practice (§12) | QP-01 | None. The client decides after SME advice | Client |
| Classification scheme | PT-05 | QP-04 (L5) | Three classes: minor, major, critical (P) | Client |
| Routing per class: depth of investigation, root cause analysis, CAPA, approval level, notifications, closure deadline | PT-05, PT-06 | QP-05 | Shown as labelled practice; no default is applied | Client |
| Deadline to record after discovery | PT-06 | QP-06 (L5) | 1 working day (P) | Client |
| Immediate actions and who decides them | PT-04 | text | Stop if unsafe; segregate affected material (P) | Client |
| Who classifies | PT-09 | QP-09 | QA (P; ICH Q7 2.22 gives the quality unit responsibility for critical deviations) | Client |
| Root cause analysis methods | Investigation section | multi | 5 Whys, Ishikawa, fault tree (P) | Client |
| Impact assessment checklist | 211.192 (other batches and products); Annex 16 §3.1 | table | Other batches, products and sites; validation; stability; registered details; patient safety (P, with U anchor) | Consultant |
| Justification of human error required | EU GMP 1.4(xiv) | fixed | On for EU and GB (R); recommended elsewhere (P) | — |
| Release of batches with an open deviation | Annex 16 §3; 211.192 | QP-01 and text | None. The client and QP decide | Client and QP |
| QP notification (EU or GB, where the client certifies batches) | Annex 16 §3 | QP-07 | Required where there is potential impact on GMP or the marketing authorisation (R) | — |
| Contract giver notification (contract manufacturers) | EU GMP 7.14; quality agreement | QP-07 | From the quality agreement (C) | Client |
| Regulatory reporting route | D-04 | derived | From the product, market and role table (R) | — |
| Extensions: who approves; how many | Overdue control | QP-10 | QA approval with justification (P) | Client |
| Trending: frequency and forum | ICH Q10 3.2.4; EU GMP 1.10(iv) | QP-14 | Quarterly to management review; annually in the product quality review (P, with U anchor) | Client |
| System of record and form IDs | Records section | QP-08 | — | Client |

**EV-03 CAPA.** CAPA sources (default: the ICH Q10 3.2.2 list, U) · plan contents · owners and due dates · extension rules (QP-10) · effectiveness check: when, method, timing, criteria (QP-15; "monitored and assessed" is required by EU GMP 1.4(xiv), the method is C) · how CAPAs are implemented through change control · closure approval · trending.

**EV-04 Change control**

- Change types: permanent, temporary, emergency (C; SME C7).
- Categories and their criteria (QP-04; ICH Q7 13.13 allows classification, e.g. minor or major).
- What is out of scope, such as like-for-like replacement (C).
- Content of a change request.
- Impact areas and their assessors, as a parallel review: quality, validation, regulatory, supply, documents, training, computerised systems, stability, suppliers, customers or MAH (P; Annex 15 11.4).
- Regulatory assessment: who does it, and the filing routes per region (R).
- Approval matrix and change board (QP-09; EU 11.5).
- Conditions before implementation (P).
- First batches evaluated after the change (Q7 13.15, for APIs).
- Effectiveness review: timing and criteria (EU 1.4(xiii), Annex 15 11.7).
- Notification of the MAH, customers or authorities (Q7 13.17; contract; R).
- Closure.

**DC-01 Document control**

- Document types and hierarchy.
- Numbering and versioning.
- Template and style rules: these are the L3 conventions; the imperative style is required in the EU (EU 4.4).
- Roles for each document type: author, reviewers, approver (U approval; C roles).
- Review interval for each type (C).
- Training before the effective date: method and assessment (U training; C method).
- How the effective date is set.
- Distribution and controlled copies.
- Superseded and obsolete documents (U).
- Retention of superseded versions (WHO 15.5; C period).
- Electronic signatures (R where used).
- Translations.
- Control of blank forms (DC-04 dependency).
- Document inventory (EU 4.32).

**Other early SOPs, in short:**

- **EV-06 Complaints:** intake channels and deadline · triage into quality defect, adverse event (to pharmacovigilance; 211.198(a)), suspected falsification, or not a quality matter · investigation and sample requests · reply to the complainant · who does what between MAH and contract manufacturer · reporting (EU 8.15) · trending · when it leads to recall.
- **EV-07 Recall:** who decides · classification (US class I to III, 7.3(m)) · depth (7.42(b)(1)) · notifying authorities before the recall (EU 8.26) · public warning · effectiveness checks (US levels A to E, 7.42(b)(3)) · reconciliation · out-of-hours contacts · mock recall frequency (8.30) · termination (7.55).
- **AU-01 Self-inspection:** coverage of the areas listed in EU 9.1 · risk-based frequency · auditor competence and independence (9.2) · grading of findings · report deadline · follow-up (9.3) · reporting to management (Q7 2.41).
- **PE-01 Training:** needs analysis and curricula · method for each SOP risk level · effectiveness assessment (EU 2.11) · trainer qualification · records · retraining triggers.
- **AU-02 Supplier qualification:** categories and risk · qualification steps per category · approval authority · approved supplier list · monitoring · re-evaluation frequency · change notification · disqualification · active substance traceability (EU 5.29).

---

## 8. Decision logic (deliverable 6)

### 8.1 Three levels of decision

| Level | Question it answers | Who decides | How it is represented |
|---|---|---|---|
| **D-applicability** | Does an SOP, section, clause, requirement or step apply to this client? | **The engine**, by rules over facts | Decision tables (§8.2) |
| **D-content** | Which variant of the wording, or which procedure fragment? | **The engine**, by rules over facts and policy answers | Decision tables plus `when` conditions on clauses and nodes |
| **D-operational** | At execution time, which branch does a real event take? (Is this deviation major?) | **The client's staff**, using the client's criteria | Decision nodes in the procedure model (§17), labelled with the client's rule |

The engine makes the first two kinds of decision, deterministically and reviewably. It only *documents* the third: decision nodes carry the client's criteria and never the engine's judgement. This mirrors the existing pipeline's refusal to make classification, root-cause or CAPA decisions (screening rules S2 to S4).

### 8.2 Decision tables

| ID | Inputs | Decides | Evidence |
|---|---|---|---|
| D-01 Regimes and references | Markets; products; client role per product | Which regulatory texts are cited and which requirements apply | Jurisdiction field on each requirement |
| D-02 Suite builder | Organisation types; activities; products | Which SOP types a client needs (suggestion only) | §4 applicability; the dependency graph (§10) |
| D-03 Sections and clauses | Profile; answers | Which sections and clause variants are included | Pack conditions |
| D-04 Regulatory reporting branches | Product × market × application type × holder | FAR node (US NDA or ANDA applicant; 3 working days, 314.81(b)(1)); BPDR node (US licence holder; within 45 days, 600.14); quality defect report node (EU or GB; EU 8.15); recall notice node (US 7.46; EU 8.26) | Cited |
| D-05 QP branches | EU or GB; the client certifies or imports | QP notification and certification nodes and lane | Annex 16 §3, §4; EU 8.1 |
| D-06 Contract relationships | Client is contract giver and/or contract acceptor | Notify-contract-giver nodes (acceptor); oversight and record-review nodes (giver) | EU 7.5, 7.7–7.8, 7.14; FDA quality agreements guidance; Q7 13.17 |
| D-07 Records medium | Paper, electronic or hybrid | Blank-form control steps (paper); audit-trail review and e-signature clauses (electronic); hybrid controls | FDA DI Q&A Q6–Q8; MHRA DI 6.7; PIC/S PI 041-1 8.x, 9.10; Annex 11; Part 11 |
| D-08 Product and process type | Sterile; ATMP; IMP; API; biologic | Extra references and dependencies (contamination control strategy, Part IV, Annex 13 or Regulation 2017/1569, ICH Q7, BPDR) | Annex 1 2.3–2.6; others as cited |
| D-09 Combined roles | Role mapping | Which segregation rules fail and need a written justification | §9.3 |

### 8.3 Representation

Decision tables are YAML in the pack, with a hit policy borrowed from DMN (the OMG Decision Model and Notation): `first` or `collect`. Each row carries its evidence. Conditions use one small JSON grammar evaluated identically in Python (API) and TypeScript (web preview), with shared test vectors:

- operators: `all`, `any`, `not`, `eq`, `ne`, `in`, `includes`, `exists`, `gt`, `gte`, `lt`, `lte`;
- operands: paths into the profile and answers.

It is backward-compatible with today's `when` forms (a field name, or a map of equalities).

```yaml
id: D-04.regulatory-reporting
hit_policy: collect          # every matching row adds its outputs
for_each: profile.products   # evaluated per product, results merged
rules:
  - when: {all: [{includes: [item.markets, US]}, {eq: [item.application_holder, self]},
                 {in: [item.application_type, [NDA, ANDA]]}]}
    then: {enable_nodes: [report.far], params: {report.far.deadline: "3 working days"}}
    basis: [US-CFR-314.81.b.1]
  - when: {all: [{includes: [item.markets, US]}, {eq: [item.application_holder, self]},
                 {eq: [item.application_type, BLA]}]}
    then: {enable_nodes: [report.bpdr], params: {report.bpdr.deadline: "45 calendar days"}}
    basis: [US-CFR-600.14]
  - when: {any: [{includes: [item.markets, EU]}, {includes: [item.markets, GB]}]}
    then: {enable_nodes: [report.quality_defect]}
    basis: [EU-GMP-8.15]
  - when: {eq: [item.client_role, contract_acceptor]}
    then: {enable_nodes: [notify.contract_giver]}
    basis: [EU-GMP-7.14, contract]
```

The engine fails closed. An unknown fact (QP-01 answered "unknown") blocks generation, rather than being treated as "no". The checker rejects tables whose rows can never fire, or whose `first` rows overlap.

### 8.4 Decisions inside a procedure follow the client's policy

A decision node such as "Classify the deviation" does not hard-code outcomes. Its outcomes come from the client's classification scheme (L5), and the route each class takes comes from the routing matrix (QP-05). For example:

| Client class | Investigation | CAPA | Approval | Told within 1 working day | Closure deadline |
|---|---|---|---|---|---|
| Minor | Simplified | If root cause found | QA officer | — | 30 days |
| Major | Full root cause analysis | Mandatory | QA manager | Head of Quality | 30 days |
| Critical | Full root cause analysis; extended to other batches and products | Mandatory | Head of Quality | Head of Quality, QP, site head | 30 days |

*Illustration only. Every value in this table is the client's decision (class C), and none comes from a regulation.*

The engine turns this matrix into routes. Classes with the same route share one outgoing branch in the diagram ("Major or critical"). The written procedure gets a table, not prose repeated per class. If the client changes its scheme, every case SOP in the suite updates together.

---

## 9. Roles and responsibilities

### 9.1 Canonical role catalogue

Packs refer only to canonical roles. Each client maps them to its own titles and people through QP-03. One client title can hold several canonical roles, and one canonical role can be spread over several titles.

| ID | Canonical role | Typical client titles | Anchor | Class |
|---|---|---|---|---|
| R-INIT | Initiator (anyone who finds an event or proposes a change) | Any trained employee | — | P |
| R-AREA | Area or department manager (process owner) | Production supervisor, laboratory manager, warehouse manager | — | P |
| R-AUTH | Author or document owner | SME, process owner | — | P |
| R-TREV | Technical reviewer | SME, peer | — | P |
| R-QA | Quality unit staff | QA specialist, QA officer | 21 CFR 211.22; ICH Q7 2.13, 2.20–2.22 | U |
| R-QAH | Head of quality assurance or of the quality unit | Head of Quality, QA director | EU GMP 2.2, 2.9 ("where relevant") | U |
| R-HPROD | Head of Production | Production director | EU GMP 2.5, 2.7 | R (EU, GB) |
| R-HQC | Head of Quality Control | QC manager | EU GMP 2.5, 2.8 | R (EU, GB) |
| R-QP | Qualified Person | QP (in-house or contracted) | EU GMP 2.6; Annex 16 | R (EU, GB) |
| R-RP | Responsible Person (distribution) | RP | GDP 2.2 | R (EU, GB distributors) |
| R-SM | Senior management | Site head, managing director | EU GMP 1.6; ICH Q10 2.1, 2.6 | U |
| R-RA | Regulatory affairs | RA manager | ICH Q10 3.2.3(b) (filing assessment) | P (role), U (task) |
| R-INV | Investigator or investigation lead | SME, QA investigator | — | P |
| R-CAPA | CAPA owner | Any manager | — | P |
| R-CCB | Change control board | Cross-functional board | Annex 15 11.5 ("responsible persons or relevant functional personnel") | P |
| R-DOC | Document controller | Document control officer | — | P |
| R-TRN | Training coordinator | Training lead | — | P |
| R-PV | Pharmacovigilance or medical safety | Drug safety officer | 21 CFR 211.198(a) (review for reportable adverse drug experiences) | R (US) |
| R-SUP | Warehouse or supply chain | Logistics | — | P |
| R-ENG | Engineering or maintenance | Engineering manager | — | P |
| R-PROCOWN | Process owner (computerised systems) | Business process owner | Annex 11 glossary: "the person responsible for the business process" | R (EU, GB) |
| R-SYSOWN | System owner | IT system owner | Annex 11 glossary: "responsible for the availability, and maintenance of a computerised system and for the security of the data" | R (EU, GB) |
| R-VAL | Validation | Validation engineer | — | P |
| X-MAH | Contract giver, MAH or sponsor (external) | Client company | EU GMP Ch.7; 8.15 | R |
| X-ACC | Contract acceptor or supplier (external) | CMO, laboratory, supplier | EU GMP Ch.7 | R |
| X-CA | Competent authority or FDA (external) | MHRA, EMA or national authority, FDA | As cited per node | R |
| X-CUST | Complainant or customer (external) | Patient, pharmacy, wholesaler | — | P |

### 9.2 Who does what, by archetype

A default responsibility pattern for each stage, before the client's mapping. Legend: **R** = does the work · **A** = approves or is accountable · **C** = consulted · **I** = informed.

| Archetype C, stage | Initiator | Area mgr | QA | Investigator | Head of QA | QP (EU/GB) | External |
|---|---|---|---|---|---|---|---|
| Record and contain | R | A | I | — | — | — | — |
| Classify | C | C | **R/A** | — | I (by class) | I (by class) | — |
| Investigate | C | C | C | **R** | — | — | — |
| Assess impact | — | C | R | R | — | C | — |
| Decide CAPA | — | C | A | R | — | — | — |
| Approve and close | — | — | R | — | A (by class) | C (batch impact) | — |
| Notify outside | — | — | R | — | A | C | I (as D-04, D-06) |

| Archetype W, stage | Originator | Affected functions | QA | Regulatory affairs | Change board | MAH (CMO case) |
|---|---|---|---|---|---|---|
| Propose | R | C | I | — | — | — |
| Assess impact | C | R (in parallel) | R | R | — | C |
| Approve | — | — | R | C | A | A (if contract requires) |
| Implement | R | R | I | R (filing) | — | I |
| Verify and close | C | C | A | C | — | I |
| Review effectiveness | R | C | A | — | — | — |

The written SOP shows these as narrative responsibilities, or as a Responsibility column in a step table (§6.2). Neither public practice nor regulation calls for RACI tables, so the engine does not print them; it uses them internally to generate the Responsibilities section and the diagram lanes.

### 9.3 Segregation rules

| ID | Rule | Basis | Class | If the client combines roles |
|---|---|---|---|---|
| SOD-01 | The quality unit approves procedures that affect quality | 21 CFR 211.22(c), 211.100(a); ICH Q7 2.22; EU GMP 2.9 (shared heads) | U | **Blocks generation**: the approver must map to a quality role |
| SOD-02 | The quality unit is independent of production | ICH Q7 2.13 | R (API) | Blocks for APIs. Elsewhere it raises a warning and needs a written justification |
| SOD-03 | The quality unit's main responsibilities are not delegated | ICH Q7 2.22 | R (API) | Blocks for APIs |
| SOD-04 | The Responsible Person may delegate duties but not responsibilities | GDP 2.2 | R (GDP) | Blocks if a delegate is named as accountable |
| SOD-05 | Only a QP certifies batches | Annex 16 | R (EU, GB) | Blocks |
| SOD-06 | The author does not approve their own SOP | — | P | Warning; justification recorded |
| SOD-07 | The investigator does not approve their own investigation | — | P (practice varies; SME D2) | Warning |

### 9.4 One role mapping, four places in the document

A role appears in four places, all generated from one mapping, so they cannot disagree:

- the **lanes** of the procedure model;
- the **Responsibilities** section (§6.3, item 3);
- the **approval block** (§6.3, item 0);
- the **notification matrix** (QP-07).

---

## 10. Dependencies between SOPs (deliverable 7)

### 10.1 Typed dependencies

| Type | Meaning | Example |
|---|---|---|
| `requires` | A cannot work without B | Every SOP requires DC-01 (document control) and PE-01 (training) |
| `triggers` | A can start a B record | A deviation can open a CAPA (EV-01 → EV-03) |
| `feeds` | A's records are inputs to B | Deviations feed the product quality review and management review |
| `hands_over` | A boundary where responsibility passes | A complaint involving an adverse event goes to pharmacovigilance; a deviation goes to batch disposition |
| `governs` | A sets rules B must follow | Quality risk management (QS-03) governs classification and formality in case SOPs |
| `shares_policy` | A and B use the same L5 policy | One deadline set, one escalation ladder |

### 10.2 Dependency map for the first-wave and second-wave SOPs

| SOP | Requires | Triggers | Feeds | Hands over to | Governed by | Evidence for the key edges |
|---|---|---|---|---|---|---|
| EV-01 Deviation | DC-01, DC-02, PE-01 | EV-03, EV-04, EV-08 | QS-02, QS-04, QS-05 | RL-01 or RL-02 (disposition) | QS-03 | Q10 3.2.2 (CAPA from deviations); EU 1.10(iv); Annex 16 §3 |
| EV-03 CAPA | DC-01, PE-01 | EV-04, DC-01 (revisions), PE-01 (retraining) | QS-02, QS-04 | — | QS-03 | Q10 3.2.2, 3.2.4; EU 1.10(ix) |
| EV-04 Change control | DC-01, PE-01 | FE-01, FE-08, PR-02 (revalidation); DC-01; PE-01; regulatory filing | QS-02, QS-04 | X-MAH (notify) | QS-03 | EU 1.4(xii)–(xiii); Annex 15 11.x; Q7 13.14, 13.17; EU 1.10(v) |
| DC-01 Document control | PE-01 | PE-01 (training on new versions) | — | — | — | EU 4.1–4.6; WHO 15.5 |
| EV-06 Complaints | DC-01, PE-01 | EV-01 or EV-02, EV-07, EV-08 | QS-02, QS-04 | Pharmacovigilance; X-MAH | QS-03 | EU 8.5–8.15; 211.198(a); EU 1.10(viii) |
| EV-07 Recall | DC-01, PE-01, distribution records | EV-03 | QS-02, QS-04 | X-CA; distributors | QS-03 | EU 8.20–8.31; Part 7; Q10 3.2.2 |
| AU-01 Self-inspection | DC-01, PE-01 | EV-03 | QS-02 | — | QS-03 | EU 9.3; Q7 2.41; Q10 3.2.4 |
| QS-04 Product quality review | Data from EV-01, EV-03, EV-04, EV-05, EV-06, EV-07, LB-04, AU-02, FE-01 | EV-03 | QS-02 | — | — | EU 1.10 (i)–(xii), 1.11 |
| QS-02 Management review | Data from every C, W and P SOP | EV-03, improvements | — | — | — | EU 1.6; Q10 2.6, 4.1 |
| AU-02 Supplier qualification | AU-03, DC-01 | EV-04 (supplier changes), EV-03 | QS-04 (EU 1.10(i)) | X-ACC | QS-03 | EU 5.27–5.29; Ch.7 |

### 10.3 What the dependency graph is used for

1. **Suite scoping:** D-02 suggests the SOP set for a client, plus what each SOP requires.
2. **Cross-reference resolution:** each dependency becomes a reference to the client's actual SOP code (QP-11), or is reported as **"needed but not yet written"**. That is a gap finding.
3. **Subprocess checks:** a `subprocess` node in a procedure ("Raise a CAPA") must match a `triggers` edge to an SOP that exists in the client's index, or the gap is reported.
4. **Consistency:** SOPs that share a policy must render it identically (check X-02, §20.1).
5. **Change impact:** when a pack, a client policy or a regulation changes, the graph lists the drafts that need re-checking.

---

## 11. Regulatory reference map (deliverable 11)

### 11.1 Map by SOP type

| SOP | EU and GB (EudraLex Vol. 4; GDP) | US (21 CFR; FDA guidance) | ICH | WHO, PIC/S, MHRA |
|---|---|---|---|---|
| EV-01 Deviation | 1.4(xiv), 1.8(vii), 5.15; Annex 16 §3 (3.1); GDP 1.2(v) | 211.100(b), 211.192; FAR 314.81(b)(1); BPDR 600.14 | Q7 2.16, 2.22; Q10 3.2.2; Q9(R1) 5.1 | — |
| EV-03 CAPA | 1.4(xiv), 8.18; GDP 1.2(vi) | 211.192; QS guidance (2006) III.D | Q10 3.2.2 | — |
| EV-04 Change control | 1.4(xii)–(xiii); Annex 15 11.1–11.7; Annex 11 §10; GDP 1.2 | 211.100(a), 211.160(a); QS guidance III.E; quality agreements guidance (2016) IV.B.2 | Q10 3.2.3; Q7 13.10–13.17; Q12 (established conditions, PACMP) | — |
| DC-01 Document control | 4.1–4.6, 4.32; 2.9 (authorisation of procedures); GDP 4.2 | 211.22(c)–(d), 211.100(a); DI Q&A Q6 (blank forms) | Q7 6.10–6.11, 2.21–2.22 | WHO TRS 986 Annex 2 15.2–15.5; PIC/S PI 041-1 8.1–8.4; MHRA DI 6.7 |
| DC-02 Good documentation practice | 4.8–4.9 | 211.100(b) | Q7 2.15, 6.14 | MHRA DI 3.10 (ALCOA+); WHO TRS 1033 Annex 4 §10; PIC/S PI 041-1 8.6–8.7 |
| DC-03 Retention | 4.10–4.12; GDP 4.2 | 211.180 | Q7 6.12–6.13 | WHO 15.5 |
| EV-05 OOS and OOT | 6.7(iv), 6.9, 6.35 | 211.192; OOS guidance (Rev. 1, May 2022) | — | — |
| EV-06 Complaints | 8.1–8.9, 8.15 | 211.198 | Q7 15.10–15.12 | WHO 15.31(g) |
| EV-07 Recall | 8.20–8.31 (8.26, 8.30); GDP 2.2(iv) | Part 7 Subpart C (7.3(m), 7.42, 7.46, 7.53, 7.55); voluntary recall guidance (2022) | Q7 15.13–15.15 | WHO 15.31(h) |
| AU-01 Self-inspection | 1.4(xvii), 9.1–9.3; GDP 2.2(viii) | QS guidance IV.D.2 (no CFR section requires internal audits of finished pharmaceuticals in the text we read) | Q7 2.40–2.41 | — |
| AU-02 and AU-03 Suppliers and outsourcing | 5.27–5.29, 5.45; Ch.7; Annex 11 §3; GDP 1.3 | Quality agreements guidance (2016) | Q7 2.22; Q10 2.7 | — |
| PE-01 Training | 1.8(v), 2.10–2.14; GDP 2.2(iii) | 211.25(a) | Q7 3.1 (not re-checked) † | WHO 15.31(d) |
| QS-02 Management review | 1.6; GDP 1.4 | QS guidance IV.A | Q10 2.6, 3.2.4, 4.1 | — |
| QS-04 Product quality review | 1.10–1.11 | 211.180(e) | Q7 2.50–2.51 | — |
| FE-08 Computerised systems | Annex 11 §§1–17 | Part 11 (11.10, 11.50, 11.70, 11.100, 11.200, 11.300); 211.68(b); DI Q&A Q7–Q8 | — | PIC/S PI 041-1 §9 (9.10 hybrid); MHRA DI |
| RL-02 QP certification | Annex 16 | — | — | MHRA Guidance Note 5 (GB) |

### 11.2 Jurisdiction notes

**Great Britain.**

- MHRA Guidance Note 5 says compliance with GMP principles and guidelines is mandatory and that "the EU guide to good manufacturing practice provides interpretation of the principles and guidelines" (5.1). The detailed guidelines are published in the MHRA's *Orange Guide* (5.3).
- The GB position on the 2022 Annex 1 rests on the *Orange Guide* 2023 update, which inserted it. We confirmed that only from the publisher's notice, so it needs confirming with the MHRA (SME E3).
- For investigational products, GB still applies the 2010 Annex 13, while the EU and Northern Ireland apply Regulation (EU) 2017/1569. This divergence is already recorded in the corpus metadata, and every requirement needs a jurisdiction of GB, EU, NI or US.

**PIC/S.** The PIC/S GMP Guide (PE 009-18, in force 24 September 2026) is described by PIC/S as equivalent and "practically identical" to the EU guide. So EU-derived requirements can serve PIC/S markets, but the citation must name the guide the client is inspected against.

**WHO.** TRS 986 Annex 2 (2014) remains the WHO main-principles document. Its 15.31 lists the topics needing SOPs. It is the baseline for WHO-prequalification clients.

### 11.3 Texts that are moving: the regulatory watch list

| Text | Status on 26 Nov 2026 | Packs affected | What changes |
|---|---|---|---|
| EU GMP Chapter 4 revision | Draft. Consultation 7 July to 7 October 2025. EMA working-group target: final text to the Commission in Q4 2026 | DC-01 to DC-04, QS-08 | Data governance (draft 4.10–4.18). Hybrid systems "should be avoided" (4.70). ALCOA++ (4.63). New signature section (4.64–4.75). SOPs "written in an imperative mandatory style by using predefined format" and easily accessible where the work is done (4.52). Superseded-document control (4.54). Disposal after retention (4.79). The SOP definition becomes "documented set of instructions for performing and recording operations" (4.27) |
| EU GMP Annex 11 revision | Draft (same consultation) | FE-08, DC-xx | Lifecycle, risk management, supplier oversight, audit trails, signatures, security (Commission summary) |
| EU GMP Annex 22, AI (new) | Draft. EMA workshop (June 2026): the drafting group is discussing widening the scope to generative and probabilistic models, given a documented risk-based control strategy | The platform itself (§20.4) | Today's draft excludes LLMs from critical GMP use and requires human-in-the-loop elsewhere |
| EU GMP Chapter 1 (alignment with ICH Q9(R1)) | Consultation closed; not adopted | QS-03 | Not yet known |
| ICH Q1 (consolidated stability) | Step 4 targeted for November 2026; not confirmed | LB-04 | Replaces Q1A–Q1F |
| ICH E6(R3) Annex 2 | Adopted; EU effective 15 January 2027 | CT-03 | GCP for decentralised and pragmatic trials |
| PIC/S PE 009-18 | In force 24 September 2026 (Annex 19 revision) | LB-05 | Reference and retention samples (parallel trade) |
| PIC/S PI 058-1 (harmonised Annex 1 interpretation) | In force 28 October 2026 (according to the MHRA inspectorate blog, 16 November 2026) | FE-06, FE-07, PR-04 | Interpretation, not new requirements |
| FDA Computer Software Assurance guidance | Final (re-issued 3 February 2026, for devices) | FE-08 (for information only) | Out of scope for drugs; influences validation practice |

Each pack records the version of every text it cites. When a text on this list changes, the impact index (§10.3, item 5) names the packs and drafts to re-check (§20.4).

---

## 12. Contradictions, exceptions and where automation fails

### 12.1 Contradictions and tensions in the sources

1. **Who authorises an SOP?**
   - The EU spreads it over the heads of Production, QC and (where relevant) QA (EU GMP 2.9).
   - The US names the quality control unit (211.22(c), 211.100(a)).
   - ICH Q7 says the quality unit approves "all procedures impacting the quality" of APIs (2.22).

   A multi-market SOP has to satisfy all three. So the approval matrix always includes a quality-unit approver, and in the EU it also names the heads concerned (rule SOD-01).
2. **Control of superseded documents.** It is required by WHO 15.5, ICH Q7 6.11 and GDP 4.2, but absent from EU GMP 4.5 (2011); the EU draft adds it at 4.54. This is not a conflict in practice, but citations must not attribute it to EU 4.5.
3. **"Should" means three things.**
   - EU guidelines' "should" is inspected as an expectation.
   - FDA guidance's "should" is a recommendation (FDA DI Q&A, section I).
   - 21 CFR's "shall" is binding.

   The engine never copies "should" into an SOP instruction (EU 4.4 requires the imperative). It never cites FDA guidance as a requirement.
4. **What counts as a deviation.** ICH Q7 defines it as a "departure from an approved instruction or established standard", which includes *planned* departures. Clients split on this: some allow "planned deviations", others insist on temporary change control. No text settles it, so it is a client decision taken on SME advice (C4).
5. **Where OOS lives.**
   - EU GMP puts the duty to report confirmed OOS results to authorities under on-going stability (6.35). General OOS investigation is in 6.7(iv) and 6.9.
   - The FDA OOS guidance covers chemistry-based laboratory testing.

   Microbiology OOS and investigations outside stability need SME input (E6).
6. **The same words mean different things.**
   - Deviation classes (minor, major, critical) are the client's choice.
   - Inspection-finding grades (critical, major, other) are used by inspectors and in the existing audit SOW template.
   - Recall classes (US I to III) are regulatory.

   The glossary scopes every definition to its SOP. The engine never reuses a class definition across contexts.
7. **One "EU GMP", diverging jurisdictions:** GB and EU differ for investigational products (§11.2).
8. **"Report it" is not one decision.** FAR, BPDR and EU quality-defect reporting have different triggers, clocks and senders. A single "regulatory notification?" decision node would be wrong, so there is one node per regime (D-04).
9. **Public practice is not swimlanes.** Public SOPs use numbered flowcharts without lanes (PT-20), while the request asks for swimlanes. Both are supported from one model (§18).
10. **The platform's own rules may change.** The current draft Annex 22 and the consultation feedback point in different directions on LLMs (§11.3).

### 12.2 Where the proposed automation would fail, and what we do about it

| # | Failure | Why it happens | Mitigation | Residual risk |
|---|---|---|---|---|
| F1 | The SOP describes what the site does not do | Templates describe good practice, not this site's practice. Inspectors compare the SOP with what happens on the floor | As-is questions; defaults visibly marked; an explicit "can it be followed as written?" review by the process owner (gate H2) | Medium: depends on people |
| F2 | Practice presented as requirement ("30 days is required") | Mixing sources | Evidence class on every clause and default. References come only from requirement mappings. Check T-05 blocks "required by" wording without an R or U basis | Low |
| F3 | Wrong text cited (Annex 13 instead of Regulation 2017/1569; a draft as if in force) | Jurisdiction or status confusion | Jurisdiction tag on every requirement; in-force check (as V3 today); drafts labelled | Low |
| F4 | A pack goes stale after a regulation changes | Regulations move (§11.3) | Watch list, pack versions, impact index, re-check of affected drafts | Medium: needs someone to own the watch list |
| F5 | The role model does not fit a small or unusual organisation (virtual company of five people; QP under contract) | Canonical roles assume a full organisation | Combined-role mapping with segregation checks and written justifications; external lanes | Low to medium |
| F6 | The diagram is unreadable | Too many steps or lanes for A4 | Quality metrics, sub-process collapse, overview plus detail diagrams, landscape appendix, step-table alternative (§18.6) | Low |
| F7 | Poor swimlane layout | ELK has no lane support (§18.3) | Spike S1; our own lane placement and routing; manual adjustments kept in the view model | Medium until the spike |
| F8 | Text and diagram drift apart | People edit the rendered text | Edits go to step nodes in the model, not the rendered text. Free text only outside the procedure section. Consistency check D-03 | Low |
| F9 | An LLM slot invents a system name, deadline or role | Generative models fill gaps | Slots receive only structured inputs. Every number, role, system and deadline in the output must exist in the inputs (as V-checks today). A person accepts each slot | Low |
| F10 | Wrong answers proposed from a client's existing SOP (revision mode) | Extraction errors | Every proposal shows its quote; a person confirms; nothing is auto-accepted | Low |
| F11 | Two SOPs in one suite disagree (different deadlines) | Drafted separately | L5 shared policies; checks X-02 and X-03 | Low |
| F12 | A process or modality the packs do not cover (ATMP, continuous manufacturing, radiopharmaceuticals, hospital aseptic units) | Packs are written for common cases | Applicability rules say "not covered"; the consultant writes the procedure in the same schema, so checks and diagrams still work | Medium |
| F13 | Equipment-specific work instructions | The content is in manuals and site practice; an LLM would invent it | Out of scope. The T archetype gives structure; people enter every step | — |
| F14 | SOPs needed in another language | English-only packs | Out of scope for wave 1 (A14); SME-approved translations of the clause library later | — |
| F15 | Reviewers trust a polished draft too much | Automation bias | The reviewer must confirm each policy default and each generated slot individually; coverage and "not covered" report; DRAFT watermark until the client approves | Medium |
| F16 | Unclear accountability for content | Tool, consultant and client all touch the text | E-signature meanings state what each person attests; the client approves the SOP itself; the platform records everything (draft Annex 22 human-in-the-loop principle) | Low |

---

## 13. Public, consultant and client knowledge

| Knowledge | Public (we can build it now) | Consultant's own (needs PQP) | Client's own (asked per client) |
|---|---|---|---|
| Requirements and citations | Requirement catalogue from official texts (§15) | Interpretation; inspection trends | — |
| Taxonomy and archetypes | This document | Recommended suites per client type and maturity; build order | Which SOPs already exist |
| Section structure | Public survey (§6.2) | House template | The client's template (its own SOP-on-SOPs) |
| Standard wording | Structure only. We do not copy other organisations' text | **Clause library proven in inspections** (the most valuable single input) | Existing wording (revision mode) |
| Policy defaults (classes, deadlines) | Not public: practice only, so labelled P without values | **Recommended defaults with their rationale** | The client's decisions |
| Procedure skeletons | Steps required by regulation | Proven procedure designs | The as-is process |
| Roles | Key personnel, QP, RP, quality unit | Role models for small companies | Organisation chart |
| Failure patterns | Partly public (inspection observation data and warning letters; not reviewed for this document) | **Experience of what inspectors challenge** | The client's inspection history |
| Diagram style | Observed public styles (§6.2) | House style | The client's style |

Where the consultancy's own methodology would improve the engine most:

1. **Default policy values with rationale.** Without them, defaults are labelled "practice" with no values.
2. **A clause library that has passed inspections.**
3. **Interview checklists**, which become the question bank.
4. **Review checklists**, which become automated checks (§20).
5. **Inspection lessons**, which become rules ("an SOP that says X draws question Y").
6. **Suite recommendations per client type**, which feed D-02.
7. **Testing assumption A1** by comparing several clients' SOP suites, with their permission.

**Confidentiality of that content.** This repository is public, and PQP's real documents are restricted (metadata only, never ingested by default). Packs built from proprietary methodology need the same protection. They would be loaded from a restricted, git-ignored location, carry `confidentiality: internal`, and be recorded by hash in the audit trail without their content leaving the tenant. Packs built from public sources can stay in the repository.

---

# Part B: Architecture

## 14. Design principles

These extend the invariants the app already follows for answers and SOW drafts.

1. **Locked wording first.** Text comes from approved packs. Generated text is the exception: it is labelled, checked and accepted by a named person before it can be generated into a draft.
2. **One model, two views.** The numbered procedure text and the diagram are both rendered from one procedure model, so they cannot disagree. Nobody draws a diagram by hand, and the LLM never draws one.
3. **The engine decides applicability; people decide policy.** Rules decide what applies (§8). Client policy (classes, deadlines, approvers) is never defaulted silently. Defaults are offered with their evidence class and must be confirmed.
4. **Every sentence is traceable.** Each sentence comes from a pack clause (with its evidence), a client answer, or a named person's edit. The draft records which one.
5. **Fail closed, as today.** A draft cannot be generated while any of these is outstanding: missing required input, an unknown applicability fact, unaccepted generated text, or a blocking check.
6. **The draft is complete without the LLM.** If the model is unavailable, every slot falls back to "to be written by the consultant". There is no silent fallback to another model (the existing rule in `app/llm.py`).
7. **Everything that shapes the output is versioned and hashed.** That includes packs, the rule engine, layout engine versions and prompt versions. These are recorded with every draft, as template hashes are today; this follows ingestion lesson 1 in `docs/ingestion-lessons.md`.
8. **Client data never flows into packs.** Packs are shared across clients and built only from public sources and approved consultancy content. Client inputs and documents stay inside the client's tenant.

## 15. Knowledge packs: reasoning done once, at design time

### 15.1 What moves from runtime to design time

The production model should not redo, for every client, reasoning that gives the same answer every time. Each item below is done once per pack version, reviewed by an SME and stored as configuration:

| Reasoning task | Design-time product | Reviewed by |
|---|---|---|
| Interpreting regulations into checkable statements | Requirement catalogue (§15.3) with verified quotes | SME and a quote check against the corpus |
| Deciding when a requirement applies | Decision tables (§8.2) | SME |
| Writing standard wording | Clause library with variants (§15.4) | SME |
| Designing each procedure and its variants | Procedure skeleton, built from fragments (§17.4) | SME and process owners |
| Deciding what to ask, and in what order | Question bank and patterns (§7.3) | SME and consultants |
| Choosing defaults and their rationale | Defaults with evidence class | SME |
| Writing step text for every node kind | Text templates for generating sentences (§17.5) | Technical writer and SME |
| Mapping SOP interdependencies | Dependency graph (§10) | SME |
| Defining terms | Glossary with sources | SME |
| Defining what a good draft looks like | Validation rules (§20.1) and golden test cases | SME and engineering |

At runtime only cheap, deterministic work remains: collecting answers, evaluating rules, assembling, rendering, laying out and checking. The few LLM calls left are small (§19).

An LLM *may* help authors at design time: proposing requirement statements from a regulation, drafting candidate clauses or question wording. Everything it proposes is reviewed before it enters a pack, and the cost is paid once per pack version, not once per draft.

### 15.2 Pack layout

```
drafting/
  templates/audit-sow.yaml          unchanged
  registers/clients.yaml            gains the organisation profile (L1–L4) for the demo clients
  sop/
    schemas/                        JSON Schemas for every file below (validated in CI)
    catalogue/                      taxonomy.yaml · archetypes.yaml · roles.yaml · glossary.yaml
    requirements/                   eu-gmp.yaml · eu-gdp.yaml · us-cfr.yaml · ich.yaml · who.yaml · gb.yaml · pics.yaml
    questions/                      profile.yaml · conventions.yaml · policies.yaml (L5) · modules/*.yaml (L6)
    rules/                          D-01 … D-09 decision tables
    fragments/                      reusable procedure fragments (§17.4)
    types/
      EV-01-deviation/              sop.yaml · procedure.json · clauses.yaml · tests/*.yaml
      EV-03-capa/ …
```

Packs built from the consultancy's proprietary methodology load from a restricted, git-ignored location with the same layout (§13).

### 15.3 Requirement catalogue

Each requirement is one atomic, checkable statement:

```yaml
- id: EU-GMP-1.4.xiv.human-error
  source: EU-GMP-CH1                # document code; the document is in the corpus with its version
  locator: "1.4 (xiv)"
  quote: >-
    Where human error is suspected or identified as the cause, this should be justified having
    taken care to ensure that process, procedural or system-based errors or problems have not been
    overlooked, if present.
  jurisdictions: [EU, GB, NI]       # plus PIC/S PE 009 equivalent
  strength: gmp_guideline           # law | gmp_guideline | guidance | draft
  class: R
  topics: [investigation, root-cause, human-error]
  applies_when: {}                  # all organisation types
  satisfied_by:                     # filled per pack; checked at runtime
    - {sop: EV-01, node: dev.human_error.justify}
    - {sop: EV-06, node: cmp.human_error.justify}
  verified: {date: 2026-11-26, method: quote matched in official text}
```

The pack checker re-verifies every `quote` against the corpus text, as `corpus_check` verifies golden citations today. To make that possible, the EU GMP chapters (1, 2, 4, 5, 6, 7, 8, 9), Annex 15, ICH Q7 and WHO TRS 986 Annex 2 need adding to `corpus/public/`, all of them public documents. EU GDP is blocked for automated download (SOURCES.md) and needs a manual download.

### 15.4 Clause library

```yaml
- id: dev.scope.boundaries.v1
  section: scope
  text: >-
    This procedure does not cover {{excluded_events|list}}, which are handled under
    {{excluded_sops|sop_refs}}.
  when: {exists: answers.dev.excluded_events}
  basis: [{class: P, note: "Boundaries between SOPs: PT-16"}]
  status: approved                   # draft | sme_review | approved | retired
  approved_by: {role: SME, date: …}  # recorded when the pack is approved
```

Variables use the existing `{{field|filter}}` syntax. New filters (`list`, `sop_refs`, `role`, `duration`, plural and article agreement) keep grammar deterministic, so rephrasing never needs an LLM.

### 15.5 Pack lifecycle and checks

A `pack_check` command, like `corpus_check` today, runs in CI. A pack moves from `authored` through `sme_review` to `approved`, and only approved packs are offered to consultants. Each draft records the hash of every pack file it used. The command checks:

- schema validity;
- that every reference resolves (questions, parameters, nodes, requirements, SOP types);
- that every quote matches its source;
- that no decision table has dead or overlapping rows;
- the model rules (§20.1, M-checks) on every procedure;
- the golden tests: given an answer set, the expected sections, nodes, references and text.

---

## 16. Runtime pipeline (deliverable 13)

```
 DESIGN TIME (offline, SME-approved, versioned and hashed)
 ┌──────────────────────────────────────────────────────────────────────────────┐
 │ requirements · decision tables · questions · clauses · procedure skeletons    │
 │ roles · glossary · dependency graph · validation rules · golden tests         │
 └───────────────────────────────┬──────────────────────────────────────────────┘
                                 │ approved pack (hash)
 RUNTIME (per draft)             ▼
 ┌───────────┐   ┌────────────┐   ┌──────────────┐   ┌──────────────────────────┐
 │1 Choose   │──▶│2 Profile + │──▶│3 SOP         │──▶│4 Rules: applicability,   │
 │ client +  │   │ shared     │   │ questionnaire│   │ content, parameters      │
 │ SOP type  │   │ policies   │   │ (optional:   │   │ (deterministic)          │
 └───────────┘   │ (L1–L5)    │   │ read notes ✓)│   └────────────┬─────────────┘
                 └────────────┘   └──────────────┘                │
        ┌─────────────────────────────────────────────────────────┘
        ▼
 ┌──────────────────┐   ┌──────────────────┐   ┌──────────────────┐   ┌─────────────────┐
 │5 Procedure model │──▶│6 Text: clauses,  │──▶│7 Optional LLM    │──▶│8 Layout + render│
 │ instance (model  │   │ generated tables,│   │ slots (checked,  │   │ diagram (ELK +  │
 │ checks)          │   │ procedure text   │   │ need acceptance) │   │ lanes → SVG/PNG)│
 └──────────────────┘   └──────────────────┘   └──────────────────┘   └────────┬────────┘
        ┌─────────────────────────────────────────────────────────────────────┘
        ▼
 ┌──────────────────┐   ┌──────────────────┐   ┌──────────────────┐   ┌─────────────────┐
 │9 All checks +    │──▶│10 Preview = Word │──▶│11 Internal review│──▶│12 Hand over to  │
 │ coverage report  │   │ (one renderer);  │   │ + e-signature    │   │ client: approval│
 │ (S M R X Q T G D)│   │ accept slots and │   │ (existing)       │   │ in client's DMS │
 └──────────────────┘   │ confirm defaults │   └──────────────────┘   └─────────────────┘
                        └──────────────────┘
 Every arrow is recorded: answers, rule results, model, layout and image hashes, slots and
 their acceptance, check results → hash-chained audit entry, Word file → append-only store.
```

| Stage | Deterministic? | LLM calls | Notes |
|---|---|---|---|
| 1 Choose client and SOP type | Yes | 0 | D-02 suggests the suite and shows dependencies |
| 2 Profile and shared policies | Yes | 0 | Missing L1–L5 answers are asked first and reused afterwards |
| 3 Questionnaire | Yes | 0, or 1 per pasted note | Reuses the existing "Sections" and "One at a time" views. Reading notes reuses `read_brief`/`brief_supports` |
| 4 Rules | Yes | 0 | Results and their evidence are recorded |
| 5 Procedure model | Yes | 0 | Skeleton, plus nodes enabled by rules, plus routes from QP-05, plus parameters |
| 6 Text | Yes | 0 | Clauses with filters; tables generated from model and catalogue; sentence templates |
| 7 Slots | No | 0–3 per SOP (target) | Only where a pack marks a slot; §19 |
| 8 Diagram | Yes (pinned engine versions) | 0 | §18 |
| 9 Checks | Yes | 0 | §20.1 |
| 10–11 Preview, Word, review | Yes | 0 | Existing machinery, extended |
| 12 Hand-over | — | 0 | The client approves in its own system (A3) |

---

## 17. Procedure model and diagram schema (deliverable 8)

### 17.1 Three artefacts: logic, view choices, geometry

| Artefact | Holds | Who changes it | Hash |
|---|---|---|---|
| **Procedure model** (`gxp.procedure/v1`) | Lanes (roles), phases, nodes, edges, decisions and outcomes, conditions, parameters, dependencies, evidence | The pack (skeleton), rules (instance), people (semantic edits, §18.5) | `model_sha` |
| **Diagram view** (`gxp.diagram-view/v1`) | Style (swimlane, numbered flowchart or step table), orientation, page, lane order, collapsed sub-processes, manual nudges, theme | People (presentation edits) | Part of `layout_sha` |
| **Layout** (`gxp.layout/v1`) | Computed boxes, lane bands, edge routes and label positions; engine versions and options | Only the layout engine | `layout_sha` = hash(model_sha, view, engine versions) |

The procedural logic never depends on the view. The same model can be drawn three ways, and the written procedure never depends on the layout.

### 17.2 Procedure model

| Field | Content |
|---|---|
| `id`, `version`, `sop_type`, `title` | Identity |
| `params` | Named values bound to answers (`from: answers.L5.deviation.deadline.report`) or calculated. Text and node attributes refer to them as `{param}` |
| `lanes[]` | `id`, canonical `role`, `external` (true for X-roles), `when` (a condition: a lane exists only if it applies) |
| `phases[]` | Ordered stages. They become numbered sub-headings in the text and optional bands in the diagram |
| `nodes[]` | `id`, `kind`, `lane`, `phase`, `text` (the full instruction in the procedure section), `label` (its short title in the flowchart box, keyed by step number), `outcomes[]` (decisions), `calls` (sub-process → SOP type), `attached_to` (timers), `records[]`, `system`, `deadline`, `when`, `basis[]` (evidence: class plus requirement IDs or parameters), `provenance` (pack, rule, answer or edit with person and time) |
| `edges[]` | `id`, `from`, `to`, `kind`, `outcome` (required from decisions), `label`, `when` |
| `routes[]` | Turns a client's scheme into decision outcomes: `{node, source: policy.deviation.classes, by: route, map: {simplified: dev.inv.simple, full: dev.inv.full}}` |

Node kinds:

- `start` and `end`;
- `task`;
- `decision` (exclusive);
- `subprocess` (calls another SOP);
- `timer` (a deadline attached to a node or phase, with an escalation edge);
- `parallel_split` and `parallel_join`.

Records are attributes of tasks, not separate nodes, which keeps diagrams uncluttered.

Edge kinds:

- `sequence`;
- `outcome` (from a decision);
- `rework` (a loop back to an earlier step);
- `escalation` (from a timer);
- `message` (to or from an external lane);
- `parallel`.

### 17.3 Example: deviation management skeleton

Deviation management is built in phase 2. The phase 1 skeleton, quality risk management, is in Appendix B.

The complete skeleton for EV-01 follows. This is what an SME reviews: every node shows the evidence it rests on. Nodes marked *cond.* appear only when the rule in brackets enables them.

| # | Lane | Kind | Text (parameters in braces) | Basis |
|---|---|---|---|---|
| 1 | Initiator | start | Deviation found | — |
| 2 | Initiator | task | Stop the activity if it is unsafe to continue, and secure affected material | P |
| 3 | Initiator | task | Record the deviation in {system.deviation} and tell the area manager and QA within {deadline.report} | U: 211.100(b), EU 1.8(vii), Q7 2.16 · C: deadline, system |
| 4 | Area manager | task | Confirm the immediate actions and the facts recorded | P |
| 5 | QA | decision | Classify the deviation using the classification criteria (Appendix) → outcomes from the client's scheme, grouped by route | U: Q10 3.2.2, Q9(R1) 5.1 · C: scheme (QP-04, QP-05) |
| 6 | QA → QP | task, *cond.* (D-05) | Inform the QP of deviations that could affect a batch's compliance with GMP or the marketing authorisation | R: Annex 16 §3 |
| 7 | QA | task, *cond.* (route) | Notify {notify.by_class} within {deadline.notify} | U: Q10 2.5(c) · C |
| 8 | QA → contract giver | task, *cond.* (D-06) | Inform the contract giver as the quality agreement requires | R: EU 7.14 · C: agreement |
| 9a | Investigator | task (route: simplified) | Carry out a simplified investigation and record the cause | C |
| 9b | Investigator | task (route: full) | Investigate the root cause using {rca.methods}; extend the investigation to other batches and products that may be affected | U: EU 1.4(xiv), 211.192, Q7 2.16 |
| 10 | Investigator | decision | Is human error the suspected cause? | R (EU, GB): 1.4(xiv) · P elsewhere |
| 11 | Investigator | task | Justify the conclusion: show that process, procedural and system causes were considered | R: EU 1.4(xiv) |
| 12 | Investigator | task | Assess the impact on product quality, batches, validation, stability and registered details | U: 211.192 · R: Annex 16 §3.1 |
| 13 | QA | decision, *cond.* (D-04) | Does the event meet a regulatory reporting trigger? | R: 314.81(b)(1), 600.14, EU 8.15 |
| 14 | QA → authority | subprocess, *cond.* | Report under {sop.reg_reporting} | R |
| 15 | QA | decision | Is a CAPA required? (always "yes" for classes whose route makes CAPA mandatory) | U: Q10 3.2.2 · C |
| 16 | QA | subprocess | Raise a CAPA under {sop.capa} | U |
| 17 | Investigator | task | Write the investigation report with conclusions and follow-up | U: 211.192, Q7 2.16 |
| 18 | QA | task | Review the investigation report | U: EU 5.15, Q7 2.22 |
| 19 | QA | decision | Is the report acceptable? *No* → back to 17 (`rework`) | P |
| 20 | QA / QP | subprocess, *cond.* | Decide the disposition of affected batches under {sop.disposition} | R: Annex 16 §3; 211.192 ("before a batch is released") |
| 21 | {approver.by_class} | task | Approve and close the deviation | U: EU 5.15 · C: approver |
| 22 | — | end | Deviation closed | — |
| T1 | QA | timer on phases 3–5 | Not closed within {deadline.closure.by_class} → escalate (`escalation`) | P · C |
| 23 | Head of QA | task | Decide on escalation; approve any extension with a written justification | U: Q10 2.5(c) · C |
| — | QA | periodic (shown as a note) | Trend deviations {trend.frequency}; report to management review and the product quality review | U: EU 1.10(iv), Q10 3.2.4 · C |

The JSON form of the same model, abridged to show each construct once. Some edges and routes refer to nodes that appear only in the table above.

```json
{
  "schema": "gxp.procedure/v1",
  "id": "EV-01.deviation", "version": "0.1.0", "sop_type": "EV-01",
  "title": "Deviation management",
  "params": {
    "deadline.report":  {"type": "duration", "from": "answers.L5.deviation.deadline.report"},
    "system.deviation": {"type": "text",     "from": "answers.L4.systems.deviation"},
    "sop.capa":         {"type": "sop_ref",  "from": "profile.sop_index.EV-03"}
  },
  "lanes": [
    {"id": "init", "role": "R-INIT"}, {"id": "area", "role": "R-AREA"},
    {"id": "qa", "role": "R-QA"}, {"id": "inv", "role": "R-INV"},
    {"id": "qah", "role": "R-QAH"},
    {"id": "qp", "role": "R-QP", "when": {"eq": ["rules.D-05.qp_branches", true]}},
    {"id": "giver", "role": "X-MAH", "external": true, "when": {"eq": ["rules.D-06.acceptor", true]}}
  ],
  "phases": [
    {"id": "report", "title": "Record and contain"}, {"id": "assess", "title": "Classify and notify"},
    {"id": "investigate", "title": "Investigate"}, {"id": "act", "title": "Decide actions"},
    {"id": "close", "title": "Approve and close"}
  ],
  "nodes": [
    {"id": "dev.start", "kind": "start", "lane": "init", "phase": "report", "text": "Deviation found"},
    {"id": "dev.record", "kind": "task", "lane": "init", "phase": "report",
     "text": "Record the deviation in {system.deviation} and tell the area manager and QA within {deadline.report}",
     "records": ["form.deviation_report"],
     "basis": [{"class": "U", "refs": ["US-CFR-211.100.b", "EU-GMP-1.8.vii", "ICH-Q7-2.16"]},
               {"class": "C", "params": ["deadline.report", "system.deviation"]}]},
    {"id": "dev.classify", "kind": "decision", "lane": "qa", "phase": "assess",
     "text": "Classify the deviation using the classification criteria",
     "basis": [{"class": "U", "refs": ["ICH-Q10-3.2.2", "ICH-Q9R1-5.1"]}, {"class": "C", "params": ["policy.deviation.classes"]}]},
    {"id": "dev.inv.full", "kind": "task", "lane": "inv", "phase": "investigate",
     "text": "Investigate the root cause using {rca.methods}; extend the investigation to other batches and products that may be affected",
     "basis": [{"class": "U", "refs": ["EU-GMP-1.4.xiv", "US-CFR-211.192", "ICH-Q7-2.16"]}]},
    {"id": "dev.capa", "kind": "subprocess", "lane": "qa", "phase": "act", "calls": "EV-03",
     "text": "Raise a CAPA under {sop.capa}", "basis": [{"class": "U", "refs": ["ICH-Q10-3.2.2"]}]},
    {"id": "dev.report.ok", "kind": "decision", "lane": "qa", "phase": "close",
     "text": "Is the report acceptable?", "outcomes": [{"id": "yes"}, {"id": "no"}], "basis": [{"class": "P"}]},
    {"id": "dev.overdue", "kind": "timer", "lane": "qa", "attached_to": ["investigate", "act", "close"],
     "deadline": "{deadline.closure.by_class}", "basis": [{"class": "P"}, {"class": "C"}]}
  ],
  "edges": [
    {"id": "e1", "from": "dev.start", "to": "dev.record", "kind": "sequence"},
    {"id": "e9", "from": "dev.report.ok", "to": "dev.write_report", "kind": "rework", "outcome": "no",
     "label": "Not acceptable: revise"},
    {"id": "e12", "from": "dev.overdue", "to": "dev.escalate", "kind": "escalation", "label": "Overdue"}
  ],
  "routes": [
    {"node": "dev.classify", "source": "policy.deviation.classes", "by": "route",
     "map": {"simplified": "dev.inv.simple", "full": "dev.inv.full"}}
  ]
}
```

**What makes the diagram faithful to the procedure.** The diagram renders exactly the nodes and edges of this model, and so does the numbered procedure text. Neither can contain a step the other lacks. Each node's `provenance` shows where it came from:

- the pack skeleton (with its basis);
- a rule that enabled it;
- a person's edit, with name and time.

At runtime the LLM never adds, removes or reconnects nodes. In revision mode (phase 3) it may *propose* steps found in a client's existing SOP. Those proposals appear as "proposed from the current SOP (quote)", and a person must accept each one.

### 17.4 Reusable procedure fragments

Fragments are small parameterised sub-models that skeletons are assembled from. They are the shared diagram patterns across SOPs, and each SOP type composes them with its own steps.

| Fragment | Shape | Used in |
|---|---|---|
| F-RECORD | Detect → record in {system} within {deadline} → inform | Every C SOP |
| F-TRIAGE | Classify (client scheme) → routes | Deviation, complaint, OOS, change (category) |
| F-INVESTIGATE | Root cause analysis → human-error check (EU) → extend to related batches and products | Deviation, complaint, OOS, quality defect |
| F-NOTIFY | Conditional notification of QP, management, contract giver or authority (per D-04 to D-06) | C, W |
| F-ESCALATE | Timer → escalate → extension with justification | C, W |
| F-REVIEW-LOOP | Submit → review → acceptable? (no: rework) | Every SOP with an approval |
| F-PARALLEL-ASSESS | Split → each affected function assesses → join → decide | Change control, document review |
| F-CAPA-CALL | Sub-process: raise a CAPA | Deviation, complaint, audit, product quality review |
| F-EFFECTIVENESS | After {interval}: effective? (no: new or revised CAPA) | CAPA, change control |
| F-CLOSE-TREND | Approve and close → trend periodically | C |
| F-CYCLE | Plan → execute → report → follow up → next cycle | Archetype P |
| F-GATE | Protocol approved → execute → deviations → report approved → released | Archetype L |
| F-STATUS | State → authorised transition → state | Archetype S |
| F-TRAIN-BEFORE-USE | Approved → train → effective | DC-01 and every revision |

### 17.5 From model to numbered text

The text is generated by templates per node kind, in the client's language style. No LLM is involved.

- **Phases** become numbered sub-headings: "5.2 Classify and notify".
- **Tasks** become numbered steps in the imperative, with the role named: "5.1.2 The initiator records the deviation in TrackWise and tells the area manager and QA within 1 working day."
- **Decisions** become a step with one line per outcome: "If major or critical: go to 5.3.2. If minor: go to 5.3.1." A routing matrix with more than two routes becomes a table instead.
- **Rework edges** read "If the report is not acceptable, the investigator revises it (5.4.1)."
- **Timers** read "If the deviation is not closed within the closure deadline for its class (Table 2), QA escalates to the Head of Quality (5.6)."
- **Sub-processes** read "QA raises a CAPA in accordance with SOP-QA-015", using the client's real code, or "[SOP not yet written]".

The diagram shows the same step numbers on its boxes, as the EMA SOPs do, so a reader can move between text and diagram.

### 17.6 View and layout

```jsonc
{
  "schema": "gxp.diagram-view/v1",
  "procedure": "EV-01.deviation@0.1.0#<model_sha>",
  "style": "swimlane",                 // swimlane | numbered-flowchart | step-table
  "orientation": "lanes-as-rows",      // flow left→right (A4 landscape) | lanes-as-columns (portrait)
  "page": {"size": "A4", "orientation": "landscape"},
  "lane_order": ["init", "area", "qa", "inv", "qah", "qp"],
  "phase_bands": true,
  "records": "icon",                   // icon | hidden
  "collapse": [],                      // sub-processes shown as single boxes
  "nudges": {"dev.notify.qp": {"slot": 1}},   // presentation-only adjustments
  "theme": "print"                     // print (works in black and white) | screen
}
```

The layout output (`gxp.layout/v1`) contains, for each node, a box (x, y, width, height and wrapped label lines); for each edge, an orthogonal polyline and a label position; the lane bands and phase bands; and the engine name, versions and options. It is computed once per (model, view, engine) and stored. The preview and the Word image are both drawn from the stored layout, so the reviewer signs exactly what they saw (§18.6).

---

## 18. Diagram engine (deliverables 9 and 10)

### 18.1 Requirements and how they are met

| Requirement | How |
|---|---|
| Sequence, numbered steps, start and end | Model order, plus step numbers shared with the text (§17.5) |
| Roles as swimlanes | Lanes from the model; lane placement after ELK (§18.3) |
| Decisions and conditional branches | `decision` nodes; labelled `outcome` edges; client routes |
| Dependencies between activities, and on other SOPs | Edges; `subprocess` boxes showing the other SOP's code |
| Review and approval stages | The F-REVIEW-LOOP fragment; approval tasks in the approver's lane |
| Escalation paths | `timer` attached to the steps it guards; `escalation` edges drawn in a distinct style |
| Exception handling and feedback loops | `rework` edges routed around the outside of the lanes |
| Interactive and editable | React Flow viewer and editor (§18.4, §18.5) |
| Suitable for SOP documents | A print renderer (SVG to PNG) from the same layout; A4 rules; black-and-white legible (§18.6) |
| Generated, not hand-made per SOP | One engine consumes any `gxp.procedure/v1` model |
| No unsupported content | The diagram is a rendering of the model only (§17.3) |

### 18.2 Pipeline

1. **Resolve.** The pack skeleton plus the rules and answers produce the instance model. Conditional lanes and nodes are dropped, routes expanded and parameters filled in. This happens in the API (Python).
2. **Size.** Labels are wrapped and boxes sized with *fixed font metrics*: one embedded open font, with an advance-width table shared by the API and the web. Wrapping is therefore identical on screen and in print. API.
3. **Layout and routing.** ELK places the steps and our code adds lanes and routes the connectors (§18.3). This runs in a small Node worker using elkjs, because ELK has no maintained Python port. The worker is called by the web server and is also runnable from tests.
4. **Validate the layout.** Every node has a box inside its lane band, boxes do not overlap, every edge starts and ends at the right boxes, and the quality metrics are computed (§18.6). API.
5. **Render.**
   - **Interactive:** React Flow draws the stored layout in the browser.
   - **Print:** a pure renderer in the API turns model plus layout into SVG (same input gives the same bytes), then rasterises it to PNG for Word. python-docx cannot embed SVG; Word's own SVG support needs a PNG fallback anyway.

### 18.3 Swimlanes with ELK: the main technical risk

**What we verified about ELK (elkjs 0.12.x, November 2026):**

- **ELK Layered has no swimlane support.** A maintainer stated it "doesn't support swim lanes" (kieler/elkjs issue #327, 2025).
- Putting each lane in a compound node with `hierarchyHandling: INCLUDE_CHILDREN` does not help. The maintainer explained that the hierarchy is considered "only for edge crossings", so lanes cannot be forced into aligned bands.
- **Partitioning** (`elk.partitioning.partition`) orders nodes *along* the flow direction. It can therefore produce **phase bands**, which is useful, but not role lanes, which run across the flow.
- ELK's interactive strategies exist for layering, crossing minimisation and node placement. With them ELK takes existing coordinates into account, and ELK's 2025 overview of the layered algorithm says interactive node placement leaves the existing in-layer coordinates untouched.
- The `fixed` algorithm keeps positions but **does not route edges**.
- In-layer ordering constraints (`inLayerPredOf` and `inLayerSuccOf`) are listed in the reference, but we could not confirm the version that introduced them, so they must be tested before we rely on them.
- **A working lane layout exists elsewhere.** bpmn-io's `bpmn-auto-layout` (1.3.0, MIT licence) documents its approach as a "constrained layered layout": ranks set x and lanes set y bands. That is the same idea as stage B below.

**Proposed layout, in three stages:**

- **Stage A, order (ELK).** Run ELK Layered on the *flat* graph, with no lane containers.
  - `elk.direction` follows the flow, which is right for lanes as rows (down for lanes as columns).
  - `considerModelOrder` keeps the step order stable across runs.
  - Partitions are phases, when phase bands are shown.
  - `rework` edges are marked so that cycle breaking reverses them, and loops point backwards.
  - From ELK we keep the layer of each node (its position along the flow) and its order within the layer.
- **Stage B, lanes (our code).**
  1. Give each lane a band across the flow. A lane's width is the largest number of its nodes that share one layer, times the slot width.
  2. Place each node inside its lane band at its ELK layer.
  3. Where several nodes of one lane share a layer, keep ELK's order.
  4. Compact the empty space.

  *As built for lanes as rows (27 November 2026):* each step takes the leftmost free column of its lane that the flow allows, in ELK's order, and phases are bands of whole columns. Two kinds of sharing keep the chart narrow: a hand-over to another role drops straight down or up within one column when the lanes in between are free, and a short run of one role's steps may stack in one column (a decision only ends a stack, with its end point). Several variants (no stacking, stacks of two or three, with and without drops) are laid out, and the one that prints largest on the page is kept, preferring fewer crossings within 3%.
- **Stage C, routing.** Two candidates go into the spike:
  - **C1:** a second ELK pass with interactive layering, crossing minimisation and node placement, seeded with the stage B coordinates, using ELK's orthogonal routing. Accepted only if ELK keeps every node inside its lane, which we check.
  - **C2:** our own orthogonal router. Nodes sit on a lane-by-layer grid, so edges can be routed through the channels between layers and lanes, with rework loops on the outer edge and escalations on a dedicated channel.

  Whichever wins, the layout is stored, and nudges from the view model are applied after it.

  *Phase 1 build:* C2 is implemented and passes the S1 criteria on the quality risk management procedure. Every box is in its lane, no connector crosses a box, and the result is identical across runs. That gives 10 crossings and 40 bends for 21 steps in 5 lanes. ELK therefore orders the steps (stage A) and our router draws the connectors. C1 (ELK's own routing on the lane positions) is still to be tried.

  *Lanes as rows (27 November 2026):* the router puts vertical runs in the gaps between columns and long horizontal runs in channels above and below each lane's boxes, each on its own track. A decision gives each outcome its own corner, and an outcome label that has no room beside a corner moves the loop to another corner rather than widen the chart. Connector labels are placed by the layout, so the screen and the Word file put them in the same place. On QS-03 the chart needs 10 columns, with 9 crossings and 25 bends.

  *Decision outcomes (2 December 2026):* two outcomes of one decision that both lead forward in the decision's own lane used to share its right corner, so their labels were drawn in the same place and only the last one showed (on EV-01 the chart read "Human error the cause? No → Justify human error"), and on AU-01 a loop label ran under a step. 31 of the 66 SOP types had one of these faults. The outcome that leads to the nearest step now keeps the right corner and the other leaves from the top or bottom corner and runs along the lane's channel. An outcome label tries each side of its line and takes the first place that covers no step and no other label, and the API refuses a layout in which a connector label covers a step or another label. The layout method is now `elk-layered+lanes-lr/2`. On screen, labels are drawn above every connector (as in print), the boxes use the measured font (Liberation Sans, metric-compatible with Arial) and the browser never re-wraps the lines the API has broken.

  *Changing roles and steps (3 December 2026):* a consultant can adjust an SOP's procedure to the client's organisation by clicking on the flowchart (no AI): give a step to another role or to a role added for the client, rename a role, or add a step in the client's own words after a step (`api/app/sop/edits.py`, `web/src/components/sop-role-edits.tsx`). The changes are one value, `procedure_edits`, applied to the procedure model after it is instantiated and before boxes are measured, so text, responsibilities and diagram stay one model; steps are renumbered and the model checks (M-01 to M-05) still apply. Approved wording never changes and no pack step can be removed; a Qualified Person's steps stay with the Qualified Person. Warnings for the reviewer: E-01 (steps given to another role: check both roles' responsibilities), E-02 (a step in the client's own wording, evidence class C), E-03 (a change that no longer fits after an answer changed, skipped). The value is recorded with the draft like an answer (so rebuilds are exact), is never accepted through a client link, and is saved to the profile of a client added in the app (per SOP type, with its added roles offered in its other SOPs).

**Spike S1 (before any build), with exit criteria.** Lay out three real procedures: deviation (§17.3), change control and complaints. Each lane style is tried in both orientations. A routing option passes if:

- no node falls outside its lane;
- edge crossings are no more than about 1.5× the flat ELK layout;
- no edge passes through a box;
- a page of up to 25 steps and 5 lanes fits A4 portrait at 9 pt minimum text;
- the layout is identical across repeated runs.

If neither C1 nor C2 passes, we fall back to the bpmn-auto-layout approach, adapted, with ELK used only for stage A.

### 18.4 Interactive rendering with React Flow

**Package choice.** Pinned in phase 1:

- `@xyflow/react` 12.12.1 (2 November 2026, MIT). Version 13 came out on 16 November 2026 with breaking changes.
- `elkjs` 0.11.1 (March 2026, EPL-2.0 only). This avoids the brand-new 0.12.2 and the deprecated 0.13.0; 0.12.x adds a GPL option to the licence.

**Building blocks:**

- **Custom node components** for each kind: task, decision, start, end, sub-process, timer badge, record icon.
- **Lanes and phase bands** as background group nodes, which are not draggable or selectable and sit behind the steps.
- **A custom edge** that draws the stored orthogonal polyline with small rounded corners. React Flow edges are SVG paths, so the stored bend points map directly.
- **Read-only by default**, with an Edit toggle for people who can draft.

**Accessibility.** React Flow supports keyboard focus and selection of nodes and edges, and lets each node carry an `ariaLabel`. Labels read like the text, for example: "Step 5.2.1, QA: Classify the deviation. Decision with 2 outcomes." The step table gives the same content in a non-graphical form for screen-reader users.

**Performance.** Procedures here have 10 to 60 nodes, far below sizes where React Flow needs special handling. Its guidance is to memoise custom node and edge components, which we will follow.

**Cross-links.** Selecting a node highlights the matching step in the document preview, and selecting a step highlights the node.

### 18.5 What editing means

Edits are split so that presentation never changes meaning:

| Edit | Example | Goes to | Effect |
|---|---|---|---|
| Presentation | Reorder lanes, switch orientation or style, collapse a sub-process, nudge a box within its lane | Diagram view | New layout; procedure text unchanged |
| Semantic | Add or remove a step, change a step's text, move a step to another lane (that is, change who does it), add an outcome, reconnect an edge | Procedure model, through validated operations | Text and diagram both change. Model checks re-run. Provenance records who changed it and when |

Dragging a box into another lane asks "Make QA responsible for step 5.3.1?" before anything changes. A new edge from a decision must name its outcome. An edit that breaks a model rule (§20.1) is refused with the reason. Every semantic edit is visible to the reviewer as "added or changed by {person}", so human additions are never mistaken for pack content.

### 18.6 Print output and page rules

- **One renderer.** The SVG renderer in the API draws both the preview image and the Word image from the stored layout, which extends the existing "one renderer" rule. React Flow is the interactive view, not the signed artefact.
- **Word.** A PNG at print resolution opens the Procedure section, on a landscape page of its own (273 × 155 mm for the chart, with its caption and key); the numbered steps follow on portrait pages, one table per phase (responsible role, step, action, and where the step leads). The SVG and the model JSON are kept with the draft's audit record. Word's own SVG embedding (`svgBlip` with a PNG fallback) can be added later; python-docx 1.2 cannot do it natively.
- **Page fit.**

  | Page | Lanes | Steps per page |
  |---|---|---|
  | A4 landscape (default) | Up to 5 (lanes as rows) | About 20 to 25 on one page |
  | A4 portrait | Up to 5 (lanes as columns) | Up to about 25 |

  A chart too wide for one landscape page at the legibility floor is cut between columns, at a phase boundary where one is close, and every page repeats the lane titles.

  Beyond these limits, the engine offers, in order:
  1. collapse sub-processes;
  2. show external parties as message markers instead of lanes;
  3. split into an overview diagram plus one diagram per phase;
  4. switch to the numbered-flowchart style, with the role printed in each box, which is EMA-like and has no lanes;
  5. the step table.
- **Legibility.** Boxes carry short labels keyed to the step numbers, as public SOP flowcharts do, and the full instruction stays in the text. Labels print at no less than 6 pt (check D-04). QS-03 prints on one landscape page at 6.4 pt; the earlier portrait layout printed at 7.4 pt but needed two pages. Text in boxes is wider than it is tall, so a left-to-right flow costs more page width per step than a top-to-bottom one costs height; one page is reached by sharing columns, not by the orientation itself. The output is black-and-white safe: meaning is never carried by colour alone. Shape and line style carry it, and colour only reinforces it.
- **Quality metrics** are recorded with each layout and shown to the author: edge crossings, bends per edge, label overflow, steps per page, lanes per page. Thresholds trigger the offers above.

### 18.7 Visual language

| Element | Shape | Line or fill | Note |
|---|---|---|---|
| Start, end | Rounded pill | Solid border; end has a heavier border | |
| Task | Rectangle, small radius | Light blue fill; step number above the label | Role implied by the lane, or printed in numbered-flowchart style |
| Decision | Diamond (or hexagon if the label is long) | Light amber fill | Outcome labels beside the corner they leave from |
| Sub-process | Rectangle with double side bars | Light lavender fill; shows the client's SOP code | |
| Timer and deadline | Clock badge on the guarded box or phase | — | Escalation edges start from it |
| Record | Small document icon on the task | — | The form ID is shown on hover and in the table |
| External lane | Lane with a dashed border | Light hatch | |
| Sequence or outcome edge | Solid line, arrow | | |
| Rework edge | Long-dash line | Routed around the outside | |
| Escalation edge | Dotted line | Its own colour, but recognisable without it | |
| Message to an external party | Thin solid line with an open arrow | | |
| Phase band | Light alternating background across all lanes | Phase title in the margin | |

Lanes use a very light alternating fill and a header with the client's title for the role. The print theme uses greys only.

### 18.8 Diagram patterns across SOPs

| Archetype | Typical diagram | Engine support |
|---|---|---|
| C Case | 4–7 lanes, triage diamond near the top, investigation path, rework loop at approval, timer and escalation, external notification lanes | Fragments F-RECORD, F-TRIAGE, F-INVESTIGATE, F-NOTIFY, F-ESCALATE, F-REVIEW-LOOP; phase bands |
| W Workflow | Parallel impact assessments (split and join), approval loop, implementation, effectiveness check | F-PARALLEL-ASSESS; join nodes laid out on one layer |
| P Periodic | A cycle that returns to "plan next period" | F-CYCLE; the return edge is drawn as a loop around the outside, not across lanes |
| L Lifecycle | Gated phases left to right | F-GATE; partitions as phase bands |
| S Status | A state diagram reads better than swimlanes | A later "state" style from the same model (phase 3) |
| T Task | One or two lanes (doer and checker), mostly linear | The numbered-flowchart style is usually better |
| G Governance | No procedure diagram | A responsibilities table instead |

---

## 19. Where the LLM is used, and where it is not

### 19.1 Task by task

| Task | Method | LLM calls per draft |
|---|---|---|
| Decide which SOPs a client needs | Rules (D-02) and the dependency graph | 0 |
| Decide which requirements apply | Decision tables | 0 |
| Interpret regulations | Design time, SME-reviewed catalogue | 0 |
| Standard wording | Approved clause library | 0 |
| Procedure steps and flow | Skeleton, rules and routes | 0 |
| Numbered procedure text | Sentence templates per node kind | 0 |
| Diagram | Layout engine and renderer | 0 |
| Responsibilities, definitions, references and records tables | Generated from model, glossary, catalogue and profile | 0 |
| Grammar (plurals, articles, lists) | Deterministic filters | 0 |
| Checks | Deterministic rules | 0 |
| **Read a consultant's notes or a client's email into answers** | LLM extraction; each value checked against the source words (existing `brief_supports`) | 1 per note |
| **Client-specific narrative**, e.g. a scope paragraph describing a site's unusual activity, or a system-specific step detail | Bounded slot (§19.2) | 0–3 per SOP, only where the pack marks a slot |
| **Revision mode: propose answers from the client's current SOP** | Existing hybrid retrieval over the client's own documents, then extraction with quotes; a person confirms each one | Batched: about 1 per question group |
| A reviewer asks "why is this clause here?" | Traceability lookup (clause → requirement → quote) | 0. Free-form regulatory questions go to the existing ask pipeline |

For one new SOP the target is **at most 5 LLM calls**, usually fewer. With no notes and no narrative slots, the target is **zero**. These are design targets to be measured in phase 1, not observed figures.

### 19.2 Slot contract

A slot is a named place in a clause where the pack allows generated text.

```yaml
slot: dev.scope.site_activity
purpose: One or two sentences describing which activities at the site the procedure covers.
inputs: [profile.sites[].activities, profile.products[].dosage_form, answers.dev.excluded_events]
max_words: 60
output_schema: {text: string, facts_used: [string]}    # facts_used must each match an input value
forbidden: [deadlines, roles not in role map, regulation names, compliance claims]
checks: [G-01 facts in inputs, G-02 numbers in inputs, G-03 no decision language,
         G-04 no regulatory claims, G-05 length, T-01 no placeholders]
on_failure: leave empty and ask the consultant to write it
```

Generated text shows as "Generated: needs acceptance" until a person accepts or rewrites it. Acceptance is recorded. The checks reuse the existing assurance validators where they apply: numbers in source, no decision language, injected text not repeated.

### 19.3 Keeping cost and compute low

- **Small inputs.** A slot receives only its declared inputs: a few hundred tokens, never whole regulations or SOPs.
- **Structured output.** JSON-schema-constrained output at temperature 0. The gateway already does this.
- **Cache.** Key: slot ID, pack version, prompt version, model ID and input hash. Unchanged inputs never trigger a second call, including across revisions.
- **Batch.** All slots of one section in one call.
- **No LLM inside loops.** Validation, layout and rendering never call it.
- **Works with the LLM off.** The draft is complete without it (principle 6).

### 19.4 The private model

Decision 3: self-host an open-weight model.

- **One gateway.** `app/llm.py` stays the only module that talks to a model. A private, OpenAI-compatible endpoint becomes another provider in it. The rule of no fallback model and the pinned model ID recorded with every call stay as they are.
- **Same model family.** The demo already uses an open-weight model (`openai/gpt-oss-120b` through Groq). The same weights can be hosted privately, so prompts and evaluations carry over. Whether a smaller model is enough for slots and extraction is a measurement, not an assumption. Hardware sizing is your decision (§25).
- **Evaluation.** A `drafting_eval` alongside `answer_eval`: per slot and extraction task, golden inputs with expected facts and forbidden content, run on every model or prompt change.

---

## 20. Validation and human review (deliverable 12)

### 20.1 Automated checks

**Blocking** checks stop generation. **Warnings** must be seen, and are recorded when overridden.

| ID | Check | Blocking? |
|---|---|---|
| **S: structure** | | |
| S-01 | Every section required for the archetype and SOP type is present | Yes |
| S-02 | No empty section; "not applicable" needs a reason | Yes |
| S-03 | Section and step numbering is continuous | Yes |
| S-04 | Control block complete: title, number, version, owner, approval roles | Yes |
| S-05 | Every attachment referenced exists, and every attachment is referenced | Yes |
| **M: procedure model** | | |
| M-01 | Exactly one start and at least one end | Yes |
| M-02 | Every node is reachable from the start, and can reach an end | Yes |
| M-03 | Decisions have at least two outcomes, each with exactly one edge and a unique label | Yes |
| M-04 | Every loop has an exit | Yes |
| M-05 | Every task and decision has a lane, and every lane is used | Yes |
| M-06 | Each sub-process calls a known SOP type through a `triggers` dependency | Yes |
| M-07 | Timers have a deadline parameter and an escalation target | Yes |
| M-08 | Every parameter used is bound to a value | Yes |
| M-09 | Every node has a basis (class plus references or parameters) or edit provenance | Yes |
| **R: roles** | | |
| R-01 | Every lane role is mapped to a client title | Yes |
| R-02 | The Responsibilities section and the lanes list the same roles | Yes |
| R-03 | Segregation rules SOD-01 to SOD-07 pass, or have a written justification where allowed (§9.3) | As in §9.3 |
| **X: across documents** | | |
| X-01 | Every reference to another SOP resolves to the client's index, or is listed as a gap | No (the gaps are listed) |
| X-02 | Shared policies render identically in every SOP of the suite (class names, deadlines) | Yes |
| X-03 | Terms are defined consistently across the suite | Warning |
| **Q: requirements and citations** | | |
| Q-01 | Every applicable requirement is met by at least one included clause or node, or its exclusion is justified | Yes |
| Q-02 | Every cited text is in force for the client's jurisdictions; drafts are labelled (reuses today's in-force check) | Yes |
| Q-03 | Every catalogue quote matches its source (pack check) | Yes, in CI |
| Q-04 | No requirement is cited outside its jurisdiction | Yes |
| **T: text** | | |
| T-01 | No placeholders (reuses today's junk pattern) | Yes |
| T-02 | Every abbreviation is defined | Warning |
| T-03 | Procedure steps are written as instructions: "should", "may", "could", "it is recommended" are flagged (EU 4.4) | Warning |
| T-04 | Sentence length and readability | Warning |
| T-05 | No "required by regulation" wording without an R or U basis | Yes |
| **G: generated text** | | |
| G-01 | Every fact used appears in the slot's inputs | Yes |
| G-02 | Every number appears in the inputs | Yes |
| G-03 | No decision language (reuses today's validator) | Yes |
| G-04 | No regulatory or compliance claims | Yes |
| G-05 | Within the length limit | Yes |
| G-06 | Accepted by a named person | Yes |
| **D: diagram** | | |
| D-01 | Layout valid: nodes inside lanes, no overlaps, edges attached correctly | Yes |
| D-02 | Quality metrics within thresholds, or an override is recorded | Warning |
| D-03 | Diagram and text match: same nodes, step numbers and roles (true by construction; checked anyway) | Yes |
| D-04 | Flowchart labels print at 6 pt or more on A4 landscape (one page when possible, otherwise cut between columns) | Warning |

### 20.2 Human review gates

| Gate | Who | What they confirm | Record |
|---|---|---|---|
| H0 Pack approval | SME | Content of a pack version: requirements, clauses, procedure, questions, defaults | E-signature, meaning "approved as drafting content"; pack hash |
| H1 Inputs confirmed | Consultant, with the client | Profile facts and every policy decision, each with its source (who decided, when) | Part of the draft record |
| H2 Draft review | Consultant, with the process owner where possible | Each generated slot accepted or rewritten; each default confirmed; coverage report and gaps reviewed; "can it be followed as written?" | Acceptances in the draft record |
| H3 Internal approval | QA or QP reviewer at the consultancy (existing `draft_review`) | The draft is fit to send to the client as a draft | E-signature with a meaning such as: "Approved internally: drafted from approved pack v…, inputs confirmed with the client, checks passed; issued to the client as a draft for their review and approval" |
| H4 Client approval | The client's authorised people, in the client's own system | The SOP itself (EU 4.3; 211.22(c), 211.100(a)) | Outside the platform. The hand-over is recorded |

What the reviewer sees:

- every paragraph marked by origin: pack clause, client answer, generated and accepted, or edited by a person;
- the coverage matrix (requirement → where it is met) and the justified exclusions;
- the defaults and whether each was confirmed;
- the diagram with step numbers;
- the check results.

### 20.3 The record

The existing design carries over unchanged. A `draft` audit entry holds:

- every input with its source;
- pack file hashes;
- rule results;
- model, layout and image hashes;
- slot texts with their acceptance;
- the check report;
- the Word file hash.

The Word file and the diagram images go into `draft_files`, which is append-only and addressed by SHA-256. `draft_review` remains the e-signature, and pack approvals become their own audit entries. Revisions keep the existing parent link.

### 20.4 Validating the platform itself

**Intended use.** The platform drafts SOPs. Its outputs become GxP documents only after the client's authorised people approve them in the client's own system.

**Draft Annex 22.** The current draft says LLMs "should not be used in critical GMP applications". In non-critical ones, "personnel with adequate qualification and training should always be responsible for ensuring that the outputs from such models are suitable for the intended use, i.e. a human-in-the-loop". Our design fits that text in three ways:

- the LLM is optional;
- every generated sentence is accepted by a named person;
- nothing generated reaches a client without consultancy approval and client approval.

Whether a client treats the tool as GxP-relevant is the client's call (A11, SME question G3). The Annex 22 text may still change (§11.3).

**Evidence to offer clients:**

- the intended use statement;
- a risk assessment: the app's FMEA (`/risk`), extended to drafting;
- validation of the deterministic engine: unit tests, pack checks, golden drafts;
- change control of packs: versions, SME approval, hashes;
- LLM evaluation results;
- the audit-trail and e-signature controls already mapped to Part 11 and Annex 11 in the README.

**Keeping packs current.** One named owner for the regulatory watch list (§11.3), checked at least quarterly (our proposal, class P). A change to a watched text opens a pack revision, and the impact index lists the drafts that cite it.

---

## 21. Fit with the existing code, data and audit trail

| Existing piece | Change |
|---|---|
| `drafting/templates/*.yaml` and the SOW path | Unchanged. SOP packs load through a separate loader (`kind: sop`) |
| Field sources (`fixed`, `register`, `entered`, `calculated`, `library`) | Add `profile`, `policy`, `rule`, `generated`, `extracted`. The `brief` input source is reused for notes |
| `when` conditions | The condition grammar of §8.3, backward-compatible |
| `evaluate()` / `render()` | SOP packs run pipeline stages 2 to 9. New block types: `control_block`, `procedure`, `step_table`, `diagram`, `roles_table`, `definitions`, `references`, `records`, `history` |
| `build_docx()` | Control block table, numbered headings, step table, embedded diagram PNG, landscape section, DRAFT stamp (the stamp already exists) |
| `generate()` | The audit payload grows as in §20.3 |
| `review_draft()` | Unchanged; a meaning text per document kind |
| `read_brief()` / `brief_supports()` | Reused to read notes into questionnaire answers |
| `drafting/registers/clients.yaml` | Gains profile layers L1–L4 for the two synthetic clients. Bluefield is a US virtual sponsor whose IMP is imported and QP-certified in GB. Kingsley is a UK sterile contract manufacturer supplying the US. Between them they exercise every rule in D-04 to D-08 |
| New `api/app/sop/` | Pack loader and checker, conditions, rules, questionnaire, procedure (model, routes, text), diagram (sizing, layout client, SVG renderer, raster), checks |
| Web | `/drafts/new` lists SOP types. The draft editor gains the questionnaire, a procedure panel (step list), a diagram view (React Flow), a coverage panel and an origin toggle. `/drafts/[seq]` shows the diagram and coverage. There is a small Node layout module (elkjs) on the web server |
| Database | No new tables for drafts: the audit log is the record and `draft_files` holds the files. Profiles and policies start in the YAML register, as today; production storage with history is decided later |
| Tests and evaluation | Condition-grammar vectors run in Python and TypeScript; unit tests for rules, model checks, text and SVG determinism; `pack_check` in CI; golden drafts; existing database test pattern for audit and signatures; `drafting_eval` for slots |

---

## 22. Build plan

**Phase 0: spikes.** Each spike has a pass or fail outcome.

| Spike | Question | Pass when |
|---|---|---|
| S1 Lane layout | Can ELK plus our lane placement produce print-quality swimlanes? | The criteria in §18.3 |
| S2 Print pipeline | SVG determinism; rasteriser choice in Python (fits the Render deployment); legibility in Word and on printed A4 | The same input gives the same bytes; 9 pt is legible on paper |
| S3 Condition grammar | Python and TypeScript evaluators | Identical results on shared vectors |
| S4 Versions and licences | Pin `@xyflow/react` and `elkjs`; review the licences (elkjs: EPL-2.0 or GPL-3.0-or-later since 0.12.0; React Flow: MIT) | Versions pinned; no licence blocker |

**Phase 1: one SOP end to end (quality risk management, GB, EU and US; decision 1).**

- Schemas, a catalogue subset and the QS-03 requirements, with quotes machine-checked against the corpus (ICH Q9(R1), ICH Q10, Annexes 1, 11 and 16). The EU GMP Chapter 1 quotes were checked against the official text, which is not yet in the corpus.
- Profile questions (L1–L4), shared risk policies (L5) and the QRM module (L6).
- Decision tables for references, computerised systems, sterile manufacture, QP certification and product availability.
- The skeleton (Appendix B.4), text generation, the swimlane diagram, checks, Word, e-signature, audit and golden tests.

*Exit criteria:*

- a consultant can produce QRM SOP drafts for both synthetic clients with zero LLM calls;
- every blocking check passes;
- the pack is `sme_review` and every draft carries the not-compliance-ready notice;
- the diagrams meet the S1 criteria.

SME approval of the pack (gate H0) waits until an SME is available.

**Implementation status (26 November 2026).** Phase 1 is built:

- **Pack** in `drafting/sop/`: QS-03, with 38 requirements, 16 quoted definitions, 27 questions and 6 decision tables. `pack_check` verifies every quote against the corpus.
- **Engine** in `api/app/sop/`: no LLM calls.
- **Layout and views:** ELK layout in `web/src/lib/sop-layout.ts`; the editor at `/drafts/sop/new`, with a live preview, a React Flow swimlane view and the checks.
- **Outputs:** Word export with the flowchart split over A4 pages; the existing draft list, detail page and e-signature review.

Revised on 27 November 2026:

- **Flowchart:** lanes as rows, read left to right, on one A4 landscape page (QS-03 at 6.4 pt), lightly coloured boxes; layouts carry schema `gxp.layout/v2` and engine `sop-engine/0.2`. Drafts made with the earlier engine show as made from a changed template: they can be read and downloaded, and a new version is generated to approve one.
- **Word document:** page header with the client, title, number, stamp and notice; footer with page X of Y; the title and document control table on the first page; a table of contents on the second page, which Word fills with page numbers when the file is opened; the content starting on the third page; tables for definitions, responsibilities, records, references and related procedures; Arial throughout (title 20 pt, sections 13 pt, phases 11 pt, body 10 pt, tables 9 pt).
- **Any client:** PQP's client library (`sop_clients`, migration 012), SOPs in progress saved per client (`/drafts/sop/s/<id>`), and 24-hour client invitations (`/respond/<token>`, outside the workspace); see decisions 11 and 12.
- **Conversational start** at `/drafts`: what the person is looking for (SOW, SOP or everything), which document, which client, then the document's own questions one at a time, with the preview beside them. Typed requests are matched by keywords, without AI. The full forms remain.
- **Tests:** `tests/test_sop.py` and `tests/test_sop_db.py`, with database tests rolled back.

Not built yet:

- semantic edits from the diagram (view-only today);
- the private LLM provider (no slot needs it yet);
- revision mode that imports a client's current SOP;
- SME approval of the pack (gate H0).

**Phase 2: the remaining SOP types, in nine batches (decision 13).** The order puts first what every client needs and what other SOPs depend on (§10), then what inspections cite most and what PQP's engagements need. Every type is eventually covered, so the order of the later batches can change.

| Batch | SOP types | Why here | Engine work it brings |
|---|---|---|---|
| 1. Quality system backbone | DC-01, DC-02, PE-01, EV-01 (with EV-02), EV-03, EV-04, QS-08 | Every client needs them, and every other SOP requires document control and training (§10.1) | Shared policies from QS-03 reused; checks X-01 to X-03; cross-references resolved against the client's SOP index; parallel impact assessment; the step-table style |
| 2. Oversight, complaints and suppliers | QS-02, QS-06, EV-06, EV-07, EV-08, AU-01, AU-02, AU-03, PE-02, DC-03 | Every client; closes the loop on batch 1 (management review, self-inspection, suppliers) | Hand-overs to outside parties (MAH, authorities, pharmacovigilance) |
| 3. Release, import and clinical supply | RL-01, RL-02, RL-03, CT-01, CT-02, CT-03, EV-10, PK-03 | PQP's QP certification and virtual-company work | The state view for status flows; GB and EU wording where Annex 13 and Regulation (EU) 2017/1569 differ |
| 4. Rest of the quality system | QS-01, QS-04, QS-05, QS-07 with AU-04, EV-12, DC-04, FE-08, PE-04 | Every client, building on batches 1 and 2 | A policy document (QS-01) as well as SOPs |
| 5. Laboratory | EV-05, LB-01, LB-02, LB-03, LB-04, LB-05 | QC laboratories and manufacturers with their own testing | |
| 6. Validation, equipment and premises | FE-01, FE-02, FE-03, FE-04, FE-05, PR-02 | Manufacturing sites and laboratories | |
| 7. Materials, production and packaging | MA-01, MA-02, MA-03, MA-04, PR-01, PR-05, PR-06, PK-01, PK-02, DC-05, DC-06, EV-09, PE-03 | Manufacturing sites; mostly task instructions, low variation and quick to build | |
| 8. Distribution | DS-01, DS-02, EV-11 (DS-03 is built inside AU-01) | Wholesalers and distributors | The EU GDP guidelines in the corpus |
| 9. Sterile and shared facilities | FE-06, FE-07, PR-03, PR-04 | Only some clients, but heavy when they apply | |

Each batch ends with its packs passing `pack_check`, golden tests for both synthetic clients, and the packs listed in the knowledge pack library for SME review.

**Batch 1 status (27 November 2026).** Built: DC-01, DC-02, PE-01, EV-01 (with EV-02), EV-03, EV-04 and QS-08, each with its requirements, questions, decision tables and procedure model in `drafting/sop/`. All eight packs pass `pack_check`; `tests/test_sop_packs.py` runs every pack for both synthetic clients (complete once policies are accepted, steps match the flowchart, steps written as instructions, flowchart on one A4 landscape page), and each pack has its own behaviour tests. Every pack is `sme_review`. What changed in the engine and the corpus to get there:

- **Sources.** EU GMP Chapters 1, 2, 4, 5 and 8, Annex 15, the EU GDP guidelines, ICH Q7 and the MHRA data integrity guidance are now in `corpus/public/`, so their quotes are checked automatically (the Chapter 1 quotes of QS-03 included). PIC/S PI 041-1 and WHO TRS 1033 Annex 4 are not kept in the repository because of their reuse terms; quotes from them are checked against the official text by hand.
- **Shared catalogues.** A pack holds, and is fingerprinted by, only the roles, sources and glossary terms it uses, so adding another SOP type does not change it, its regions or its version comparisons. Each SOP type asks for its own record system and related procedures; the client profile keeps only what every SOP shares.
- **Text.** Fixed bullet lists can be written in a pack; a procedure with more than one end names the normal one and the alternatives ("It ends when the change is closed, or when it is not approved").
- **Drafting conversation.** A typed request picks the SOP type whose title shares the most words with it.

**Batch 2 status (27 November 2026).** Built: QS-02, QS-06, EV-06, EV-07, EV-08, AU-01, AU-02, AU-03, PE-02 and DC-03. The 18 packs built so far all pass `pack_check` and `tests/test_sop_packs.py`; the behaviour specific to batch 2 is tested in `tests/test_sop_batch2_rules.py`. Every pack is `sme_review`.

- **Sources.** EU GMP Chapters 7 and 9, 21 CFR 314.81, 21 CFR 600.14 and 21 CFR Part 7 Subpart C are now in `corpus/public/`. Chapter 9 has not been revised since the guide was first published, so it has no effective date.
- **Hand-overs to outside parties.** The marketing authorisation holder, a contract giver, the authorities and pharmacovigilance have no lane of their own, because the client's SOP cannot instruct them. Each hand-over is a step of the client's own: inform, report or pass on. A complaint about an adverse event goes to the pharmacovigilance contact the client names.
- **Defaults from what the client does.** The areas self-inspection covers, the activities that are outsourced, the supplier controls and the retention periods all follow the client's organisation types and markets. Whether the client holds US drug applications or biological product licences is a fact asked by EV-08, so its US reports appear only when they apply.
- **Retention.** The record sections of the other packs refer to the client's record retention procedure; DC-03 sets the periods, including the GMP minimums where they apply.

**Batch 3 status (30 November 2026).** Built: RL-01, RL-02, RL-03, CT-01, CT-02, CT-03, EV-10 and PK-03. The 26 packs built so far all pass `pack_check` and `tests/test_sop_packs.py`; the behaviour specific to batch 3, including the client kinds and markets the two synthetic clients do not cover (EU importers, distributors and manufacturers, US-only clients), is tested in `tests/test_sop_batch3_rules.py`. Every pack is `sme_review`.

- **Sources.** Regulation (EU) 2017/1569 and the Commission's GMP guidelines for investigational medicinal products, Regulation (EU) 2016/161 (consolidated), Directive 2001/83/EC (consolidated), ICH E6(R3) and 21 CFR 312 Subparts A and D are now in `corpus/public/`, with the MHRA's import and GMP pages for clinical trials already there. EUR-Lex refuses automated downloads, so the EU texts were saved by hand. The investigational-product guideline numbers every line in its margin; its metadata says so and quote checks remove the numbers.
- **Not in the corpus, so named but not quoted.** The label particulars for trial products (Annex VI to Regulation (EU) No 536/2014; the UK Clinical Trials Regulations as amended from 28 April 2026), the US Drug Supply Chain Security Act and the GB Human Medicines Regulations. EU GMP Chapter 6 (quality control) is not in the corpus either.
- **Status flows.** Release SOPs (archetype S) get a statuses table (each status, what it means, who moves the batch on and where to) written in the pack as a fixed table, whose rows can depend on the client, alongside the same flowchart as every other SOP. A separate state diagram can follow if SMEs want one.
- **Two ways of working in one pack.** A pack can serve clients that do the work themselves and clients that rely on another company (a QP at the client's site or at a contract manufacturer; a sponsor or the manufacturer working for it). Procedure edges may carry a condition, so each kind of client gets its own path through the flowchart, and a phase left with no steps for a client hands its start or end to the nearest phase instead of leaving an empty heading.
- **GB and EU wording.** Investigational products follow Annex 13 (2010) in Great Britain and Regulation (EU) 2017/1569 with the Commission's guideline in the EU; each requirement applies only in its own market. The safety features of Regulation 2016/161 apply on the EU market only.
- **DS-03 folded into AU-01.** The self-inspection pack already covers GDP self-inspection for distributors (GDP Chapter 8 and the Responsible Person's duty in 2.2), so there is no separate DS-03 pack.

**Batch 4 status (30 November 2026).** Built: QS-01, QS-04, QS-05, QS-07 (with AU-04), EV-12, DC-04, FE-08 and PE-04. The 34 packs built so far all pass `pack_check` and `tests/test_sop_packs.py`; the behaviour specific to batch 4 is tested in `tests/test_sop_batch4_rules.py`. Every pack is `sme_review`.

- **Sources.** 21 CFR Part 11 is now in `corpus/public/`. FDA's *Data Integrity and Compliance With Drug CGMP: Questions and Answers* (December 2018) is not yet: fda.gov refuses automated downloads. When it is saved, DC-04, EV-12 and FE-08 gain its US detail (blank forms, audit trails, incidents).
- **The quality manual is a document, not a procedure.** QS-01 drafts the client's quality manual: its policy, the scope of its quality system, and a table of the quality system processes with the client's own procedure for each, or a gap. Its procedure section covers keeping the manual current.
- **One pack for inspections and client audits.** QS-07 covers AU-04: hosting a competent authority's inspection and a customer's audit follow the same steps, and a contract acceptor gets the contract-giver audit and inspection provisions.
- **Pack checks.** A fixed table's rows must have as many cells as its header has columns; the check caught an unquoted comma that split a row.

**Batch 5 status (30 November 2026).** Built: EV-05, LB-01, LB-02, LB-03, LB-04 and LB-05. The 40 packs built so far all pass `pack_check` and `tests/test_sop_packs.py`; the behaviour specific to batch 5, and the FDA data integrity guidance added to DC-04, EV-12 and FE-08, is tested in `tests/test_sop_batch5_rules.py`. Every pack is `sme_review`.

- **Sources.** EU GMP Chapter 6, the revised Annex 19 (C(2026) 4135, applying in the EU since 24 September 2026), ICH Q1 (Step 4, 17 November 2026; regional implementation pending, so ICH Q1A(R2) to Q1E remain the applied texts until then), ICH Q2(R2), ICH Q14, FDA's OOS guidance (Revision 1, 2022) and FDA's data integrity guidance (2018) are now in `corpus/public/`. The Commission and FDA files were saved by hand.
- **Annex 19 in Great Britain.** The revision applies in the EU; whether the MHRA has adopted it is to be confirmed, so a GB client's retention samples rest on EU GMP 6.14 and practice, and a US client's on 21 CFR 211.170.
- **A Quality Control role.** The laboratory SOPs give QC its own lane; a client without a laboratory maps it to whoever oversees its contract laboratories.

**Batch 6 status (30 November 2026).** Built: FE-01, FE-02, FE-03, FE-04, FE-05 and PR-02. The 46 packs built so far all pass `pack_check` and `tests/test_sop_packs.py`; the behaviour specific to batch 6 is tested in `tests/test_sop_batch6_rules.py`. Every pack is `sme_review`.

- **Sources.** These packs rest on Annex 15, EU GMP 4.29, the EU GDP guidelines (3.2) and 21 CFR 211, all already in the corpus. EU GMP Chapter 3 (premises and equipment) and FDA's process validation guidance (2011) are not in the corpus; when they are added, FE-02, FE-03, FE-05 and PR-02 gain their detail.
- **Engineering and Validation roles.** Equipment work has its own lanes; a client without its own plant maps them, and Production, to whoever oversees its contract manufacturers.

**Batch 7 status (30 November 2026).** Built: MA-01, MA-02, MA-03, MA-04, PR-01, PR-05, PR-06, PK-01, PK-02, DC-05, DC-06, EV-09 and PE-03. The 59 packs built so far all pass `pack_check` and `tests/test_sop_packs.py`; the behaviour specific to batch 7, with each pack checked for an EU-only and a US-only client, is tested in `tests/test_sop_batch7_rules.py`. Every pack is `sme_review`.

- **Sources.** EU GMP Chapters 2, 4 and 5, Annex 1 (aseptic gowning), the EU GDP guidelines (returns), Directive 2001/83/EC (labelling changes) and 21 CFR 211, all already in the corpus. No US rule on notifying supply constraints (section 506C of the FD&C Act) or on labelling changes (21 CFR 314.70) is in the corpus, so those US sides rest on practice.

**Batches 8 and 9 status (1 December 2026).** Built: DS-01, DS-02 and EV-11 (distribution), and FE-06, FE-07, PR-03 and PR-04 (sterile and shared facilities). All 66 packs of the taxonomy are now built; the behaviour specific to these two batches is tested in `tests/test_sop_batch8_9_rules.py`. Every pack is `sme_review`.

- **Sources.** The EU GDP guidelines (Chapters 2, 3, 5 and 9), Annex 1 (sections 2 and 9), EU GMP Chapter 5 (5.18 to 5.22), Annex 15 (sections 6 and 10) and 21 CFR 211, all already in the corpus. Not in the corpus: US wholesale distribution rules (21 CFR Part 205, the Drug Supply Chain Security Act), FDA's aseptic processing guidance (2004) and the EMA guideline on health-based exposure limits.
- **Applicability.** The distribution packs apply the GDP requirements to a distributor; the sterile packs apply Annex 1 only where the client makes sterile products, and say so in their scope otherwise. The Responsible Person has a lane of its own in DS-01.

**Phase 3: the client's own presentation.** Client presentation profiles (the client's Word template) and revision mode (import the client's current SOP, with quotes).

**Phase 4: the private LLM and its evaluation.** The regulatory watch workflow. A pack-authoring screen, if editing YAML proves too slow for SMEs.

---

# Part C: Open items

## 23. Assumptions register

The decisions of 26 November 2026 (§25) settle A3 (drafting only), A4 (GB, EU and US) and A9 (self-hosted open-weight model). A5 is replaced: the client and PQP consultants both answer, and each answer records who gave it. A8 keeps its page rules with swimlane as the chosen style. A12 stays open, since no SME is available yet.

| ID | Assumption | Why we believe it | How to validate | If wrong |
|---|---|---|---|---|
| A1 | Most client-to-client variation in an SOP lies in a few policy parameters, not in structure | Regulations fix the topics and envelope (§6.1); public SOPs share a section core (§6.2); procedures follow seven shapes (§5) | SME review; compare 3–5 client suites, with permission | More narrative slots and more consultant writing per client. Structure, checks and diagrams still help |
| A2 | Seven archetypes cover at least the first 20 SOP types | §5.1 and the taxonomy (§4) | SME question A2 | Add archetypes, which is cheap because they are data |
| A3 | The platform drafts; clients approve SOPs and make them effective in their own systems | Consultancy model; draft Annex 22 | You (decision 7) | The platform becomes a GxP document management system, with Part 11 and Annex 11 validation, controlled distribution and training records. That is a much larger scope |
| A4 | Wave-1 jurisdictions are GB, EU and US | The two synthetic clients need them | You (decision 2) | Rules and catalogue grow by jurisdiction |
| A5 | Consultants operate the questionnaire in wave 1 | Today's drafting roles | You (decision 5) | Client-facing screens, plus a review of the client's answers |
| A6 | Most clients impose their own SOP template | Public survey: a client's SOP-on-SOPs can prescribe headings | SME B1 | Presentation profiles move earlier (into phase 2) |
| A7 | 15 public SOPs reflect industry structure well enough for the universal sections | Consistent core across very different organisations | SME B2, with example client SOPs | Adjust the universal sections; the schema already allows this |
| A8 | Default print format: A4 landscape, lanes as rows, one page for up to 5 lanes and about 20 to 25 steps, labels at 6 pt or more | One page asked for (decision 8); 6 pt is small but legible in print | SME F2–F3; you (decisions 4 and 8) | Different page rules or a larger floor: the chart is then cut across pages |
| A9 | The private model will be smaller or slower than hosted frontier models | Typical private hosting | You (decision 3); `drafting_eval` | If it is stronger, more slots become possible, still checked |
| A10 | Packs cite in-force texts only; the EU drafts are shown as "upcoming" | They are drafts (§11.3) | SME E5 | Earlier pack revisions |
| A11 | SOP drafting with human acceptance is a non-critical GMP use in draft Annex 22's terms | Outputs have no effect until a person approves them | SME G3; clients' QA | Validation evidence for the platform grows |
| A12 | An SME can review packs (a few hours per SOP type) and answer §24 | Needed for H0 | You (decision 6) | Packs stay "sme_review"; drafts carry a "content not SME-approved" banner, like synthetic corpus files |
| A13 | Swimlane flows suit archetypes C, W, P, L and T; status flows need a state view | §18.8 | SME F1 | Change view defaults |
| A14 | English only in wave 1 | Corpus and clients | You | Translation of the clause library, SME-approved |
| A15 | ELK plus our lane placement gives print-quality swimlanes | §18.3 | Spike S1 | Fall back to the bpmn-auto-layout approach, with ELK for ordering only |

---

## 24. Questions for a pharmaceutical SME (deliverable 14)

Each question names what it unblocks. They are grouped so that they can be sent as one questionnaire.

**A. Taxonomy and scope**

1. **A1.** Which SOP types do clients ask for most, by client type (virtual sponsor, contract manufacturer, importer or QP site, distributor)? A top ten for each would set the build order.
2. **A2.** Do the seven archetypes (§5.1) hold? Which SOPs do not fit?
3. **A3.** Where do you draw the boundaries between deviation, nonconformance, OOS, complaint and incident? One SOP or several?
4. **A4.** For a virtual company with no manufacturing, what is the minimum SOP suite you would defend at an inspection?
5. **A5.** What build order do you recommend for a new QMS? Is document control always first?
6. **A6.** Is the lifecycle in §3 accurate for your engagements? What is missing?

**B. Document structure and conventions**

7. **B1.** How often do clients impose their own template? Which header fields vary most?
8. **B2.** Do the universal sections (§6.3) match manufacturing SOPs you see? Is anything missing, such as safety or materials?
9. **B3.** Should a flowchart sit in the body or in an appendix? Do clients treat it as controlled content needing its own approval?
10. **B4.** Language rules: "shall", "must" or "will"? UK or US spelling?
11. **B5.** Review intervals: 2, 3 or 5 years? Have you seen an inspector challenge an interval?

**C. Policy decisions and defaults**

12. **C1.** Which policy decisions do clients usually not have answers to? What defaults do you recommend?
13. **C2.** Your recommended classification scheme: levels, criteria and examples. The same scheme for deviations and complaints?
14. **C3.** Recommended deadlines (record, notify, investigate, close, extend), and how you justify them.
15. **C4.** Planned deviations: acceptable, and under what controls? Or always temporary change control?
16. **C5.** Batch release with an open deviation: when is it acceptable, in your and a QP's view (Annex 16 §3)?
17. **C6.** Effectiveness checks: always for a CAPA? What criteria and timing?
18. **C7.** Change types: temporary, emergency, like-for-like. How should each be handled?
19. **C8.** Who should be allowed to classify a deviation: QA only, or QA with the area?
20. **C9.** What justification do you require when human error is the conclusion (EU 1.4(xiv))?

**D. Roles**

21. **D1.** Is the role catalogue (§9.1) complete? Which titles do clients commonly use?
22. **D2.** Which segregation rules do you enforce? Author not approver? Investigator not approver?
23. **D3.** In a small company, which roles can be combined, and which never?
24. **D4.** Which SOPs require QP sign-off or QP notification in GB and the EU?
25. **D5.** For contract manufacturers: what notification deadlines do quality agreements typically set?

**E. Regulatory interpretation**

26. **E1.** EU 8.15 reporting: who reports, and on what internal timeline? How do the contract manufacturer and the MAH split it?
27. **E2.** How do you build the US 3-working-day Field Alert clock into deviation, OOS and complaint SOPs?
28. **E3.** Which differences between GB, the EU and Northern Ireland matter for SOPs? What is the GB legal status of the 2022 Annex 1?
29. **E4.** Which SOP deficiencies do inspectors find most often? Which public data do you trust for this?
30. **E5.** The EU drafts (Chapter 4, Annex 11, Annex 22): prepare clients now, or wait for adoption?
31. **E6.** How should microbiology OOS, and OOS outside stability testing, be handled (EU 6.35 versus 6.7 and 6.9; scope of the FDA guidance)?

**F. Procedures and diagrams**

32. **F1.** Are the fragments (§17.4) complete? Which SOPs need parallel paths or state views?
33. **F2.** Which diagram style do clients prefer: swimlane or numbered flowchart, vertical or horizontal? Must they print in black and white?
34. **F3.** How complex can a diagram get before it must be split?
35. **F4.** Should diagrams show deadlines and records, or only the text?

**G. Review and trust**

36. **G1.** What is on your SOP review checklist? Each item could become an automated check.
37. **G2.** What evidence would make you trust an engine-drafted SOP?
38. **G3.** Do clients treat an SOP drafting tool as GxP-relevant, needing supplier assessment or validation? What would they ask the consultancy for?
39. **G4.** Who should approve packs, and how often should they be reviewed?

**H. Methodology**

40. **H1.** Does the consultancy have a standard SOP suite, templates or a clause library that could be loaded (restricted handling, §13)?
41. **H2.** Which lessons from past inspections and remediations should become rules?
42. **H3.** Is there an interview checklist for gathering facts for an SOP?

---

## 25. Decisions

Recorded on 26 November 2026.

| # | Decision | Chosen | What it changes |
|---|---|---|---|
| 1 | First SOP to build end to end | **Quality risk management (QS-03)** | Phase 1 builds QS-03 (Appendix B). Deviation management moves to phase 2 with CAPA, change control and document control. QRM's scales, acceptance criteria and formality levels become the first shared policies (L5) that later SOPs reuse |
| 2 | Jurisdictions | **GB, EU and US** | Requirements, rules and references cover the three; WHO later |
| 3 | LLM | **Self-host an open-weight model** | `app/llm.py` gains a provider for a private OpenAI-compatible endpoint (§19.4). Phase 1 needs no LLM call |
| 4 | Diagram format | **Swimlane** | Swimlane is the default style. The numbered flowchart and the step table remain fallbacks for pages that cannot fit (§18.6) |
| 5 | Who answers the questionnaire | **The client and PQP consultants** | Every answer records who gave it: client or consultant, with an optional note. A policy decision given by a consultant shows as "proposed by consultant, client to confirm" and is listed for the reviewer (§7.3) |
| 6 | SME access | **None yet** | The working rules below apply until an SME is available |
| 7 | Platform boundary | **Drafting only:** generate, review and export SOPs. Clients approve them in their own systems | Assumption A3 is settled |
| 8 | Flowchart orientation and page (27 November 2026) | **Left to right, lanes as rows, one A4 landscape page, lightly coloured boxes** | Layout stage B shares columns to fit one page (§18.3); the legibility floor is 6 pt (D-04); the chart is cut between columns only when one page cannot hold it |
| 9 | How drafting starts (27 November 2026) | **A conversation:** what are you looking for (SOW, SOP, all), then the document's own questions | The questions come from the templates and packs; no LLM call drives the conversation. Reading a pasted client request for an SOW stays an optional AI step whose values are shown for checking |
| 11 | Who may prepare SOPs, and for whom (27 November 2026) | **Anyone at PQP who drafts, for any client in the library or a new one.** SOPs only; statements of work keep the engagement rule | The consultant first names the client: from the library, or new. A new client is added by one PQP person and can be used at once: there is no second-person confirmation for now, and roles may come later (revised on 27 November 2026; migration 014). Each SOP generated for a client saves the company facts it used into the client's profile, recorded in the audit log, and the next SOP for that client starts from them. Every SOP in progress is saved and tied to its client for good (`sop_sessions`), every change names the client on screen and is refused for any other, and prefilled values come only from the same client's profile or the pack's public suggestions |
| 12 | The client's part (27 November 2026) | **The consultant sends chosen questions with a 24-hour link** (copied into their own email) | The client sees only those questions, saves as it goes, and sends them; it then sees only "Your SOP is being prepared. PQP will present the final SOP." Its answers return to the consultant marked as given by the client. Only the link's hash is stored; creating clients, confirming them, sending links and the client's answers are in the audit log |
| 13 | Order of the remaining SOP types (27 November 2026) | **Nine batches, most crucial first, starting with the quality system backbone; every type is eventually covered** | §22 lists the batches. Investigation (EV-02) is built inside the deviation pack, GDP self-inspection (DS-03) inside the self-inspection pack (30 November 2026), and QS-07 and AU-04 share one pack, so the 69 types become 66 packs. QS-01, a policy document, stays in scope because the engine will later draft documents other than SOPs and SOWs |
| 10 | SOP document layout (27 November 2026) | **Document control table, table of contents, tabular definitions and lists, one type hierarchy; the procedure section opens with the flowchart and gives the steps as a table per phase** | The same blocks drive the preview and the Word file. The client's own Word template (presentation profiles) stays in phase 3 |

**Working rules until an SME is available:**

- **Public knowledge only.** Packs are built from public regulatory texts. Every quote is checked against the official text, automatically where the text is in the corpus.
- **Synthetic client data for testing.** Use only the two synthetic clients (Bluefield, Kingsley) and their profiles.
- **Unverified assumptions are marked.** Every default and practice-based clause carries its evidence class (P or A), and the reviewer sees the list.
- **Packs stay pending.** Packs keep the status `sme_review`, which is recorded with every draft. Nothing is marked approved until an SME signs gate H0.
- **No compliance claims.** Every draft carries the notice "Draft for consultant review: generated from a knowledge pack that is not yet SME-approved. Not a compliance-ready document." It appears in the preview, in the Word header and in the audit record. No wording says the SOP is compliant.

---

## Appendix A: Sources

How each source was checked:

- **OP**: official publication read on 26 November 2026.
- **C**: copy in `corpus/public/`, read locally.
- **S**: seen only through search summaries, because the publisher blocks automated access. Wording to be confirmed.
- **TOC**: only the public table of contents was read.

**EU, PIC/S and UK**

| Source | Version and status | Check | URL |
|---|---|---|---|
| EudraLex Vol. 4 Part I, Chapter 1, Pharmaceutical Quality System | In force since 31 Jan 2013 | OP | health.ec.europa.eu/system/files/2016-11/vol4-chap1_2013-01_en_0.pdf |
| Chapter 2, Personnel | In force since 16 Feb 2014 | OP | health.ec.europa.eu/document/download/11f4f8e6-a6e9-4897-afe3-f21e1dc56cb8_en?filename=2014-03_chapter_2.pdf |
| Chapter 4, Documentation | In force since 30 Jun 2011 | OP | health.ec.europa.eu/document/download/104b3eb8-81a7-4858-9419-cb06562adb66_en?filename=chapter4_01-2011_en.pdf |
| Chapter 5, Production | In force since 1 Mar 2015 | OP | health.ec.europa.eu/document/download/4a1fdb4f-6f6f-49c4-b264-8056e5bbe078_en?filename=chapter_5.pdf |
| Chapter 6, Quality Control | In force since 1 Oct 2014 | OP | health.ec.europa.eu/document/download/c74c8720-27bf-4252-808f-d65a206a90bb_en?filename=2014-11_vol4_chapter_6.pdf |
| Chapter 7, Outsourced Activities | In force since 31 Jan 2013 | OP | health.ec.europa.eu/document/download/58b5106a-cf6f-4352-9dca-1caf5d27d97e_en?filename=vol4-chap7_2012-06_en.pdf |
| Chapter 8, Complaints, Quality Defects and Product Recalls | In force since 1 Mar 2015 | OP | health.ec.europa.eu/document/download/b1eb2292-cb0d-4e3f-aea9-e3fe79faf6e3_en?filename=2014-08_gmp_chap8.pdf |
| Chapter 9, Self Inspection | In force | OP | health.ec.europa.eu/document/download/07195808-d02e-4d7a-b8f4-f84a83278b62_en?filename=cap9_en.pdf |
| Annex 1 (2022), 11 (2011), 13 (2010, GB), 16 (2015), Part IV ATMP (2017) | As in `corpus/SOURCES.md` | C | See `corpus/public/*.meta.yaml` |
| Annex 15, Qualification and Validation | In force since 1 Oct 2015 | OP | health.ec.europa.eu/document/download/7c6c5b3c-4902-46ea-b7ab-7608682fb68d_en?filename=2015-10_annex15.pdf |
| Draft Chapter 4, draft Annex 11, draft Annex 22 | Consultation 7 Jul to 7 Oct 2025; still drafts | OP (Chapter 4), C (Annex 22) | health.ec.europa.eu/consultations/stakeholders-consultation-eudralex-volume-4-good-manufacturing-practice-guidelines-chapter-4-annex_en |
| EMA GMDP Inspectors Working Group 3-year work plan | Published 23 Mar 2026 (final text target Q4 2026) | OP | ema.europa.eu/en/documents/other/3-year-work-plan-inspectors-working-group_en.pdf |
| EMA Annex 22 workshop report (EMA/156789/2026) | Workshop of 30 Jun 2026 | OP | Referenced by its document number |
| EU GDP Guidelines (2013/C 343/01) | OJ C 343, 23 Nov 2013 | OP | health.ec.europa.eu/system/files/2016-11/2013_c343_01_en_0.pdf |
| Commission Directive (EU) 2017/1572 (Articles 6, 7, 9, 12, 13, 14) | In force | S | eur-lex.europa.eu/eli/dir/2017/1572/oj/eng |
| PIC/S GMP Guide PE 009-18 | In force 24 Sep 2026 | OP | picscheme.org/en/publications |
| PIC/S PI 041-1, Data Management and Integrity | In force 1 Jul 2021 | OP | picscheme.org/docview/4234 |
| MHRA "GXP" Data Integrity Guidance and Definitions, Rev. 1 | March 2018 | OP | gov.uk/government/publications/guidance-on-gxp-data-integrity |
| MHRA GMP and GDP page; Guidance Note 5 | Page dated 13 May 2024 | OP | gov.uk/guidance/good-manufacturing-practice-and-good-distribution-practice |
| MHRA Inspectorate blog, Annex 1 interpretation | 16 Nov 2026 | OP | mhrainspectorate.blog.gov.uk/2026/11/16/understanding-annex-1-a-harmonised-approach-to-interpretation/ |
| MHRA IMP import and clinical-trial GMP pages | 2025–2026 | C | `corpus/public/MHRA-*.md` |

**United States**

| Source | Version and status | Check | URL |
|---|---|---|---|
| 21 CFR Part 211 | eCFR, 18 Nov 2026 | C | `corpus/public/US-CFR-211_v2026-11-18.md` |
| 21 CFR Part 11 | eCFR, current | OP (paraphrased where long) | ecfr.gov/current/title-21/chapter-I/subchapter-A/part-11 |
| 21 CFR Part 7, Subpart C (recalls) | eCFR, current | OP | ecfr.gov/current/title-21/chapter-I/subchapter-A/part-7/subpart-C |
| 21 CFR 314.81(b)(1) (Field Alert Report) | eCFR, current | OP | ecfr.gov/current/title-21/chapter-I/subchapter-D/part-314/subpart-B/section-314.81 |
| 21 CFR 600.14 (biological product deviation reports) | eCFR, current | OP | ecfr.gov/current/title-21/chapter-I/subchapter-F/part-600/subpart-B/section-600.14 |
| Quality Systems Approach to Pharmaceutical CGMP Regulations | Sep 2006 | OP | fda.gov/media/71023/download |
| Data Integrity and Compliance With Drug CGMP: Q&A | Dec 2018 | OP | fda.gov/media/119267/download |
| Investigating OOS Test Results for Pharmaceutical Production | Rev. 1, May 2022 | OP | fda.gov/media/158416/download |
| Compliance Program 7356.002, Drug Manufacturing Inspections | 16 Sep 2022 | OP | fda.gov/media/75167/download |
| Contract Manufacturing Arrangements for Drugs: Quality Agreements | Nov 2016 | OP | fda.gov/media/86193/download |
| Initiation of Voluntary Recalls Under 21 CFR Part 7, Subpart C | Mar 2022 | OP | fda.gov/media/123664/download |
| Quality Management System Regulation (devices; boundary only) | Effective 2 Feb 2026 | OP | fda.gov/medical-devices/postmarket-requirements-devices/quality-management-system-regulation-qmsr |
| Computer Software Assurance for Production and Quality Management System Software (devices; boundary only) | Final, 3 Feb 2026 | OP | fda.gov/media/188844/download |

**ICH and WHO**

| Source | Version and status | Check | URL |
|---|---|---|---|
| ICH Q7, GMP for APIs | Step 4, 10 Nov 2000 | OP | database.ich.org/sites/default/files/Q7%20Guideline.pdf |
| ICH Q9(R1), Quality Risk Management | Step 4, 18 Jan 2023; EU effective 26 Jul 2023 | C | `corpus/public/ich-q9r1.pdf` |
| ICH Q10, Pharmaceutical Quality System | Step 4, 4 Jun 2008 | C | `corpus/public/ich-q10.pdf` |
| ICH Q12, Lifecycle Management | Step 4, 20 Nov 2019 | OP | database.ich.org/sites/default/files/Q12_Guideline_Step4_2019_1119.pdf |
| ICH Q2(R2) and Q14 | Step 4, 1 Nov 2023; EU effective 14 Jun 2024 | OP | database.ich.org/sites/default/files/ICH_Q2%28R2%29_Guideline_2023_1130.pdf |
| ICH E6(R3) | Step 4, 6 Jan 2025 (EU 23 Jul 2025); Annex 2 EU effective 15 Jan 2027 | OP | ema.europa.eu/en/scientific-guidelines/ich-e6-good-clinical-practice |
| ICH Q1 consolidated stability (work plan) | Step 4 targeted Nov 2026; not confirmed | OP | database.ich.org/sites/default/files/ICH52_Q1_EWG_WorkPlan_2026_0318.pdf |
| WHO TRS 986 Annex 2, GMP main principles | 2014; current | OP | who.int/publications/m/item/trs986-annex2 |
| WHO TRS 1033 Annex 4, Guideline on data integrity | 2021 | OP | who.int/publications/m/item/annex-4-trs-1033 |

**Public SOP examples (structure survey, §6.2)**

| Organisation and document | Version | URL |
|---|---|---|
| EMA SOP/EMA/0039, Assignment of SME status | Effective 6 May 2025 | ema.europa.eu/en/documents/sop/standard-operating-procedure-assignment-micro-small-or-medium-sized-enterprise-status_en.pdf |
| EMA SOP/EMA/0101, Competing interests of Agency employees | Effective 1 Jun 2023 | ema.europa.eu (SOP library) |
| EMA SOP/INSP/2020, Co-ordination of GCP inspections | Effective 27 Sep 2012 (archived) | ema.europa.eu/en/documents/sop/standard-operating-procedure-co-ordination-gcp-inspections_en.pdf |
| FDA CBER SOPP 8001.2 | Version 4, effective 15 Oct 2025 | fda.gov/media/109178/download |
| FDA CDER MAPP 4000.1 Rev. 6, Developing and Issuing MAPPs | Effective 10 Sep 2021 | fda.gov/media/71699/download |
| WHO/EVM model SOP EVM-SOP-E1-01, plus SOP writing guide | Version 1 (2011), in the 2013 manual | who.int/publications/m/item/model-evm-sop-manual |
| Gloucestershire Hospitals NHS FT, SOP 16, Managing MHRA Inspection | v4.0, 2026 | gloshospitals.nhs.uk/documents/25372/SOP_16_-_MHRA_Inspection_preparation_v4.0.pdf |
| NHS Fife, SOP27, Preparing for an MHRA inspection | v2, 2018 | nhsfife.org/media/33756/sop27-preparing-and-participating-in-a-mhra-inspection-v2-final.pdf |
| Cardiff and Vale UHB / Cardiff University, UHB545 | v1.0, 2025 | cavuhb.nhs.wales (research and clinical trials policies) |
| St George's, JRESGOVSOP0052 | v1.0, 2021 | staff.sgul.ac.uk (JRES governance SOPs) |
| Duke APBMT Clinical Quality Program, COMM-PAS-013, -015, -026, -027, -028 (deviations, CAPA, document control, procedure development, procedure management) | Rev. 01, 1 Jul 2025 | web.emmes.com/study/duke/SOP/Common%20Quality/ |
| ISO 10013:2021, Guidance for documented information | Table of contents only | TOC (din.de) |

**Diagram technology**

| Source | Fact used | URL |
|---|---|---|
| kieler/elkjs issue #327 | ELK Layered "doesn't support swim lanes"; INCLUDE_CHILDREN affects crossings only | github.com/kieler/elkjs/issues/327 |
| ELK option reference and blog (2023, 2025) | Partitioning semantics; interactive strategies; the fixed algorithm does not route | eclipse.dev/elk/reference.html |
| elkjs releases | 0.12.2 (25 Nov 2026); licence EPL-2.0 or GPL-3.0-or-later since 0.12.0; 0.13.0 marked deprecated | github.com/kieler/elkjs |
| React Flow docs | Sub-flows, custom edges, accessibility, ELK example, v13 migration | reactflow.dev |
| bpmn-io/bpmn-auto-layout docs/LAYOUT.md | A constrained layered layout with lanes as bands | github.com/bpmn-io/bpmn-auto-layout |
| python-docx 1.2.0 | No native SVG support | github.com/python-openxml/python-docx |

---

## Appendix B: Phase 1 SOP, quality risk management (QS-03)

### B.1 Why it suits the first build

- **Every organisation type needs it.** EU GMP 1.12–1.13 and ICH Q9(R1) apply to all.
- **It creates the shared layer first.** Its policies are the risk scales, acceptance criteria and formality levels. They are exactly the shared policies (L5) that deviation, change control and CAPA reuse in phase 2.
- **Its quotes can be machine-checked.** Its main sources are in the corpus: ICH Q9(R1), ICH Q10, Annexes 1, 11 and 16.
- **The trade-off.** It exercises formality routes, three loops (re-assessment, re-acceptance, periodic review) and a five-lane diagram. It does not exercise external reporting branches; deviation management does that in phase 2.

### B.2 References by jurisdiction

| Applies to | Source | What it says | Class |
|---|---|---|---|
| All | ICH Q9(R1), Step 4, 18 Jan 2023 (in the corpus) | The QRM process (4.1–4.6), formality (5.1), risk-based decisions (5.2), subjectivity (5.3), product availability (6.1), definitions (7) | Guidance, adopted in every region we cover (U) |
| All | ICH Q10 1.6.2 (in the corpus) | "Quality risk management is integral to an effective pharmaceutical quality system." | U |
| EU, GB | EU GMP 1.12–1.13 | QRM is "a systematic process for the assessment, control, communication and review of risks"; the "level of effort, formality and documentation … is commensurate with the level of risk" | R |
| EU, GB, if GxP computerised systems are used | Annex 11 §1 (in the corpus) | "Risk management should be applied throughout the lifecycle of the computerised system…" | R |
| EU, GB, sterile manufacture | Annex 1, introduction and 2.2 (in the corpus) | "QRM applies to this document in its entirety"; processes, equipment and facilities managed in accordance with QRM principles | R |
| EU, GB, sites where a QP certifies | Annex 16 3.1 (in the corpus) | The impact of an unexpected deviation is assessed by a QRM process before certification | R |
| US | 21 CFR 211 (in the corpus) | **Contains no QRM provision.** The word "risk" does not occur in Part 211 | — |
| US | FDA guidance "Q9(R1) Quality Risk Management", final, May 2023 (docket FDA-2022-D-0705) | ICH Q9(R1) issued as FDA guidance: recommended, not required | Guidance |

So for a US-only client, the SOP must never say QRM is "required by 21 CFR 211". Check T-05 enforces this.

### B.3 Sections

1. Purpose
2. Scope: where QRM is applied, from the client's choices among the ICH Q9(R1) Annex II areas
3. Responsibilities, generated from the lanes
4. Definitions: ICH Q9(R1) section 7, quoted with source
5. Procedure, generated (B.4)
6. Formality levels: Table 2, client policy, with the ICH Q9(R1) 5.1 factors
7. Risk scales: Table 3, client policy
8. Risk levels, acceptance and review frequency: Table 4, client policy
9. Risk management tools: the client's selection from the ICH Q9(R1) Annex I list
10. Managing subjectivity: ICH Q9(R1) 5.3 plus the client's measures
11. Product availability risks: ICH Q9(R1) 6.1, included for manufacturers and MAHs or by choice
12. Records
13. References
14. Training
15. Revision history
16. Appendix: flowchart

### B.4 Procedure skeleton

**Lanes:** Initiator · Decision maker · QRM lead · Risk assessment team · Quality assurance.

**Phases:** Initiate · Assess · Control · Document and communicate · Review.

"Q9" means ICH Q9(R1).

| # | Lane | Kind | Text | Basis |
|---|---|---|---|---|
| 1 | Initiator | start | Need for a quality risk assessment identified | Q9 4.6 (planned and unplanned events) · C: where QRM applies |
| 2 | Initiator | task | Raise a QRM request in {system}: state the problem or risk question and the assumptions | Q9 4.2 |
| 3 | Decision maker | task | Appoint a QRM lead and team; agree resources, timeline, deliverables and the level of decision-making | Q9 4.1, 4.2 |
| 4 | QRM lead | decision | Decide the level of formality (Table 2) → routes *standalone* or *embedded* | Q9 5.1; EU 1.13(ii) · C: levels |
| 5a | QRM lead | task (standalone) | Assemble background information and data on the potential hazard, harm or human health impact | Q9 4.2 |
| 5b | Initiator | task (embedded) | Assess and control the risk within the originating quality record, using the method in Table 2 | Q9 5.1 (lower formality) |
| 6 | Team | task | Identify hazards: what might go wrong, including risks to product availability *(when B.3 item 11 applies)* | Q9 4.3; 6.1 |
| 7 | Team | task | Analyse each risk: rate severity and probability (and detectability where used) on the scales in Table 3 | Q9 4.3, 5.3 |
| 8 | Team | task | Evaluate each risk against the risk levels and acceptance criteria in Table 4 | Q9 4.3 |
| 9 | Team | decision | Is the risk at an acceptable level? *No* → 10 · *Yes* → 13 | Q9 4.4 |
| 10 | Team | task | Define risk reduction measures | Q9 4.4 |
| 11 | Initiator | sub-process | Implement the measures under change control or CAPA | Q9 4.4 · dependency on EV-04 and EV-03 |
| 12 | Team | task | Re-assess the residual risk and any new risks the measures introduce → back to 8 (`rework`) | Q9 4.4 |
| 13 | Decision maker | decision | Accept the residual risk? *No* → 10 (`rework`) · *Yes* → 14 | Q9 4.4, 5.2 · C: who may accept (Table 4) |
| 14 | QRM lead | task | Record the outcome and the rationale for each decision, as Table 2 requires for the level of formality | Q9 4.5; EU 1.13(ii) |
| 15 | QA | task (*cond.*) | Review and approve the QRM record (when the client's policy requires QA approval) | C |
| 16 | QRM lead | task | Communicate the outcome to {recipients} | Q9 4.5 |
| 17 | QRM lead | task | Enter the risk in the risk register with a review date set by its risk level (Table 4) | Q9 4.6 · C |
| 18 | QRM lead | task | Review the risk at each review event or review date | Q9 4.6 |
| 19 | QRM lead | decision | Has the risk or its acceptability changed? *Yes* → 6 (`rework`) · *No* → 20 | Q9 4.6 |
| 20 | QRM lead | end | Risk accepted and under review | — |

### B.5 Questions

**Shared policies (L5).** Every default is labelled industry practice (P) and "not SME-validated". The client must confirm it before generation.

| Question | Offered default |
|---|---|
| Severity scale | 3 levels with descriptors |
| Probability scale | 3 levels |
| Is detectability used? Its scale | No |
| Risk levels: rule, acceptability, who may accept residual risk, review frequency | Score bands Low, Medium, High; acceptance by QRM lead, Head of Quality and senior management respectively; review every 3, 2 and 1 years |
| Formality levels: name, when used, method and documentation, route | Level 1 embedded; Level 2 standalone |

**Module questions (L6):**

- Where QRM applies (defaults from ICH Q9(R1) Annex II, plus contamination control for sterile and computerised systems where used)
- Tools allowed (the ICH Q9(R1) Annex I list)
- Who may raise a request
- Whether QA approves QRM records: all, standalone only, or none
- Who is told of the outcome
- Risk register system
- Whether product availability risks are included (default yes for manufacturers and MAHs)
- Subjectivity measures (ICH Q9(R1) 5.3, plus practice)

### B.6 Waiting for an SME

The default scales, descriptors and bands; the review frequencies; whether QA approves every QRM record; and the tools expected at each formality level. Until an SME reviews them, the pack stays `sme_review` and every draft carries the notice in §25.
