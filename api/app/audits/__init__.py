"""Audit documents: the checklist for a site, and the report, observation letter and CAPA response form made
from the checklist once the auditor has filled it in.

  scope.py      which requirements apply to the site: every SOP knowledge pack in an audit area is evaluated
                with the site's profile, so the packs' own decision tables decide (drafting/audit/audit.yaml
                holds the areas, site types and grading scale)
  checklist.py  the checklist workbook (Excel), and reading a filled one back
  report.py     the report, observation letter and CAPA response form (Word)

No model is called and nothing is recorded: the auditor's findings and grades are the auditor's own.
"""
