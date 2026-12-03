# Statements of work from a costed estimate

A statement of work (SOW) is built from its estimate, not written and then priced. The estimate breaks the work into **buckets** and **line items**; each line says what the client gets (deliverable), what the client provides (dependency), where the work happens (remote or on site), the quantity, and the hours each role spends per unit. The fee, the invoices, the team's days and the budget all come from it, so the document and the workbook cannot disagree.

## Where things live

| What | File |
|---|---|
| Rate card: roles, grade codes, cost and client rate per hour, profiles, minimum margin | `drafting/registers/rate-card.yaml` (illustrative numbers only: the repo is public) |
| A template's default estimate | the `estimate:` section of `drafting/templates/*.yaml` |
| Calculation and checks | `api/app/estimate.py` |
| Client-facing tables in the Word file | `_grid` in `api/app/drafting.py` (body blocks `estimate`, `optional`, `team`, `payments`, `timeline`) |
| Internal workbook (.xlsx) | `api/app/sow_workbook.py`, written by `api/app/xlsx.py` |
| Editor | `web/src/components/estimate-editor.tsx` |

## The numbers

- Line fee = quantity × Σ(hours × client rate) + fixed fee. Line cost = quantity × Σ(hours × cost rate) + fixed cost.
- Project management is a share of each bucket's committed hours (`pm.share`), at the project manager's rates.
- Optional lines are priced (with their project management share) but never added to the fee; the document lists them separately.
- A discount (capped by `max_discount`) comes off the list price. Margin = fee − cost; below `minimum_margin` the draft is flagged and the reviewer approves the price.
- Travel is a budget (person-days on site × `travel_per_onsite_day`), billed at cost, not part of the fee.
- Rounding is half away from zero, as in Excel, so the app and the workbook agree to the cent.
- A line can follow the document: `qty_from` (e.g. the audit days), `where_from` (the audit mode) and `when` (only when a field has a value). These bindings come from the template only.

## What the client sees

The Word file shows the work, deliverables, client dependencies, where, days and fees, the optional extras, each role's days and day rate for further work, and the invoices. It never shows cost or margin.

## The workbook

Sheets: **Estimate** (role columns with hours, fixed fee and cost, hours, fee, cost, margin per line, project management and totals per bucket), **SOW Contract Sheet** (the client's view), **Payment schedule**, **Pro forma** (budget per bucket and per role, with actual columns to fill in), **Rates**. Every total is a formula; the yellow cells are inputs.
