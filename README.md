# PQP Knowledge Assistant (demo)

What the app does, in plain language, and a suggested demonstration: [docs/overview.md](docs/overview.md).

Governed retrieval for PQP Group, a pharma quality consultancy that also imports investigational
medicinal products and certifies them through its Qualified Person: cited answers, a
deterministic assurance layer, risk tiers, e-signature review and a tamper-evident audit trail.
PQP's clients are walled off from each other. The clients, their products and PQP's quality
system documents are synthetic; PQP's own approved SOPs stay outside git (see Knowledge base).

```
api/   Python FastAPI: retrieval, AI calls, assurance layer, audit trail (owns all DB access)
web/   Next.js UI: calls the API server-side, never the database
neon.ts  Neon services for this project (Postgres)
```

## Setup

Prerequisites: Node 24, [uv](https://docs.astral.sh/uv/), Neon CLI (`npm i -g neon`).

```bash
neon login --profile sudarshna   # the Neon account that owns project icy-haze-75054773
npm run db:env                   # pull DATABASE_URL / DATABASE_URL_UNPOOLED into .env
# add GROQ_API_KEY to .env (see .env.example)
npm install && npm --prefix web install && (cd api && uv sync)
npm run migrate                  # applies api/migrations/*.sql over the direct URL
```

The default Neon CLI profile on this machine belongs to a different account, so
Neon commands here always pass `--profile sudarshna` (the `db:*` scripts do this).

## Run

```bash
npm run dev:api   # http://localhost:8000  (GET /health/db = end-to-end DB check)
npm run dev:web   # http://localhost:3000
npm run build     # web production build + API compile check
```

## Web interface

The persona switcher in the sidebar stands in for sign-in. Each role gets its own menu and home
screen (segregation of duties), and the API enforces the same rules:

| Role | Home | Can do | Sees |
|---|---|---|---|
| Consultant (Andrew Lovell and Emine Cesur: Bluefield; Tatiana Carvalho and Jack Kelly: Kingsley) | Ask: chats like ChatGPT, past chats on the left | Ask questions and follow-ups; send a "not found" question to a team | Only their own questions and their own client's documents; a held answer once the QP reviewer signs it |
| QP reviewer (Damian Larrington) | Review inbox | Ask, approve or reject held answers with an electronic signature; answer for Quality Assurance and QP Release | Questions from the engagements they cover, including held drafts |
| Team member (Jack Kelly) | Team input | Answer questions sent to Commercial or Clinical Operations (e.g. pricing, which is deliberately not in the documents) | Only the requests addressed to their teams |
| Auditor (Emine Cesur) | Auditor console | Nothing: read-only, cannot ask or sign | Every question, draft and audit entry, automated test runs labelled |

Every persona is a member of PQP's own team (`api/migrations/015_pqp_team.sql`); Emine Cesur and Jack Kelly each have a consultant account and a second account for their other role. The clients and their people are fictional. The earlier NorthBridge CDMO
tenant is inactive (`api/migrations/009_pqp_tenant.sql`): its personas leave the switcher and its
documents are withdrawn, but its history stays in the append-only audit trail.

Menus and headings follow the AiVACO assurance platform (Work · Evidence · Setup). Every answer
shows a plain status line, its tier and the answer first; the proof sits in tabs: Answer ·
Grounded in documents · Assurance checks · How it ran · History, and a Decision line says who
must act next. Other pages: `/runs` (questions with filters), `/c/{id}` (a chat),
`/runs/{n}/evidence` (printable evidence pack), `/team-input`, `/documents` (citations link to the
exact section), `/how-it-works`, `/q9` (ICH Q9 alignment with live routing counts), `/controls`
(regulations against company procedures and system controls, gaps listed), and for auditors
`/audit`, `/assurance` (rules + live lab), `/trust`, `/proof`, `/sources` (connected systems),
`/risk` (FMEA of the assistant itself), `/status`. The automated evaluation asks as dedicated test accounts
(`test-consultant-halcyra`, `test-consultant-ferrowmoor`), never as a real person.

## Knowledge base

```
corpus/public/            13 regulations: EU GMP Annexes 1, 11, 13, 16, draft 22, Part IV (ATMP); ICH Q9(R1), Q10;
                          MHRA IMP import and GMP guidance; 21 CFR 211. Each states its jurisdiction.
corpus/pqp/company/       facts about PQP checked against pqpgroup.com (verified); licence details (unconfirmed)
corpus/pqp/practice/      how comparable consultancies sell and run engagements (labelled industry practice)
corpus/pqp/reference/     glossary
corpus/pqp/shared/        PQP's quality system: AI-use policy and SOPs (synthetic stand-ins)
corpus/pqp/halcyra/       client: US gene therapy sponsor, import and QP certification (synthetic)
corpus/pqp/ferrowmoor/    client: UK sterile manufacturer, FDA 483 response (synthetic)
corpus/pqp/internal/      PQP's real approved SOPs: gitignored, restricted, never ingested by default
eval/golden.yaml          24 test questions with expected citations, refusals and holdout split
```

Every document carries its metadata (code, version, status, client, …) in a YAML header or a
`*.meta.yaml` beside it, and every PQP document states how far it can be trusted (`confidence`):
`verified` needs a source URL, `unconfirmed` and `industry_practice` carry a label that every
answer citing them must show, `synthetic` carries a banner. Sources and licences are in
`corpus/SOURCES.md`.

PQP's real documents (`corpus/pqp/internal/`) are protected at every step: the folder is
gitignored and a test fails if anything in it is tracked; documents there must be
`confidentiality: restricted`; the parser refuses them and ingestion leaves them out unless run
with `--include-restricted` (use that only against a database the hosted demo does not use, as
retrieved passages are sent to the AI provider).

```bash
cd api
uv run python -m app.corpus_check   # metadata, lifecycle, client walls, golden citations vs parsed sections
uv run python -m app.ingest         # parse → chunk → embed locally (bge-small) → Neon; idempotent
```

Ingestion re-embeds a document only when its file, parser or embedding model changes; a
metadata-only change (e.g. a new review date in the DMS) updates the record without re-embedding.
Every ingested document, metadata change, withdrawal, run summary, rejection and failure is written to the audit trail. Design notes and lessons: `docs/ingestion-lessons.md`.

## Question pipeline: the 7 gates

The AI generates; a deterministic Assurance Layer (`api/app/assurance.py`, no AI inside) verifies.
Every question passes the same gates in the same order (`api/app/pipeline.py`):

| Gate | What happens | Code |
|---|---|---|
| 1 Screen | Rules block prohibited decisions (S1 release/disposition, S2 classification, S3 root cause, S4 CAPA selection, S5 instruction override); the AI classifier runs only if no rule refused, and can only make the outcome stricter | `assurance.screen_rules`, `screening.py` |
| 2 Retrieve | Approved, in-force versions the user may see; exclusion trace | `retrieval.py` |
| 3 Generate | The AI drafts cited claims only, each with a verbatim quote | `answer.py` |
| 4 Validate | V1–V9: claims present, citations retrieved, versions in force, quotes word for word, quotes substantive, numbers in source, no decision language, injected text not repeated, draft-guidance label | `assurance.validate` |
| 5 Tier | T1 knowledge → release; T2 investigation or procedure requiring a person → hold for review; T3 prohibited → refuse | `assurance.tier` |
| 6 Record | Hash-chained audit entry with inputs, outputs, gate results, rule-set version + fingerprint, prompt versions, model id, committed before release | `pipeline.ask` |
| 7 Release | Released by rules / Held for review / Refused | `assurance.release`, `pipeline.public_view` |

```bash
cd api
uv run pytest -q                        # unit tests: rules, lab, signatures (no AI, no database)
RUN_DB_TESTS=1 uv run pytest -q tests/test_retrieval_db.py   # permission tests on the real database (rolled back)
uv run python -m app.retrieval_eval     # retrieval only
uv run python -m app.answer_eval        # all 7 gates over eval/golden.yaml (calls the model; several minutes)
```

`POST /ask {"persona", "question"}` runs the pipeline and returns only the public view: a draft
held for review is never returned to the requester. If the audit entry cannot be written, the
API returns 503 and nothing is released.

## QA review and electronic signature

An answer held for review (tier T2) reaches its requester only after a QA Manager signs it
(`app/review.py`). The audit log is the only record: the review queue is the list of held `ask`
entries without a `review` entry, and each decision is a new audit entry.

| Control (21 CFR Part 11 / EU GMP Annex 11) | How |
|---|---|
| Who may sign | `can_sign` users only; never on their own question; must have access to every cited document |
| Identity at signing | Password re-entered for every signature; stored only as a scrypt hash |
| Signature manifestation | Printed name, title, date and time (UTC) and meaning (approved / rejected + reason) |
| Signature linked to the record | Stores the SHA-256 of the exact text and citations signed; a later change makes the answer refused |
| Re-check before approval | Every cited version must still be in force with the same fingerprint |
| Failed attempts | Every refused attempt is recorded; 3 wrong passwords in 15 minutes lock signing |
| No editing | Approve or reject only; editing would bypass the validation checks |

```bash
cd api
uv run python -m app.review_cli set-password qp-reviewer    # hidden prompt
uv run python -m app.review_cli queue qp-reviewer
uv run python -m app.review_cli sign 72 --as qp-reviewer --approve
uv run python -m app.review_cli status 72 --as consultant-halcyra
```

API: `GET /reviews?persona=` (queue, signers only), `POST /reviews/{seq}`
`{"persona", "decision": "approve" | "reject", "password", "reason"}`, and
`GET /answers/{seq}?persona=` for the requester (the `receipt.audit_seq` returned by `/ask`).

## Audit trail

`audit_log` is append-only (UPDATE/DELETE/TRUNCATE are blocked by triggers) and
hash-chained: each entry stores `sha256(prev_hash:seq:record)`. `GET /audit/verify`
recomputes every hash and reports the first entry that no longer matches.

```bash
cd api
uv run python -m app.audit_cli append --count 5   # sample entries
uv run python -m app.audit_cli verify             # chain intact: 5 entries
uv run python -m app.audit_cli tamper 3           # admin bypasses the trigger and edits #3
uv run python -m app.audit_cli verify             # CHAIN BROKEN at entry #3
uv run python -m app.audit_cli restore            # put #3 back for the next rehearsal
```
