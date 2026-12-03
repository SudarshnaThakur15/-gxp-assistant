"""The audit report, observation letter and CAPA response form, from a filled checklist.

The findings, grades and documents are the auditor's, copied as written. Each observation quotes the requirement
it is graded against from the current knowledge pack, never from the workbook. The fixed sentences (conclusion,
letter) come from drafting/audit/audit.yaml. Every document is a draft for the auditor to review and sign.
"""

import io
import zipfile
from datetime import date, timedelta

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Mm, Pt

from app import drafting
from app.audits import scope
from app.sop import word as w
from app.training import sources as src

PAGE = w.PORTRAIT
TEXT_W = w.TEXT_W_MM
ORDER = ["critical", "major", "minor", "recommendation"]
STAMP = "DRAFT · FOR THE LEAD AUDITOR'S REVIEW"


class ReportRefused(ValueError):
    def __init__(self, problems: list[str]):
        super().__init__("The checklist is not ready for a report.")
        self.problems = problems


def assemble(filled: dict, *, today: date | None = None) -> dict:
    """Observations, counts and conclusion; refuses with every problem listed when the checklist is not ready."""
    today = today or date.today()
    grades = scope.grades()
    areas = scope.areas()
    problems = list(filled["problems"])
    f = filled["fields"]
    for key, label in (("auditee", "Auditee (company)"), ("start", "First audit day"), ("lead", "Lead auditor")):
        if not f.get(key):
            problems.append(f"Audit sheet: fill in “{label}”.")
    graded = [r for r in filled["rows"] if r["grade"]]
    if not graded:
        problems.append("No row on the Checklist sheet has a grade yet.")
    observations, by_area = [], {}
    for r in filled["rows"]:
        area_id = r["ref"].split("-")[0]
        stats = by_area.setdefault(area_id, {g: 0 for g in grades} | {"ungraded": 0})
        stats[r["grade"] or "ungraded"] += 1
        if not r["grade"] or not grades[r["grade"]]["finding"]:
            continue
        if not r["finding"]:
            problems.append(f"{r['ref']}: a {grades[r['grade']]['label']} grade needs the finding.")
            continue
        req = scope.requirement(r["key"])
        if req is None:
            problems.append(f"{r['ref']}: its requirement is no longer in the knowledge packs; download a new checklist.")
            continue
        days = grades[r["grade"]].get("respond_days")
        observations.append({**r, "label": grades[r["grade"]]["label"], "area": areas.get(area_id, {}).get("title", area_id),
                             "req": req, "due": (today + timedelta(days=days)).isoformat() if days else None})
    if problems:
        raise ReportRefused(problems)
    observations.sort(key=lambda o: (ORDER.index(o["grade"]), o["ref"]))
    for i, o in enumerate(observations, start=1):
        o["n"] = f"OBS-{i:02d}"
    worst = next((g for g in ("critical", "major", "minor") if any(o["grade"] == g for o in observations)), "none")
    counts = {g: sum(1 for r in filled["rows"] if r["grade"] == g) for g in grades}
    counts["ungraded"] = sum(1 for r in filled["rows"] if not r["grade"])
    sources = {}
    for r in graded:
        if r["grade"] in ("not_checked", "not_applicable"):
            continue
        req = scope.requirement(r["key"])
        if req:
            sources[req["source_title"]] = req["version"]
    return {"fields": f, "meta": filled["meta"], "observations": observations, "counts": counts, "by_area": by_area,
            "worst": worst, "conclusion": " ".join(scope.config()["conclusions"][worst].split()), "sources": sources,
            "date": today.isoformat(), "site_type": scope.site_types().get(filled["meta"]["site_type"], {}).get("title", ""),
            "notice": scope.notice()}   # the service sets it from the library


# --- Word ---------------------------------------------------------------------------------------

def _doc(title: str, number: str, footer: str, notice: str):
    doc = Document()
    w._style(doc, "Normal", size=10, after=6, base=None)
    w._style(doc, "Title", size=20, bold=True, colour=w.NAVY, after=4)
    w._style(doc, "Heading 1", size=13, bold=True, colour=w.NAVY, before=14, after=6, keep=True)
    w._style(doc, "Heading 2", size=11, bold=True, colour=w.INK, before=10, after=4, keep=True)
    section = doc.sections[0]
    w._page(section, PAGE, False)
    w._furniture(section, PAGE, meta=title, number=number, stamp=STAMP, approved=False,
                 notice=notice or None, signature=None, footer=footer)
    w._update_fields_on_open(doc)
    doc.core_properties.title = title
    return doc


def _rule_under(p) -> None:
    w._border(p._p.get_or_add_pPr(), "bottom", sz=6, space=2)


def _kv_table(doc, rows: list[tuple[str, str]]) -> None:
    widths = [48, TEXT_W - 48]
    t = w._table(doc, widths)
    for k, v in rows:
        cells = w._row(t, widths)
        w._cell_text(cells[0], [{"text": k, "strong": True}], fill=w.SHADE)
        w._cell_text(cells[1], [{"text": v or "—"}])
    w._after_table(doc)


def _grid(doc, header: list[str], rows: list[list[str]], widths: list[float]) -> None:
    t = w._table(doc, widths, header)
    for r in rows:
        cells = w._row(t, widths)
        for c, v in zip(cells, r):
            w._cell_text(c, [{"text": v}])
    w._after_table(doc)


def _dates(f: dict) -> str:
    return f["start"] if not f.get("end") or f["end"] == f["start"] else f"{f['start']} to {f['end']}"


def _on(f: dict) -> str:
    return f"on {f['start']}" if not f.get("end") or f["end"] == f["start"] else f"from {f['start']} to {f['end']}"


def _cite(req: dict) -> str:
    return src.cite(req["source"], req["locator"])


def _say(key: str, **values: str) -> str:
    """A fixed sentence of the letter or report (audit.yaml `letter`), filled in."""
    return scope.fill(scope.config()["letter"][key], **values)


def _bytes(doc) -> bytes:
    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()


def report_docx(a: dict) -> bytes:
    f = a["fields"]
    number = f.get("reference") or "Audit report"
    doc = _doc(f"Audit report · {f['auditee']}", number, f"Audit report · {f['auditee']} · {_dates(f)}", a["notice"])
    doc.add_paragraph("Audit report", style="Title")
    p = doc.add_paragraph(f"{f['auditee']}" + (f", {f['site']}" if f.get("site") else ""))
    p.runs[0].font.size, p.runs[0].font.color.rgb = Pt(12), w.GREY
    _kv_table(doc, [("Client", f.get("client", "")), ("Auditee", f["auditee"]), ("Site", f.get("site", "")),
                    ("Audit reference", f.get("reference", "")), ("Audit dates", _dates(f)), ("Mode", f.get("mode", "")),
                    ("Lead auditor", f["lead"]), ("Other auditors", f.get("auditors", "")),
                    ("Kind of site", a["site_type"]), ("Markets", ", ".join(a["meta"]["markets"])),
                    ("Report drafted", a["date"])])

    doc.add_paragraph("1. Summary", style="Heading 1")
    doc.add_paragraph(a["conclusion"])
    labels = {g["id"]: g["label"] for g in scope.config()["grades"]}
    rows = [[labels[g], str(a["counts"][g])] for g in ORDER + ["compliant", "not_checked", "not_applicable"]]
    if a["counts"]["ungraded"]:
        rows.append(["Not graded", str(a["counts"]["ungraded"])])
    _grid(doc, ["Grade", "Requirements"], rows, [70, 30])

    doc.add_paragraph("2. Scope", style="Heading 1")
    if f.get("scope_text"):
        doc.add_paragraph(f["scope_text"])
    areas = scope.areas()
    doc.add_paragraph("Areas covered: " + ", ".join(areas[x]["title"] for x in a["meta"]["areas"] if x in areas) + ".")
    doc.add_paragraph("Requirements were taken from:")
    for title, version in sorted(a["sources"].items()):
        doc.add_paragraph(f"{title}" + (f" ({version})" if version else ""), style="List Bullet")

    doc.add_paragraph("3. Observations", style="Heading 1")
    if not a["observations"]:
        doc.add_paragraph(_say("report_none"))
    for o in a["observations"]:
        h = doc.add_paragraph(f"{o['n']}  ·  {o['label']}  ·  {o['area']}", style="Heading 2")
        _rule_under(h)
        doc.add_paragraph(o["finding"])
        p = doc.add_paragraph()
        r = p.add_run("Requirement: ")
        r.bold = True
        r = p.add_run(f"“{o['req']['quote']}”")
        r.italic = True
        p.add_run(f" ({_cite(o['req'])}; checklist {o['ref']})").font.color.rgb = w.GREY
        if o["documents"]:
            p = doc.add_paragraph()
            p.add_run("Documents reviewed: ").bold = True
            p.add_run(o["documents"])
        p = doc.add_paragraph()
        p.add_run("Response: ").bold = True
        p.add_run(f"CAPA plan due by {o['due']}." if o["due"] else "No response required.")

    doc.add_paragraph("4. Coverage by area", style="Heading 1")
    rows = []
    for aid in a["meta"]["areas"]:
        s = a["by_area"].get(aid)
        if not s:
            continue
        obs = sum(s[g] for g in ORDER)
        rows.append([areas.get(aid, {}).get("title", aid), str(sum(v for k, v in s.items() if k not in ("not_applicable",))),
                     str(s["compliant"]), str(obs), str(s["not_checked"] + s["ungraded"])])
    _grid(doc, ["Area", "Requirements", "Compliant", "Observations", "Not checked"], rows, [70, 25, 25, 25, 25])

    doc.add_paragraph("5. Grading", style="Heading 1")
    _grid(doc, ["Grade", "Meaning", "Response"],
          [[g["label"], " ".join(g["meaning"].split()),
            f"{g['respond_days']} days" if g.get("respond_days") else ("None" if g["finding"] else "")]
           for g in scope.config()["grades"]], [28, 112, 30])

    doc.add_paragraph("6. Approval", style="Heading 1")
    _grid(doc, ["Role", "Name", "Signature", "Date"],
          [["Lead auditor", f["lead"], "", ""], ["Reviewed by", "", "", ""]], [35, 55, 45, 35])
    return _bytes(doc)


def letter_docx(a: dict) -> bytes:
    f = a["fields"]
    pqp = drafting.load_register()["pqp"]
    doc = _doc(f"Observation letter · {f['auditee']}", f.get("reference") or "Letter", f"{pqp['legal_name']} · observation letter", a["notice"])
    p = doc.add_paragraph(pqp["legal_name"])
    p.runs[0].bold, p.runs[0].font.size, p.runs[0].font.color.rgb = True, Pt(12), w.NAVY
    doc.add_paragraph(a["date"])
    doc.add_paragraph("\n".join(x for x in (f.get("contact"), f.get("contact_title"), f["auditee"], f.get("site")) if x))
    p = doc.add_paragraph()
    p.add_run(f"Audit of {f['auditee']} {_on(f)}" + (f" (reference {f['reference']})" if f.get("reference") else "")
              + ": observations").bold = True
    doc.add_paragraph(f"Dear {f.get('contact') or 'colleague'},")
    doc.add_paragraph((_say("thanks_for_client", client=f["client"].rstrip(".")) if f.get("client") else _say("thanks"))
                      + " " + a["conclusion"])
    due = [o for o in a["observations"] if o["due"]]
    if a["observations"]:
        n = len(a["observations"])
        doc.add_paragraph(_say("raised", observations=f"{n} observation{'s' if n != 1 else ''}"))
        _grid(doc, ["No.", "Grade", "Observation", "Requirement", "Response by"],
              [[o["n"], o["label"], o["finding"] if len(o["finding"]) <= 240 else o["finding"][:237] + "…",
                _cite(o["req"]), o["due"] or "No response needed"]
               for o in a["observations"]], [16, 20, 76, 36, 22])
    if due:
        doc.add_paragraph(_say("capa_request", last_due=max(o["due"] for o in due)))
    doc.add_paragraph(_say("questions"))
    doc.add_paragraph(_say("closing"))
    doc.add_paragraph(f"\n\n{f['lead']}\nLead auditor, {pqp['legal_name']}")
    return _bytes(doc)


def capa_form_docx(a: dict) -> bytes:
    f = a["fields"]
    doc = _doc(f"CAPA response form · {f['auditee']}", f.get("reference") or "CAPA form", f"CAPA response form · {f['auditee']}", a["notice"])
    doc.add_paragraph("CAPA response form", style="Title")
    doc.add_paragraph(_say("capa_intro", auditee=f["auditee"], dates=_on(f)))
    widths = [50, TEXT_W - 50]
    for o in a["observations"]:
        if not o["due"]:
            continue
        doc.add_paragraph(f"{o['n']} · {o['label']} · respond by {o['due']}", style="Heading 2")
        t = w._table(doc, widths)
        for k, v in (("Observation", o["finding"]),
                     ("Requirement", f"“{o['req']['quote']}” ({_cite(o['req'])})"),
                     ("Root cause", ""), ("Correction (immediate fix)", ""), ("Corrective action", ""), ("Preventive action", ""),
                     ("Responsible person", ""), ("Target date", ""), ("How effectiveness will be checked", "")):
            cells = w._row(t, widths)
            w._cell_text(cells[0], [{"text": k, "strong": True}], fill=w.SHADE)
            w._cell_text(cells[1], [{"text": v}])
            if not v:
                cells[1].paragraphs[0].paragraph_format.space_after = Pt(18)
        w._after_table(doc)
    if not any(o["due"] for o in a["observations"]):
        doc.add_paragraph(_say("capa_none"))
    return _bytes(doc)


def bundle(a: dict) -> tuple[str, bytes]:
    f = a["fields"]
    stem = "".join(ch for ch in (f.get("reference") or f["auditee"]) if ch.isalnum() or ch in " -_.").strip()[:60] or "audit"
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(f"{stem} audit report.docx", report_docx(a))
        z.writestr(f"{stem} observation letter.docx", letter_docx(a))
        z.writestr(f"{stem} CAPA response form.docx", capa_form_docx(a))
    return f"{stem} audit documents.zip", out.getvalue()
