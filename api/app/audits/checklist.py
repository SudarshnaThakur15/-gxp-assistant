"""The audit checklist workbook, and reading a filled one back.

Sheets: Audit (the audit's details, filled in by the auditor), Checklist (one row per requirement, grouped by
area, with a grade list and space for the finding), Records to request, Grading, and a hidden _meta sheet that
says how the checklist was made. Reading back uses only the grade, finding and documents columns and the hidden
key: the requirement text in the report always comes from the knowledge pack, not from the workbook.
"""

import io
import json
from datetime import date

import xlsxwriter

from app.audits import scope
from app.training import sources as src
from app.sow_workbook import WorkbookRefused, _sheet_cells

NAVY, LIGHT, INK, GREY = "#1F3A5F", "#E8EEF4", "#1C252E", "#55616D"
FIELDS = [   # (label, key) on the Audit sheet, from row 5 down
    ("Client", "client"), ("Auditee (company)", "auditee"), ("Site address", "site"), ("Audit reference", "reference"),
    ("First audit day", "start"), ("Last audit day", "end"), ("Mode (onsite or remote)", "mode"),
    ("Lead auditor", "lead"), ("Other auditors", "auditors"), ("Auditee contact name", "contact"),
    ("Auditee contact title", "contact_title"), ("Scope", "scope_text"),
]
FIRST_FIELD_ROW = 5          # 1-based row of the first field
HEADER_ROW = 4               # 1-based row of the Checklist header
COLS = ["Ref", "Area", "Topic", "Requirement (word for word)", "Source", "Grade", "Finding and evidence seen",
        "Documents reviewed", "key"]


def build(content: dict, *, client: str = "", auditee: str = "", site: str = "", reference: str = "",
          fields: dict | None = None, answers: dict | None = None) -> bytes:
    """`fields` pre-fills the Audit sheet ({key: text}); `answers` pre-fills rows ({ref: (grade label, finding,
    documents)}), for example from a previous audit."""
    out = io.BytesIO()
    wb = xlsxwriter.Workbook(out, {"in_memory": True})
    wb.set_properties({"title": f"Audit checklist: {content['site_type_title']}", "comments": content.get("notice", scope.notice())})
    f = {
        "title": wb.add_format({"bold": True, "font_size": 16, "font_color": NAVY, "font_name": "Arial"}),
        "note": wb.add_format({"italic": True, "font_size": 9, "font_color": GREY, "text_wrap": True, "font_name": "Arial", "valign": "top"}),
        "label": wb.add_format({"bold": True, "font_size": 10, "font_name": "Arial", "valign": "top", "font_color": INK}),
        "input": wb.add_format({"font_size": 10, "font_name": "Arial", "bg_color": "#FFF6C8", "border": 1, "border_color": "#9AA8B5",
                                "text_wrap": True, "valign": "top"}),
        "fixed": wb.add_format({"font_size": 10, "font_name": "Arial", "text_wrap": True, "valign": "top"}),
        "head": wb.add_format({"bold": True, "font_size": 10, "font_name": "Arial", "font_color": "white", "bg_color": NAVY,
                               "text_wrap": True, "valign": "vcenter", "border": 1, "border_color": NAVY}),
        "band": wb.add_format({"bold": True, "font_size": 11, "font_name": "Arial", "font_color": "white", "bg_color": "#2F7DA6"}),
        "topic": wb.add_format({"bold": True, "font_size": 10, "font_name": "Arial", "font_color": NAVY, "bg_color": LIGHT,
                                "text_wrap": True, "valign": "top"}),
        "cell": wb.add_format({"font_size": 9, "font_name": "Arial", "text_wrap": True, "valign": "top", "border": 1, "border_color": "#C9D3DC"}),
        "ref": wb.add_format({"font_size": 9, "font_name": "Arial", "valign": "top", "border": 1, "border_color": "#C9D3DC", "bold": True}),
        "grade": wb.add_format({"font_size": 9, "font_name": "Arial", "valign": "top", "border": 1, "border_color": "#9AA8B5", "bg_color": "#FFF6C8"}),
        "write": wb.add_format({"font_size": 9, "font_name": "Arial", "text_wrap": True, "valign": "top", "border": 1, "border_color": "#9AA8B5",
                                "bg_color": "#FFFBE6"}),
        "empty": wb.add_format({"italic": True, "font_size": 9, "font_name": "Arial", "font_color": GREY}),
    }
    grades = scope.config()["grades"]
    labels = [g["label"] for g in grades]
    areas_txt = ", ".join(a["title"] for a in content["areas"])

    # --- Audit
    ws = wb.add_worksheet("Audit")
    ws.set_column(0, 0, 28)
    ws.set_column(1, 1, 80)
    ws.write(0, 0, "Audit checklist", f["title"])
    ws.merge_range(1, 0, 2, 1, (content.get("notice", scope.notice()) + " Fill in the yellow cells, then grade every row on "
                   "the Checklist sheet. Upload the workbook to the assistant to draft the report.").strip(), f["note"])
    ws.write(HEADER_ROW - 1, 0, "Audit details", f["label"])
    prefill = {"client": client, "auditee": auditee, "site": site, "reference": reference} | (fields or {})
    answers = answers or {}
    for i, (label, key) in enumerate(FIELDS):
        r = FIRST_FIELD_ROW - 1 + i
        ws.write(r, 0, label, f["label"])
        ws.write(r, 1, prefill.get(key, ""), f["input"])
    r = FIRST_FIELD_ROW - 1 + len(FIELDS) + 1
    for label, value in (("Site type", content["site_type_title"]), ("Markets", ", ".join(content["markets"])),
                         ("Areas", areas_txt), ("Requirements", str(content["count"])),
                         ("Made", date.today().isoformat())):
        ws.write(r, 0, label, f["label"])
        ws.write(r, 1, value, f["fixed"])
        r += 1

    # --- Checklist
    ws = wb.add_worksheet("Checklist")
    widths = [9, 16, 22, 70, 26, 14, 50, 28, 4]
    for i, w in enumerate(widths):
        ws.set_column(i, i, w)
    ws.set_column(8, 8, 4, None, {"hidden": True})
    ws.write(0, 0, f"Audit checklist: {content['site_type_title']} ({', '.join(content['markets'])})", f["title"])
    ws.merge_range(1, 0, 1, 7, "Grade every row from the list. A Critical, Major, Minor or Recommendation grade needs the "
                   "finding: what you saw, where, and the document or record that shows it.", f["note"])
    ws.set_row(HEADER_ROW - 1, 30)
    for i, h in enumerate(COLS):
        ws.write(HEADER_ROW - 1, i, h, f["head"])
    row = HEADER_ROW
    first_data = row
    for a in content["areas"]:
        ws.merge_range(row, 0, row, 7, f"{a['id']}  {a['title']}", f["band"])
        row += 1
        if not a["topics"]:
            ws.merge_range(row, 0, row, 7, "No requirements in the knowledge packs for this kind of site in this area yet. "
                           "Use your own questions and record them as findings.", f["empty"])
            row += 1
            continue
        for t in a["topics"]:
            ws.merge_range(row, 0, row, 7, f"{t['title']} ({t['type']})"
                           + ("  ·  pack not SME-approved" if t.get("approved") is False else ""), f["topic"])
            row += 1
            for q in t["requirements"]:
                ws.write(row, 0, q["ref"], f["ref"])
                ws.write(row, 1, a["title"], f["cell"])
                ws.write(row, 2, t["title"], f["cell"])
                ws.write(row, 3, q["quote"], f["cell"])
                ws.write(row, 4, src.cite(q["source"], q["locator"]), f["cell"])
                given = answers.get(q["ref"], ("", "", ""))
                ws.write(row, 5, given[0], f["grade"])
                ws.write(row, 6, given[1], f["write"])
                ws.write(row, 7, given[2] if len(given) > 2 else "", f["write"])
                ws.write(row, 8, q["key"])
                row += 1
    last = row - 1
    ws.data_validation(first_data, 5, last, 5, {"validate": "list", "source": labels,
                                                "error_title": "Grade", "error_message": "Choose a grade from the list."})
    tones = {"Critical": "#F4C7C3", "Major": "#F9D9B5", "Minor": "#FCEFB4", "Recommendation": "#D6E6F5", "Compliant": "#D4EDDA"}
    for label, colour in tones.items():
        ws.conditional_format(first_data, 5, last, 5, {"type": "cell", "criteria": "==", "value": f'"{label}"',
                                                       "format": wb.add_format({"bg_color": colour})})
    ws.freeze_panes(HEADER_ROW, 1)
    ws.autofilter(HEADER_ROW - 1, 0, last, 7)

    # --- Records to request
    ws = wb.add_worksheet("Records to request")
    for i, w in enumerate((30, 40, 60)):
        ws.set_column(i, i, w)
    for i, h in enumerate(("Area", "Topic", "Record")):
        ws.write(0, i, h, f["head"])
    r = 1
    for a in content["areas"]:
        for t in a["topics"]:
            for rec in t["records"]:
                ws.write_row(r, 0, [a["title"], t["title"], rec], f["cell"])
                r += 1

    # --- Grading
    ws = wb.add_worksheet("Grading")
    for i, w in enumerate((16, 90, 18)):
        ws.set_column(i, i, w)
    for i, h in enumerate(("Grade", "Meaning", "Response within")):
        ws.write(0, i, h, f["head"])
    for i, g in enumerate(grades, start=1):
        days = f"{g['respond_days']} days" if g.get("respond_days") else ("No response needed" if g["finding"] else "")
        ws.write_row(i, 0, [g["label"], " ".join(g["meaning"].split()), days], f["cell"])

    # --- how this checklist was made (hidden)
    ws = wb.add_worksheet("_meta")
    ws.hide()
    ws.write(0, 0, json.dumps({"kind": "gxp-audit-checklist", "version": 1, "site_type": content["site_type"],
                               "markets": content["markets"], "areas": [a["id"] for a in content["areas"]],
                               "profile": content["profile"], "packs": content["packs"], "config": content["config"],
                               "made": date.today().isoformat()}))
    wb.close()
    return out.getvalue()


def read(data: bytes) -> dict:
    """The filled checklist: the audit's details, the meta record and every row with its grade and finding.
    Raises WorkbookRefused when the file is not a checklist made by this tool."""
    meta_cells = _sheet_cells(data, "_meta")
    try:
        meta = json.loads(meta_cells.get((1, 1), ""))
        assert meta.get("kind") == "gxp-audit-checklist"
    except Exception as e:
        raise WorkbookRefused("This is not an audit checklist downloaded from the assistant.") from e
    audit = _sheet_cells(data, "Audit")
    fields = {key: str(audit.get((FIRST_FIELD_ROW + i, 2), "") or "").strip() for i, (_, key) in enumerate(FIELDS)}
    for key in ("start", "end"):   # a date typed into Excel comes back as a serial number
        v = audit.get((FIRST_FIELD_ROW + [k for _, k in FIELDS].index(key), 2))
        if isinstance(v, float):
            fields[key] = date.fromordinal(date(1899, 12, 30).toordinal() + int(v)).isoformat()
    cells = _sheet_cells(data, "Checklist")
    by_label = {g["label"].lower(): g["id"] for g in scope.config()["grades"]}
    rows, bad = [], []
    max_row = max((r for r, _ in cells), default=0)
    for r in range(HEADER_ROW + 1, max_row + 1):
        key = cells.get((r, 9))
        if not key:
            continue
        label = str(cells.get((r, 6), "") or "").strip()
        grade = by_label.get(label.lower()) if label else None
        if label and grade is None:
            bad.append(f"{cells.get((r, 1))}: “{label}” is not a grade on the list.")
        rows.append({"ref": str(cells.get((r, 1), "")), "key": str(key), "grade": grade,
                     "finding": str(cells.get((r, 7), "") or "").strip(), "documents": str(cells.get((r, 8), "") or "").strip()})
    return {"meta": meta, "fields": fields, "rows": rows, "problems": bad}
