"""Audit checklist, report, observation letter and CAPA response form. No database, no model.

    uv run pytest -q tests/test_audits.py
"""

import io
import zipfile
from datetime import date

import pytest
from docx import Document

from app.audits import checklist, report, scope
from app.sop import pack as packs
from app.sow_workbook import WorkbookRefused

TODAY = date(2026, 12, 1)
FIELDS = {"auditee": "Ashford Biomanufacturing, Inc.", "client": "Bluefield Therapeutics, Inc.", "start": "2026-11-17",
          "end": "2026-11-18", "lead": "Ruth Calder", "reference": "BLF-AUD-0142"}


@pytest.fixture(scope="module")
def sterile():
    return scope.build("sterile_cmo", ["GB", "EU"], qp_certification=True)


def _refs(content):
    return [r["ref"] for a in content["areas"] for t in a["topics"] for r in t["requirements"]]


def test_every_area_names_real_packs_once_and_every_site_type_real_areas():
    ids = set(packs.type_ids())
    listed = [p for a in scope.config()["areas"] for p in a["packs"]]
    assert set(listed) <= ids and len(listed) == len(set(listed))
    assert ids - set(listed) == set()          # every SOP type belongs to an area
    for st in scope.config()["site_types"]:
        assert set(st["areas"]) <= set(scope.areas())
    assert {g["id"] for g in scope.config()["grades"] if g["finding"]} == set(report.ORDER)


def test_the_checklist_quotes_the_packs_and_repeats_nothing(sterile):
    quotes = [r["quote"] for a in sterile["areas"] for t in a["topics"] for r in t["requirements"]]
    assert len(quotes) == len({" ".join(q.lower().split()) for q in quotes}) == sterile["count"] > 300
    first = sterile["areas"][0]["topics"][0]["requirements"][0]
    assert scope.requirement(first["key"])["quote"] == first["quote"]


def test_a_distributor_is_audited_against_gdp_not_manufacturing_gmp():
    c = scope.build("distributor", ["GB", "EU"])
    sources = {r["source"] for a in c["areas"] for t in a["topics"] for r in t["requirements"]}
    assert "EU-GDP" in sources and not any(s.startswith("EU-GMP-") for s in sources) and "ICH-Q10" not in sources


def test_an_unknown_site_type_area_or_market_is_refused():
    for args in (("nope", ["GB"]), ("cmo", []), ("cmo", ["XX"])):
        with pytest.raises(scope.ScopeError):
            scope.build(*args)
    with pytest.raises(scope.ScopeError):
        scope.build("cmo", ["GB"], ["ZZZ"])


def test_the_workbook_reads_back_what_was_written(sterile):
    refs = _refs(sterile)
    data = checklist.build(sterile, fields=FIELDS, answers={refs[0]: ("Major", "Quality manual out of date.", "QM-001")})
    filled = checklist.read(data)
    assert filled["fields"]["auditee"] == FIELDS["auditee"] and len(filled["rows"]) == sterile["count"]
    assert filled["rows"][0] == {"ref": refs[0], "key": filled["rows"][0]["key"], "grade": "major",
                                 "finding": "Quality manual out of date.", "documents": "QM-001"}


def test_a_workbook_that_is_not_a_checklist_is_refused():
    with pytest.raises(WorkbookRefused):
        checklist.read(b"not a workbook")


def test_the_report_orders_observations_and_sets_response_dates(sterile):
    refs = _refs(sterile)
    answers = {r: ("Compliant", "", "") for r in refs[:50]}
    answers |= {refs[3]: ("Minor", "Logbook overwritten.", ""), refs[4]: ("Critical", "EM excursions not investigated.", ""),
                refs[5]: ("Recommendation", "Trend gowning failures.", "")}
    a = report.assemble(checklist.read(checklist.build(sterile, fields=FIELDS, answers=answers)), today=TODAY)
    assert [o["grade"] for o in a["observations"]] == ["critical", "minor", "recommendation"]
    assert [o["n"] for o in a["observations"]] == ["OBS-01", "OBS-02", "OBS-03"]
    assert [o["due"] for o in a["observations"]] == ["2026-12-16", "2027-01-30", None]
    assert a["worst"] == "critical" and "not acceptable" in a["conclusion"]
    name, z = report.bundle(a)
    files = zipfile.ZipFile(io.BytesIO(z)).namelist()
    assert name == "BLF-AUD-0142 audit documents.zip" and len(files) == 3
    text = "\n".join(p.text for p in Document(io.BytesIO(zipfile.ZipFile(io.BytesIO(z)).read(files[0]))).paragraphs)
    assert a["observations"][0]["req"]["quote"] in text and "EM excursions not investigated." in text


def test_a_checklist_that_is_not_ready_is_refused_with_every_problem(sterile):
    refs = _refs(sterile)
    with pytest.raises(report.ReportRefused) as e:
        report.assemble(checklist.read(checklist.build(sterile, answers={refs[0]: ("Major", "", "")})))
    problems = " ".join(e.value.problems)
    assert "Auditee" in problems and "Lead auditor" in problems and f"{refs[0]}: a Major grade needs the finding" in problems


def test_no_findings_gives_an_acceptable_conclusion(sterile):
    refs = _refs(sterile)
    a = report.assemble(checklist.read(checklist.build(sterile, fields=FIELDS, answers={refs[0]: ("Compliant", "", "")})))
    assert a["worst"] == "none" and a["observations"] == []


# --- the programme and the plan ---------------------------------------------------------------------

from app.audits import plan, programme  # noqa: E402

T = {t["id"]: t["title"] for t in scope.config()["site_types"]}
SUPPLIERS = [
    ["Ashford Biomanufacturing, Inc.", "Durham", T["sterile_cmo"], "Fill and finish", "Critical", date(2024, 3, 12), "Major observations", "No", "No"],
    ["Riverside Cold Chain Ltd", "Northampton", T["distributor"], "Storage", "Major", date(2023, 6, 1), "Minor observations only", "No", "Yes"],
    ["Nordic Vials AB", "Malmö", T["cmo"], "Primary packaging", "Critical", "", "Never audited", "No", "No"],
    ["Calibra Services", "Leeds", T["qc_lab"], "Calibration", "Minor", date(2022, 1, 10), "No observations", "No", "No"],
    ["Helix Analytics", "Basel", T["qc_lab"], "Release testing", "Major", date(2025, 9, 1), "Critical observations", "Yes", "No"],
    ["Quiet Supplies", "York", T["cmo"], "Excipients", "Major", date(2026, 6, 1), "No observations", "No", "No"],
]


def _programme(**kw):
    data = programme.template(client="Bluefield Therapeutics, Inc.", start=date(2027, 1, 1), suppliers=SUPPLIERS,
                              site_type="cmo", **kw)
    return programme.schedule(programme.read(data))


def test_the_programme_dates_each_supplier_by_its_rule():
    p = _programme()
    by = {a["name"]: a for a in p["audits"]}
    assert by["Helix Analytics"]["method"] == "Follow-up audit" and by["Helix Analytics"]["urgent"]
    assert by["Nordic Vials AB"]["planned"] == date(2027, 1, 1) and "Not yet audited" in by["Nordic Vials AB"]["reason"]
    assert by["Ashford Biomanufacturing, Inc."]["due"] == date(2025, 3, 12) and by["Ashford Biomanufacturing, Inc."]["overdue"]
    assert by["Riverside Cold Chain Ltd"]["due"] == date(2024, 12, 1)                 # quality signals halve 36 months
    assert by["Calibra Services"]["method"].startswith("Questionnaire") and by["Calibra Services"]["days"] == 0.5
    assert by["Quiet Supplies"]["due"] == date(2029, 6, 1) and not by["Quiet Supplies"]["in_year"]


def test_the_programme_spreads_the_load_and_keeps_urgent_audits_first():
    p = _programme()
    assert max(p["load"].values()) <= 4                     # not every first-time area in the first month
    first = p["months"][0].isoformat()[:7]
    assert all(a["planned"].isoformat()[:7] == first for a in p["audits"] if a["urgent"])
    assert all(a["planned"] <= a["window"][1] or not a["in_year"] for a in p["audits"])


def test_programme_inputs_that_are_not_complete_are_refused():
    bad = [["No Category Ltd", "", T["cmo"], "", "", date(2025, 1, 1), "No observations", "No", "No"]]
    inputs = programme.read(programme.template(start=date(2027, 1, 1), suppliers=bad, areas=[]))
    with pytest.raises(programme.ProgrammeRefused) as e:
        programme.schedule(inputs)
    assert any("category" in x for x in e.value.problems)


def test_the_programme_bundle_has_a_workbook_and_a_document():
    name, z = programme.bundle(_programme())
    files = sorted(zipfile.ZipFile(io.BytesIO(z)).namelist())
    assert [f.rsplit(".", 1)[1] for f in files] == ["docx", "xlsx"] and name.endswith(".zip")


def test_the_plan_fits_the_days_and_ends_with_the_closing_meeting(sterile):
    rows = plan.agenda(sterile, date(2027, 3, 2), date(2027, 3, 4), remote=False)
    assert rows[0]["what"].startswith("Opening meeting") and rows[-1]["what"].startswith("Closing meeting")
    assert {r["day"] for r in rows} == {date(2027, 3, 2), date(2027, 3, 3), date(2027, 3, 4)}
    assert all("09:00" <= r["from"] < r["to"] <= "17:00" for r in rows)
    covered = {r["what"].replace(" (continued)", "") for r in rows}
    assert {a["title"] for a in sterile["areas"]} <= covered
    one_day = plan.agenda(scope.build("distributor", ["GB"]), date(2027, 3, 2), date(2027, 3, 2), remote=True)
    assert not any(r["what"] == "Tour of the site" for r in one_day) and one_day[-1]["to"] <= "17:00"


def test_the_letter_wording_comes_from_the_audit_pack(sterile):
    refs = _refs(sterile)
    a = report.assemble(checklist.read(checklist.build(sterile, fields=FIELDS, answers={refs[0]: ("Major", "Gap.", "")})),
                        today=TODAY)
    letter = "\n".join(p.text for p in Document(io.BytesIO(report.letter_docx(a))).paragraphs)
    said = scope.config()["letter"]
    assert scope.fill(said["thanks_for_client"], client="Bluefield Therapeutics, Inc") in letter
    assert scope.fill(said["capa_request"], last_due="2026-12-31") in letter
    assert "{{" not in letter


def test_topics_whose_pack_is_not_approved_are_marked_and_the_notice_says_so():
    content = scope.build("distributor", ["GB"])
    first = content["areas"][0]["topics"][0]["type"]
    others = {t["type"] for a in content["areas"] for t in a["topics"]} - {first}
    scope.mark_approvals(content, audit_approved=True, approved_packs=others)
    assert content["notice"] == " ".join(scope.config()["pack_notice"].split())
    cells = checklist._sheet_cells(checklist.build(content), "Checklist")
    marked = [v for v in cells.values() if isinstance(v, str) and v.endswith("pack not SME-approved")]
    assert marked == [next(v for v in cells.values() if isinstance(v, str) and v.endswith(f"({first})  ·  pack not SME-approved"))]
    scope.mark_approvals(content, audit_approved=True, approved_packs=others | {first})
    assert content["notice"] == ""
