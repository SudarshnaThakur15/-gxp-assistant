# Training decks

The Assistant builds editable PowerPoint training decks in two ways, without calling a language model:

1. **From a client's SOP draft**: a session that trains people on that procedure, made from the draft
   itself.
2. **From the core GxP catalogue**: standard topics that are the same for every client
   (`drafting/training/topics/`).

Both produce a 16:9 `.pptx` with real title and body placeholders, speaker notes on every slide, a quiz,
a hidden answer slide for the trainer, a training record page and a list of sources.

## In the web app

- **Library > Training** lists the core topics, each with a PowerPoint download.
- An SOP draft's page has a **Training deck** button. The deck is rebuilt from the draft exactly as recorded
  (its answers, client record and flowchart layout), so it matches the recorded Word file. If the knowledge
  pack has changed since the draft was made, the draft cannot be rebuilt exactly, so the button is not shown
  and the API refuses with a message to make a new draft.

API (PQP staff only; nothing is recorded and no model is called):

| Address | Returns |
|---|---|
| `GET /training/topics?persona=` | The topic catalogue |
| `GET /training/topics/{id}/file?persona=` | One topic as `.pptx` |
| `GET /drafts/{seq}/training?persona=` | The training deck of a recorded SOP draft as `.pptx` |

## Building a deck from the command line

    cd api
    uv run python -m app.training topics                       # list the core topics
    uv run python -m app.training topic GX-02 -o GX-02.pptx    # one core topic
    uv run python -m app.training topic all -o decks/          # every core topic
    uv run python -m app.training sop EV-01 kingsley -o ev01.pptx

The `sop` command drafts the SOP with every offered default accepted, as a consultant records after a
workshop. When Node is available it also lays out the flowchart, so the deck gets a "procedure at a glance"
slide.

## What a deck from an SOP draft contains

Everything comes from the draft, so the deck cannot say something the SOP does not:

| Part | Taken from |
|---|---|
| Purpose and scope | The draft's purpose and scope sections |
| Words we use | The draft's definitions |
| Roles and what each one does | The responsibilities table (client's own job titles) |
| The rules we follow | The general requirements sections, merged and split over as many slides as they need |
| The procedure | The flowchart and every numbered step, phase by phase, with the role that does it |
| Records | The records table, with the step that makes each record |
| The requirements behind it | Up to six requirements the draft meets, quoted word for word, with where the SOP meets them |
| Quiz | Who does a step, which record a step makes, and which document a quotation comes from |

The speaker notes name the requirements behind each phase of the procedure. The quiz is seeded from the
client, the SOP type and the pack fingerprint, so the same draft always gives the same questions. Questions
are only drawn from steps that have no unfilled placeholders.

## The core topic catalogue

| ID | Topic | Audience |
|---|---|---|
| GX-01 | GMP and GDP awareness | All staff, including new starters |
| GX-02 | Data integrity | Anyone who creates, reviews or approves GxP records |
| GX-03 | Good documentation practice | Anyone who completes, checks or approves GxP documents |
| GX-04 | Deviations, root cause and CAPA | Operators, supervisors, QA, investigators |
| GX-05 | Change control and quality risk management | Requesters, assessors, approvers, QA |
| GX-06 | Aseptic behaviour, gowning and contamination control | Cleanroom staff and support |
| GX-07 | Cleaning, hygiene and cross-contamination | Production, packaging, warehouse, laboratory, cleaning |
| GX-08 | Computerised systems and electronic records | System users, system owners, IT support |

A topic file holds the objectives, the slides, scenarios with a suggested answer (in the speaker notes)
and the quiz. A `rule` slide names a requirement from `drafting/sop/requirements/` instead of holding a
quotation, so the quotation shown is the one `pack_check` has verified against the corpus. Ten requirement
IDs carry different extracts in different files; a topic names the file for those (`computerised:ANX11-14`),
and the check refuses an unqualified one.

Topic explanations are authored, so every topic is reviewed in the knowledge pack library (`trn.GX-01` to
`trn.GX-08`). An SME can comment on any objective, slide or quiz question there, and read the whole deck as
a worked example. Until an SME approves a topic's current version, its deck carries a draft stamp on the
title slide, "Draft, pending review" in the footer and the not-compliance-ready notice on the sources slide.
The `status: sme_review` in the file does not change: the approval is recorded in the library.

Slide kinds a topic may use: `bullets`, `rule`, `columns` (two panels, `good`, `bad` or `neutral`),
`scenario`, `table` and `steps`. Quiz items give one `right` and three `wrong` answers; the order is shuffled
with a fixed seed.

## Checks

    uv run python -m app.training.check
    uv run pytest -q tests/test_training.py
    RUN_DB_TESTS=1 uv run pytest -q tests/test_training_db.py   # the API service, in a rolled-back transaction

A topic fails if it cites a requirement that does not exist or is ambiguous, a slide has no speaker notes, a
scenario has no suggested answer, a table row has the wrong number of cells, a quiz item does not have four
different options, a quotation is too long for a slide, or any text claims compliance.

## Styling

Arial throughout, with the same colours as the SOP Word file (navy, steel blue and light grey panels). Titles
are 28 pt (smaller for long titles), body text 20 pt and never below 16 pt, tables 14 to 18 pt and the footer
10 pt. Text is measured with Liberation Sans, which has the same metrics as Arial. A list that does not fit is
split over numbered slides ("(1 of 3)") rather than shrunk or allowed to overflow, and a heading never ends
a slide. Theme fonts and colours are set in the slide master, so text a trainer adds matches the deck.

## Not done yet

- No LibreOffice on the build machine, so slides were checked with a raster preview of the shapes, not by
  PowerPoint itself. Open a deck in PowerPoint before the first client use.
- Training on a regulatory change (a new or revised text compared with the previous one) is the next deck
  type.
