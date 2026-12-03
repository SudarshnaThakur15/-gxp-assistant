# SOP knowledge packs

Approved content the SOP drafting engine (`api/app/sop/`) assembles into drafts. The design is in
`docs/sop-drafting-engine.md`. Nothing here is client data: packs are shared across clients and
built only from public regulatory texts. Client facts live in `drafting/registers/sop-profiles.yaml`.

```
catalogue/roles.yaml        canonical roles; clients map them to their own titles
catalogue/glossary.yaml     defined terms, each quoted from its source
requirements/sources.yaml   the documents cited, with jurisdiction, strength and corpus file
requirements/*.yaml         atomic requirements: one quote each, checked against the corpus
questions/*.yaml            questionnaire: profile (L1-L4), shared policies (L5), modules (L6)
rules/*.yaml                decision tables (applicability, references, derived defaults)
types/<code>/sop.yaml       one SOP type: sections, clauses, which questions and rules it uses
types/<code>/procedure.json the procedure model: lanes, phases, nodes, edges, routes
fonts/                      Liberation Sans (OFL) for measuring and drawing diagram text
```

Rules for content:

- Every clause and procedure step names its basis: requirement IDs and/or the class of evidence
  (U universal, R regulatory, P industry practice, C client decision, A assumption).
- A policy question (classification, scales, acceptance, formality) is never defaulted silently: a
  default may be offered, labelled with its class, and must be accepted.
- A pack's `status` stays `sme_review` until a subject matter expert approves it. Until then every
  draft carries the pack's `notice` (not compliance-ready).
- `python -m app.sop.pack_check` (from `api/`) validates schemas, references, quotes against the
  corpus and the procedure model rules. It runs in the test suite.
