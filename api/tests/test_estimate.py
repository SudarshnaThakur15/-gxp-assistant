"""Statements of work built from an estimate (app/estimate.py, app/sow_workbook.py). No database, no AI.

    uv run pytest -q tests/test_estimate.py
"""

import io
import zipfile
from datetime import date

import pytest

from app.drafting import Context, evaluate, load_register, load_template, plain_text, workbook_for
from app.estimate import default_input, rate_card, xround

TODAY = date(2026, 11, 22)
AUDIT, PROJECT = load_template("audit-sow"), load_template("project-sow")
ENTERED = {
    "client_ref": {"value": "BLF-AUD-0142"}, "site": {"value": "Ashford Biomanufacturing, Inc."},
    "audit_start": {"value": "2027-03-02"}, "audit_end": {"value": "2027-03-03"}, "audit_mode": {"value": "Onsite"},
    "audit_scope": {"value": "Requalification of fill and finish for BLF-201"}, "sign_by": {"value": "2027-02-01"},
    "project_title": {"value": "Quality system remediation"}, "pricing": {"value": "fixed"},
    "project_objective": {"value": "Close the gaps found at the last inspection."},
    "project_start": {"value": "2027-02-15"},
}


def run(template=AUDIT, inputs=None, estimate=None):
    return evaluate(template, load_register(), Context("halcyra", TODAY, "SOW-2026-009", estimate=estimate),
                    ENTERED | (inputs or {}))


def line(result, line_id):
    return next(x for b in result["estimate"]["buckets"] for x in b["lines"] if x["id"] == line_id)


def edited(template=AUDIT):
    est = default_input(template)
    est["profile"] = "standard"
    return est


def test_xround_rounds_halves_away_from_zero_like_excel():
    assert xround(418.5) == 419 and xround(2.5) == 3 and xround(0.125, 2) == 0.13 and xround(-1.5) == -2


def test_every_line_is_priced_from_hours_and_the_role_rates():
    est = edited()
    result = run(estimate=est)
    rate = rate_card()["roles"]["A3"]
    agenda = line(result, "agenda")
    assert agenda["price"] == 4 * rate["rate"] and agenda["cost"] == 4 * rate["cost"]
    assert agenda["margin"] == agenda["price"] - agenda["cost"]
    t = result["estimate"]["totals"]
    assert t["margin"] == t["price"] - t["cost"]


def test_quantity_where_and_conditions_follow_the_documents_fields():
    onsite = run(estimate=edited())
    assert line(onsite, "audit-days")["qty"] == 2 and line(onsite, "audit-days")["hours"] == 16
    assert line(onsite, "audit-days")["where"] == "onsite" and line(onsite, "travel")["active"]
    virtual = run(inputs={"audit_mode": {"value": "Virtual"}}, estimate=edited())
    assert line(virtual, "audit-days")["where"] == "remote" and not line(virtual, "travel")["active"]
    assert virtual["estimate"]["totals"]["price"] < onsite["estimate"]["totals"]["price"]
    assert virtual["estimate"]["totals"]["travel_budget"] == 0


def test_project_management_is_a_share_of_each_buckets_committed_hours():
    result = run(estimate=edited())
    for b in result["estimate"]["buckets"]:
        committed = sum(x["hours"] for x in b["lines"] if x["active"] and not x["optional"])
        assert b["pm"]["hours"] == xround(committed * 0.05, 2)


def test_optional_extras_are_priced_but_never_in_the_fee():
    result = run(estimate=edited())
    est = result["estimate"]
    assert {o["id"] for o in est["optional"]} == {"co-auditor", "follow-up"}
    assert est["totals"]["price"] == sum(b["price"] for b in est["buckets"])
    text = " ".join(plain_text(result["preview"]))
    assert "Second auditor" in text and "not in the fee" in text


def test_the_client_document_never_shows_cost_or_margin():
    result = run(estimate=edited())
    est = result["estimate"]
    headers = [h for b in result["preview"] if b["kind"] == "grid" for h in b["header"]]
    assert not any(word in h.lower() for h in headers for word in ("cost", "margin"))
    text = " ".join(plain_text(result["preview"]))
    assert f"{est['totals']['cost']:,}" not in text and f"{est['totals']['margin']:,}" not in text


def test_a_discount_is_capped_and_a_low_margin_is_flagged_for_approval():
    est = edited()
    est["discount"] = 0.9
    result = run(estimate=est)
    t = result["estimate"]["totals"]
    assert t["discount_rate"] == rate_card()["max_discount"]
    assert t["price"] == t["list_price"] - t["discount"]
    cheap = edited()
    for b in cheap["buckets"]:
        for x in b["lines"]:
            x["fixed_cost"] = 5000
    flagged = run(estimate=cheap)["estimate"]
    assert flagged["below_minimum"] and flagged["totals"]["margin_pct"] < flagged["minimum_margin"]


def test_the_browser_cannot_invent_roles_or_bind_lines_to_other_values():
    est = edited()
    est["buckets"][0]["lines"][0] |= {"effort": {"A3": 4, "CEO": 99}, "qty_from": "pqp_name", "when": {"nope": 1}}
    result = run(estimate=est)
    agenda = line(result, "agenda")
    assert agenda["effort"] == {"A3": 4.0} and "when" not in agenda
    assert any("Unknown role" in i["issue"] for i in result["estimate"]["issues"])
    assert not result["ready"]


@pytest.mark.parametrize("change, issue", [
    (lambda est: est["buckets"][0]["lines"][0].update(deliverable=""), "has no deliverable"),
    (lambda est: est["buckets"][0]["lines"][0].update(effort={}), "has no effort and no price"),
    (lambda est: [b.update(lines=[]) for b in est["buckets"]], "no work in it"),
])
def test_an_incomplete_work_breakdown_stops_the_draft(change, issue):
    est = edited()
    change(est)
    result = run(estimate=est)
    fee = next(f for f in result["fields"] if f["name"] == "total_fee")
    assert not result["ready"] and fee["issue"].startswith("Fix the work breakdown first") and issue in fee["issue"]


def test_milestone_invoices_add_up_to_the_fee_after_a_discount():
    est = edited()
    est["discount"] = 0.07
    pay = run(estimate=est)["estimate"]
    assert sum(r["amount"] for r in pay["payments"]["rows"]) == pay["totals"]["price"]


def test_a_project_runs_from_its_start_to_the_end_of_its_last_bucket_and_invoices_monthly():
    result = run(PROJECT)
    assert result["ready"], result["issues"]
    f = {x["name"]: x for x in result["fields"]}
    assert f["project_end"]["value"] == "2027-06-13"   # 17 weeks from 15 February 2027, less a day
    pay = result["estimate"]["payments"]
    assert pay["kind"] == "monthly" and pay["rows"][0]["label"] == "February 2027"
    assert sum(r["amount"] for r in pay["rows"]) == f["total_fee"]["value"]


def test_time_and_materials_changes_the_wording_not_the_numbers():
    fixed = run(PROJECT)
    tm = run(PROJECT, inputs={"pricing": {"value": "tm"}})
    assert fixed["estimate"]["totals"] == tm["estimate"]["totals"]
    assert "The fee is fixed" in " ".join(plain_text(fixed["preview"]))
    assert "Estimated total" in " ".join(plain_text(tm["preview"]))


def test_the_workbook_has_jps_sheets_with_live_formulas():
    result = run(estimate=edited())
    name, content = workbook_for(result, AUDIT, "Bluefield", "SOW-2026-009", "Tester")
    assert name == "SOW-2026-009_Bluefield_estimate.xlsx"
    z = zipfile.ZipFile(io.BytesIO(content))
    workbook = z.read("xl/workbook.xml").decode()
    for sheet in ("Summary", "Estimate", "SOW Contract Sheet", "Payment schedule", "Pro forma", "Rates"):
        assert f'name="{sheet}"' in workbook
    estimate = z.read("xl/worksheets/sheet2.xml").decode()
    assert "<f>" in estimate and "SUMPRODUCT" in estimate and "SUMIFS" in estimate
    assert "dataValidation" in estimate and "outlineLevel" in estimate and 'hidden="1"' in estimate
    assert '&quot;$&quot;#,##0' in z.read("xl/styles.xml").decode()   # dollar format, escaped in XML
    contract = z.read("xl/worksheets/sheet3.xml").decode()
    assert ">Margin" not in contract and "Cost per hour" not in contract and "Estimate!$B$" in contract


# --- edits made in Excel come back -------------------------------------------------------------------------

def _edit_estimate(content: bytes, edit) -> bytes:
    """Change the Estimate sheet of a workbook as a person would in Excel (cells rewritten in place)."""
    import re
    from xml.etree import ElementTree as ET
    ns = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    ET.register_namespace("", ns)
    src = zipfile.ZipFile(io.BytesIO(content))
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for item in src.namelist():
            data = src.read(item)
            if item == "xl/worksheets/sheet2.xml":   # the Estimate sheet (Summary is first)
                root = ET.fromstring(data)
                cells = {}
                for c in root.iter(f"{{{ns}}}c"):
                    letters, number = re.match(r"([A-Z]+)(\d+)", c.get("r")).groups()
                    cells[(int(number), letters)] = c
                edit(root, cells, ns)
                data = ET.tostring(root, xml_declaration=True, encoding="UTF-8")
            z.writestr(item, data)
    return out.getvalue()


def _set(cell, value, ns):
    from xml.etree import ElementTree as ET
    for child in list(cell):
        cell.remove(child)
    if isinstance(value, str):
        cell.set("t", "inlineStr")
        t = ET.SubElement(ET.SubElement(cell, f"{{{ns}}}is"), f"{{{ns}}}t")
        t.text = value
    else:
        cell.attrib.pop("t", None)
        ET.SubElement(cell, f"{{{ns}}}v").text = str(value)


def test_hours_lines_and_wording_edited_in_excel_come_back_and_prices_are_recomputed():
    from app.sow_workbook import read_back
    est = edited()
    result = run(estimate=est)
    _, content = workbook_for(result, AUDIT, "Bluefield", "SOW-2026-009", "Tester")

    def edit(root, cells, ns):
        row_of = {c.findtext(f"{{{ns}}}is/{{{ns}}}t"): r for (r, col), c in cells.items() if c.get("t") == "inlineStr"}
        agenda = row_of["agenda"]                      # hidden row id
        _set(cells[(agenda, "H")], 6, ns)              # first role column: 4 → 6 hours
        _set(cells[(agenda, "B")], "Agenda agreed with the Client", ns)
        certificate = row_of["certificate"]
        for (r, col), c in cells.items():              # the row deleted in Excel
            if r == certificate:
                _set(c, "", ns)

    new, changes = read_back(_edit_estimate(content, edit), est, result["estimate"], rate_card())
    lines = {x["id"]: x for b in new["buckets"] for x in b["lines"]}
    assert "certificate" not in lines and "travel" in lines       # deleted; kept where not shown (none here)
    assert next(iter(lines["agenda"]["effort"].values())) == 6 and not lines["agenda"]["suggested"]
    assert lines["agenda"]["deliverable"] == "Agenda agreed with the Client"
    assert any("Audit agenda" in c and "hours" in c for c in changes) and "Removed “Completion certificate”" in changes
    again = run(estimate=new)["estimate"]
    assert again["totals"]["price"] != result["estimate"]["totals"]["price"]   # priced again by the app


def test_a_rate_typed_into_the_workbook_is_never_used():
    from app.sow_workbook import read_back
    est = edited()
    result = run(estimate=est)
    _, content = workbook_for(result, AUDIT, "Bluefield", "SOW-2026-009", "Tester")
    src = zipfile.ZipFile(io.BytesIO(content))
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for item in src.namelist():
            data = src.read(item)
            if item == "xl/worksheets/sheet6.xml":       # Rates: the first role's client rate tripled
                data = data.replace(b'<c r="E4" s="10"><v>', b'<c r="E4" s="10"><v>9', 1)
            z.writestr(item, data)
    new, changes = read_back(out.getvalue(), est, result["estimate"], rate_card())
    assert any("Rate changes in the workbook were not used" in c for c in changes)
    assert run(estimate=new)["estimate"]["totals"]["price"] == result["estimate"]["totals"]["price"]
