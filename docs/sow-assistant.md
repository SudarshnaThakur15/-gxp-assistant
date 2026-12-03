# The statement of work assistant

## Intent

A PQP consultant describes what the client wants (pasted email or meeting notes, attached files) and an assistant drafts a statement of work built for that request, then refines it in conversation. PQP supplies every money figure. The chat drives the whole job, from request to the Word SOW and the workbook; the person decides and confirms.

## Decisions (1 December 2026)

| Question | Decision |
|---|---|
| Hours | The assistant suggests hours from rules of thumb (later from PQP's past jobs), each with its basis, marked until a person confirms them. |
| PQP's rates | Entered and saved on a settings page, reused by every SOW. Every save is recorded in the audit log. Until PQP saves its own, the illustrative card applies and says so. |
| Starting point | Pasted text and uploaded files (PDF, Word, plain text). |
| Who decides first | The assistant proposes the whole SOW alone; the person then changes it by chatting or editing. |

## Who does what

| The assistant (LLM) | The engine (no LLM) |
|---|---|
| Read the request and files | Every number: hours × rates, project management, discount, margin, invoices |
| Choose the template and propose buckets, line items, deliverables, client dependencies, roles and suggested hours with their basis | Checks: every line has a deliverable, no unconfirmed hours, fields valid |
| Copy facts the request states into fields (each checked against the request's words) | Fixed contract wording, numbering, audit trail, Word file, workbook |
| Turn chat instructions into changes to the breakdown | Applying those changes, and refusing ones that break the rules |

The assistant never sets a rate, a price or contract wording. What it proposes is shown as proposed until a person confirms it, and a named person generates and signs the document.

## Building blocks

`drafting/sow/services.yaml` holds the spine every PQP engagement shares (kick-off, document review, independent review, client review rounds, project management, close-out) and the service modules (audit, mock inspection, gap assessment and remediation, inspection response, computerised systems validation, QP services, training), each with typical lines and rules of thumb for hours. The assistant composes the breakdown from these and from what the request says (for example the number of SOPs or findings).
