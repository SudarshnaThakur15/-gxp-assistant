# Audit documents

The Assistant makes the year's audit programme, and for an audit of a site (a contract manufacturer, laboratory,
distributor and so on):

0. **The audit programme** (Excel and Word): from a list of suppliers and self-inspection areas, when each audit is
   due and why, spread across the year.
1. **The audit plan** (Word): scope, standards, team, a timed agenda and the documents to request in advance.
2. **The checklist** (Excel): every requirement that applies to that kind of site, word for word, grouped by
   audit area, with a grade list, space for the finding and the documents reviewed, and the records to ask for.
3. **The report, observation letter and CAPA response form** (Word, one zip): from the checklist once the
   auditor has filled it in.

No model is called and nothing is recorded. The findings and grades are the auditor's own and are copied as
written. Every document is a draft for the lead auditor to review and sign.

## In the web app

**Work > Audits** (consultants and QA staff; the read-only auditor role cannot draft):

1. Choose the kind of site, the markets it supplies, whether a QP certifies batches there, and the areas. A
   client and one of its sites from the client register fill in the checklist's details.
2. Download the checklist, grade every row during the audit, and fill in the Audit sheet.
3. Upload the filled checklist. If it is not ready, the page lists every problem (a missing lead auditor or
   first audit day, a Major grade with no finding, a grade not on the list). Otherwise the zip downloads.

API: `GET /audits/options`, `POST /audits/programme/template`, `POST /audits/programme`, `POST /audits/plan`,
`POST /audits/checklist`, `POST /audits/report`.

From the command line:

    cd api
    uv run python -m app.audits types
    uv run python -m app.audits checklist sterile_cmo GB,EU --qp -o checklist.xlsx
    uv run python -m app.audits report filled.xlsx -o audit.zip

## How the programme is made

Download the inputs workbook. Suppliers are pre-filled from the client register. For each supplier, give:

- the kind of site;
- the category (Critical, Major or Minor);
- the date and result of the last audit;
- whether there is an open regulatory action;
- whether there have been quality signals since the last audit.

On the Self-inspection sheet, mark the areas to inspect, with their risk and the date each was last inspected.

The rules in `drafting/audit/audit.yaml` set each date. No regulation prescribes these intervals: they are the
defaults the AU-01 and AU-02 packs offer. The first rule that applies wins:

| Situation | Due |
|---|---|
| Critical or major supplier never audited | At once (before approval) |
| Last audit found a critical observation | Follow-up audit within 6 months of it |
| Open regulatory action | For-cause audit within 6 months of the start |
| Last audit found major observations | Within 12 months of it |
| Quality signals since the last audit | Half the usual interval |
| Otherwise | Critical and major suppliers every 3 years; minor suppliers every 5 years, by questionnaire |
| Self-inspection | Every 12 months for high risk, otherwise every 24 months |

The audits are then spread over the year:

- **Urgent audits** (a new critical or major supplier, or a follow-up after a critical result) go in the first month.
- **Other overdue audits** go in the first three months.
- **Areas never inspected** may go anywhere in the year.
- **Anything else** goes up to two months before it is due.

Within its window, each audit goes in the least loaded month.

Audit days come from the kind of site, for example 3 for a sterile manufacturer and 1 for a distributor. Follow-up,
for-cause and remote audits take one day less, and a questionnaire half a day. The output is:

- **A workbook:** the schedule with the reason for each date, a calendar of audit days by month, and the rules.
- **A Word document for approval:** the basis (ICH Q9(R1) Annex II.1 and EU GMP 5.27 and 5.29, quoted), the rules,
  the schedule, audit days by quarter and an approval block.

## How the audit plan is made

The plan uses the same choices as the checklist, plus the dates, mode and team.

The agenda runs from 09:00 to 17:00 each day, with lunch at 12:30. It starts with an opening meeting and, for an
onsite audit, a site tour. It ends with the auditors' wrap-up and the closing meeting on the last afternoon. Each
area gets time in proportion to its number of requirements in the checklist, at least 30 minutes. The documents
to request in advance are the records each area's SOPs create, up to six per area.

## How the checklist is made

The requirements are not written for the checklist. `drafting/audit/audit.yaml` groups the SOP knowledge
packs into 15 audit areas, and each kind of site has a profile (organisation type, products, sterile or not).
For the chosen site, every pack in the chosen areas is evaluated with that profile and the markets, using the
pack's own decision tables, and the requirements that apply are listed with their verified quotations. A
requirement already listed under an earlier topic is not repeated. Each topic also lists the records its SOP
creates, as "records to request".

Each kind of site can leave out standards that do not apply to it (`exclude_sources`). A wholesaler is audited
against the GDP guidelines, so its checklist leaves out manufacturing GMP (EU GMP, ICH Q10, ICH Q7, 21 CFR
211 and Part 11).

Typical sizes: about 450 to 575 requirements for a sterile contract manufacturer, about 160 to 350 for a
laboratory, and about 80 for an EU/GB distributor.

## How the report is made

The report reads only four things from each checklist row: its grade, finding, documents reviewed and hidden
key. The requirement quoted against each observation comes from the current knowledge pack, never from the
workbook, so editing the requirement text in Excel cannot change what the report quotes.

- Observations are numbered OBS-01 onwards, most serious first.
- Each observation gets a response date from its grade: 15 days for critical, 30 for major, 60 for minor, and
  none for a recommendation.
- The conclusion is chosen by the most serious grade found.
- The report also has a coverage table by area, the grading scale and an approval block.
- The letter lists the observations and asks for a CAPA plan on the CAPA response form, which has one table
  per observation (root cause, correction, corrective and preventive action, owner, date, effectiveness check).

The grading scale, response times, conclusions and the fixed wording of the report, letter and CAPA form
(`letter` in `audit.yaml`) are authored. They are reviewed in the knowledge pack library as the audit pack
`aud.audit`, with the audit areas, kinds of site and the programme and plan rules. Every document carries the
draft notice until an SME approves the current version there.

The requirements come from the SOP packs, which are approved separately for each market. On the checklist, a
topic whose pack is not approved for the site's markets is marked "pack not SME-approved", and the notice says
so. The report and letter carry the same note when an observation quotes such a pack.

## Checks

    uv run pytest -q tests/test_audits.py

These check that:

- every SOP type belongs to exactly one audit area;
- the checklist quotes the packs and repeats nothing;
- a distributor gets GDP and not manufacturing GMP;
- the workbook reads back what was written;
- the report orders observations and sets response dates;
- an unready checklist is refused with every problem listed;
- the letter's fixed sentences come from the audit pack;
- topics whose pack is not approved are marked, and the notice says so.

With the database (`RUN_DB_TESTS=1 uv run pytest -q tests/test_library_db.py`): the audit pack is reviewed in
the library like any pack, and approving it removes the draft notice.

## Known gaps

- The packs quote the GDP guidelines only where the distribution SOPs needed them. A distributor's personnel,
  deviation and CAPA, and supplier areas are therefore empty, and the checklist says so. A US distributor has
  no DSCSA source yet.
- Nothing is stored: not the programme inputs, the plan or the checklist.
- The checklist is not stored. Download it, fill it in and upload it; the app keeps no audit record.
- Word files were checked by reading their text back, not by opening them in Word.
