# Knowledge pack library: requirements

**Date:** 27 November 2026
**Status:** draft for review. Decisions taken are recorded in section K; open points are in section L.
**Related:** [sop-drafting-engine.md](sop-drafting-engine.md) (design of the SOP drafting engine and its knowledge packs; gate H0, SME approval of a pack).

## Purpose

A library, inside PQP's workspace, of every document template ("knowledge pack") that needs approval
from a subject-matter expert (SME) before PQP relies on it: SOP packs, statement-of-work templates, the
audit pack, the core training topics, and later QP release packs and other document types. SMEs review each pack
through a worked example and the questions it asks, give feedback, upload reference templates, and
approve it. PQP improves and standardises its templates from that feedback.

## Terms

| Term | Meaning |
|---|---|
| Knowledge pack (pack) | Everything needed to draft one kind of document: structure and standard wording, the questions asked, decision rules, procedure model, cited requirements |
| Pack version | One fixed state of a pack, identified by a version number and a fingerprint (SHA-256) |
| Worked example | The complete document generated from a pack version for a fictional client |
| SME | Subject-matter expert who reviews and approves packs |
| Reference template | A document an SME uploads as a model for improving a pack |
| Region | A regulatory region a pack covers: Great Britain (GB), European Union (EU), United States (US) |
| Region-specific content | Content of a pack that applies only to some regions (for example a requirement from 21 CFR Part 211, or a scope sentence shown only under EU GMP Annex 1) |

## A. Library and search

- **LIB-01** The system shall list every knowledge pack in one library, whatever its document type.
- **LIB-02** For each pack the library shall show: title, document type, area (for SOPs, from the SOP taxonomy), current version, approval status per region, regions covered, author of the last change, date of the last change and date of the last SME decision.
- **LIB-03** Users shall be able to search packs by words in their title, summary and content.
- **LIB-04** Users shall be able to filter packs by document type, area, approval status, region and date of last review, and to combine these filters.
- **LIB-05** The approval status of a pack version, for each region it covers, shall be one of: *Draft*, *In SME review*, *Changes requested*, *Approved*, *Superseded*.
- **LIB-06** All PQP staff shall be able to see the library.

## B. What a pack shows

- **PACK-01** Each pack shall show its template: sections, standard wording and the gaps that answers fill.
- **PACK-02** Each pack shall show a worked example: the complete document generated for a fictional client, on screen and as a Word file. Where the pack covers several regions, a worked example shall be available for each region.
- **PACK-03** Each pack shall show every question asked to build the document, with its help text, its offered default and that default's evidence class, and the conditions under which it is asked.
- **PACK-04** Each pack shall show the regulatory requirements it cites, with the verified quote, its source and the regions it applies to.
- **PACK-05** A worked example shall be marked as fictional and shall never contain real client data.
- **PACK-06** Each item of a pack (section, wording block, question, procedure step, definition, requirement) shall show the regions it applies to: all regions, or the named ones.

## C. Roles

- **ROLE-01** For now, any PQP staff member may act as an SME.
- **ROLE-02** The same person may write feedback, request changes, accept changes and approve the same pack version. Every one of these actions shall be recorded in the audit log (section H).

## D. Feedback

- **FB-01** An SME shall be able to attach feedback to a specific item of a pack (section, wording block, question, procedure step, definition, cited requirement) or to the pack as a whole.
- **FB-02** Each feedback item shall record its author, time, pack version and the item it refers to. Its text shall not change after it is posted.
- **FB-03** Feedback may include instructions about wording, including proposed replacement text.
- **FB-04** Each feedback item shall have a status: *Open*, *Accepted*, *Not accepted* (with a reason), *Resolved in version N*.
- **FB-05** A new pack version shall show, against each feedback item, whether and how it was resolved.

## E. Reference templates

- **REF-01** An SME shall be able to upload one or more reference templates to a pack, each with a note on what to take from it.
- **REF-02** Reference templates are confidential: only PQP staff may open them, and they shall never be shown to clients.
- **REF-03** Wording from a reference template shall never be copied into a pack automatically. Any change based on one is made through section I and accepted by a person.
- **REF-04** Reference templates shall be kept with the pack for auditability. A reference template shall be deleted only by an explicit delete action that records who deleted it, when and why. The record that the file existed, including its fingerprint (SHA-256), shall be kept after deletion.
- **REF-05** Reference templates may be Word or PDF files. There is no size limit for now.
- **REF-06** Only PQP's private, self-hosted LLM may read reference templates. Until it is running, suggestions from reference templates are switched off; reference templates can still be uploaded and read by people.

## F. Versions and changes

- **VER-01** Every change to a pack shall create a new version, with a version number, a summary of the change and its author.
- **VER-02** The system shall show the differences between any two versions of a pack: wording, questions, rules, procedure steps and requirements.
- **VER-03** SMEs shall not edit a live pack directly. Changes are made through section I and reviewed as a new version.
- **VER-04** For each new version, the system shall determine which regions its changes affect. A change to region-specific content affects only the regions that content applies to; a change to content that applies to all regions affects every region.
- **VER-05** When a new version is approved, every draft and issued document built from an earlier version shall be flagged as needing an update, with the changes that apply to its client's regions.

## G. Approval

- **APP-01** A pack version shall need one SME approval for each region it covers.
- **APP-02** An approval or a "changes requested" decision shall be an electronic signature: the person re-enters their password and states the meaning of the decision. It shall be recorded with their name, the time, the pack version, that version's fingerprint and the regions decided.
- **APP-03** An SME may approve some regions of a pack version and not others.
- **APP-04** When a new version changes only content for some regions (VER-04), the approvals of the regions it does not affect shall carry over to the new version, and only the affected regions shall return to *In SME review*. Every carried-over approval shall be recorded, with the version it was given on.
- **APP-09** A change to content shared by all regions shall be reviewed once: a single SME decision covers every region the pack covers.
- **APP-05** Consultants may generate drafts from a pack version that is not approved for the client's regions. Each such draft shall carry the notice "Draft for consultant review: generated from a knowledge pack that is not yet SME-approved. Not a compliance-ready document."
- **APP-06** A draft counts as built from an approved pack only when the pack version is approved for every region of the client. Only then shall the notice be omitted.
- **APP-07** Each draft shall record the pack version, the client's regions and the approvals it was built from.
- **APP-08** Approval does not expire for now. Rules for periodic re-review are deferred.

## H. Audit

- **AUD-01** These actions shall each be recorded in the tamper-evident audit log:
  - a pack version is created;
  - feedback is posted, or its status changes;
  - a reference template is uploaded, opened or deleted;
  - a change is proposed, accepted, edited or rejected;
  - an SME decision is made, and any approval is carried over.

## I. Pack changes from feedback

- **CHG-01** The LLM shall propose pack changes from feedback and reference templates as small, typed operations (for example: replace the wording of one block, add one question, add one procedure step), each linked to the feedback item it answers.
- **CHG-02** Every proposal shall pass the automatic pack checks before a person sees it: every quote found word for word in its source, conditions and references valid, procedure model complete, worked examples generated. A proposal that fails is not shown as ready and is never applied.
- **CHG-03** A PQP person, who may be the SME, shall accept, edit or reject each operation. The audit log shall record which parts the LLM proposed and who accepted them.
- **CHG-04** The LLM shall never write regulatory quotes or requirements. A quote enters a pack only after it has been found in its source document.
- **CHG-05** Accepted changes shall create a new pack version for SME approval (section G).

## J. Roll-out

- **ROLL-01** First in the library: the quality risk management SOP pack (QS-03) and the audit statement-of-work template. New SOP packs join as they are written.

## K. Decisions (27 November 2026)

| # | Question | Decision |
|---|---|---|
| D1 | Who are the SMEs? | Any PQP staff member, for now |
| D2 | Approval and regions | One pack, approved per region. A change to content of one region re-opens only that region's approval; the others carry over (VER-04, APP-03, APP-04). A change to shared content is reviewed once for all regions (APP-09), and documents built from earlier versions are flagged for update (VER-05) |
| D3 | Approvals needed | One SME approval |
| D4 | May one person give feedback and approve? | Yes, with every action in the audit log |
| D5 | Reference templates | Kept for auditability, deleted only explicitly; Word and PDF, no size limit |
| D6 | Who changes packs after feedback? | The LLM proposes changes; a PQP person accepts them; the SME approves the version |
| D7 | May AI read reference templates? | Yes, PQP's private LLM only |
| D8 | Approval expiry | None for now |
| D9 | Drafts from unapproved packs | Allowed, marked not compliance-ready |
| D10 | Who sees the library? | All PQP staff |
| D11 | First packs | QS-03 and the audit SOW template |

## L. Open points

None at present. D2 was confirmed on 27 November 2026; the audit SOW template carries one approval covering every region.

## M. Implementation status (27 November 2026)

Stages 1 and 2 are built: `api/app/library.py`, migration `013_knowledge_pack_library.sql`, the pages under
`/library`, and `tests/test_library_db.py`. The pages are:

- `/library`: review status at a glance, then every pack as a card or a list row, with search and filters.
- `/library/[id]`: one pack, its approval per region, and its document, questions, requirements and comments,
  with comments, reference templates and details alongside.
- `/library/[id]/sign`: the SME decision in three steps (regions, decision, signature).
- `/library/[id]/history`: two versions compared, the effect on each region's approval, the documents to update
  and every version with its signed decisions.

| Requirement | Status |
|---|---|
| LIB-01 to LIB-06 | Built: library page with search and filters; all PQP staff see it |
| PACK-01 to PACK-06 | Built: template, worked example per region (screen and Word), questions, requirements, regions of every item |
| ROLE-01, ROLE-02 | Built: any PQP staff member except read-only auditors acts as an SME; every action is in the audit log |
| FB-01 to FB-05 | Built: each feedback item also shows the first later version in which its item changed, with a link to compare the two |
| REF-01 to REF-05 | Built: Word and PDF, content checked against the file type, every upload, opening and deletion audited; deletion keeps the record and fingerprint |
| REF-06 | Holds: no AI reads reference templates until PQP's private LLM is running |
| VER-01, VER-04 | Built: a version is registered when the pack's content first changes, with a fingerprint per region |
| VER-02 | Built (stage 2): any two versions compared item by item, grouped, with word-level differences and the regions each change applies to |
| VER-03 | Holds: packs change only through their files (section I is stage 3) |
| VER-05 | Built (stage 2): a draft or issued document is flagged once a newer pack version is approved for every region of its client, listing only the changes that apply to those regions; shown on the draft list, the draft page and the pack's History page |
| APP-01 to APP-09 | Built: signed decisions per region, carry-over of unaffected regions, drafts lose the notice only when every client region is approved, drafts record their approvals |
| AUD-01 | Built for every action listed |
| CHG-01 to CHG-05 | Not yet (stage 3) |

An SME needs a signing password before signing: `uv run python -m app.review_cli set-password <id>`.

### Kinds of pack (2 December 2026)

| Kind | Pack ids | Source | Worked example |
|---|---|---|---|
| SOP pack | `sop.<type>` | `drafting/sop/types/<type>/` | The SOP for the fictional client, per region (screen and Word) |
| Statement-of-work template | `tpl.<id>` | `drafting/templates/<id>.yaml` | The statement of work (screen and Word) |
| Audit pack | `aud.audit` | `drafting/audit/audit.yaml` | Every audit document for a fictional sterile manufacturer: programme, plan, filled checklist, report, observation letter and CAPA form (screen and zip) |
| Training topic | `trn.GX-01` to `trn.GX-08` | `drafting/training/topics/<id>.yaml` | The deck: every slide, its speaker notes and the quiz (screen and PowerPoint) |

`api/app/library_kinds.py` turns the audit pack and the training topics into the library's shapes. Neither has
content of its own for one region, so each is approved once for all regions. Neither asks questions, so its
page has no Questions tab. Its document view puts each part on its own line, so an SME can comment on that
item: a grade, a conclusion, a sentence of the letter, an audit area, a kind of site, a programme rule, a
training objective, a slide or a quiz question. The fingerprint covers the file and the verified quotations it
uses, so a change to a quoted requirement makes a new version.

What approval changes:

- **Audit pack approved:** the audit programme, plan, checklist, report, letter and CAPA form lose the draft
  notice. Each checklist topic also depends on its own SOP pack. A topic whose pack is not approved for the
  site's markets is marked "pack not SME-approved", and the notice says so. The report and letter say so too,
  when an observation quotes such a pack.
- **Training topic approved:** its deck loses the draft stamp, the "Draft, pending review" footer and the
  notice, and the Training page stops showing "Pending SME review".

The `status: sme_review` in these files does not change: approval is recorded in the library, against the
version with that fingerprint, as for SOP packs.

