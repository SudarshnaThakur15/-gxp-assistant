"""The audit programme: suppliers and self-inspection areas in, a dated schedule with its reasons out.

The person fills in a template (suppliers with their category and last audit; self-inspection areas with their
risk), and the rules in drafting/audit/audit.yaml set when each audit is due and why. The programme comes back as
a workbook (schedule, calendar of audit days by month, rules) and a Word document for approval.
"""

import io
import json
import re
import zipfile
from calendar import month_abbr
from datetime import date

import xlsxwriter
from docx.shared import Pt

from app import drafting
from app.audits import scope
from app.sop import word as w
from app.sow_workbook import WorkbookRefused, _sheet_cells
from app.training import sources as src

RESULTS = ["Never audited", "No observations", "Minor observations only", "Major observations", "Critical observations"]
YES_NO = ["No", "Yes"]
NAVY, LIGHT, GREY = "#1F3A5F", "#E8EEF4", "#55616D"
SUP_COLS = ["Supplier", "Site", "Kind of site", "What they supply or do", "Category", "Last audit", "Last audit result",
            "Open regulatory action", "Quality signals since last audit", "Notes"]
SI_COLS = ["Area", "Include", "Risk", "Last inspected"]


def _cfg() -> dict:
    return scope.config()["programme"]


def add_months(d: date, months: int) -> date:
    y, m = divmod(d.month - 1 + months, 12)
    year, month = d.year + y, m + 1
    days = [31, 29 if year % 4 == 0 and (year % 100 or year % 400 == 0) else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    return date(year, month, min(d.day, days[month - 1]))


def parse_date(v) -> date | None:
    if v in (None, ""):
        return None
    if isinstance(v, float):
        return date.fromordinal(date(1899, 12, 30).toordinal() + int(v))
    s = str(v).strip()
    for pat, order in ((r"(\d{4})-(\d{1,2})-(\d{1,2})$", "ymd"), (r"(\d{1,2})[/.](\d{1,2})[/.](\d{4})$", "dmy")):
        m = re.match(pat, s)
        if m:
            a, b, c = (int(x) for x in m.groups())
            try:
                return date(a, b, c) if order == "ymd" else date(c, b, a)
            except ValueError:
                return None
    raise ValueError(s)


# --- the template ----------------------------------------------------------------------------------

def template(*, client: str = "", start: date | None = None, sites: list[dict] | None = None, site_type: str | None = None,
             suppliers: list[list] | None = None, areas: list[list] | None = None, notice: str | None = None) -> bytes:
    """The blank programme template; `sites` (from the client register) and `suppliers`/`areas` rows pre-fill it."""
    start = start or date(date.today().year + 1, 1, 1)
    types = scope.config()["site_types"]
    out = io.BytesIO()
    wb = xlsxwriter.Workbook(out, {"in_memory": True})
    f = {
        "title": wb.add_format({"bold": True, "font_size": 16, "font_color": NAVY, "font_name": "Arial"}),
        "note": wb.add_format({"italic": True, "font_size": 9, "font_color": GREY, "text_wrap": True, "font_name": "Arial", "valign": "top"}),
        "label": wb.add_format({"bold": True, "font_size": 10, "font_name": "Arial"}),
        "head": wb.add_format({"bold": True, "font_size": 10, "font_name": "Arial", "font_color": "white", "bg_color": NAVY, "text_wrap": True,
                               "valign": "vcenter"}),
        "input": wb.add_format({"font_size": 10, "font_name": "Arial", "bg_color": "#FFF6C8", "border": 1, "border_color": "#9AA8B5",
                                "text_wrap": True, "valign": "top"}),
        "date": wb.add_format({"font_size": 10, "font_name": "Arial", "bg_color": "#FFF6C8", "border": 1, "border_color": "#9AA8B5",
                               "num_format": "yyyy-mm-dd", "valign": "top"}),
        "fixed": wb.add_format({"font_size": 10, "font_name": "Arial", "text_wrap": True, "valign": "top", "border": 1, "border_color": "#C9D3DC"}),
    }
    ws = wb.add_worksheet("Programme")
    ws.set_column(0, 0, 26)
    ws.set_column(1, 1, 60)
    ws.write(0, 0, "Audit programme: inputs", f["title"])
    ws.merge_range(1, 0, 2, 1, ((scope.notice() if notice is None else notice) + " List the suppliers on the Suppliers sheet "
                   "and the areas on the Self-inspection sheet, then upload the workbook to the assistant to draft the "
                   "programme.").strip(), f["note"])
    ws.write(4, 0, "Client", f["label"])
    ws.write(4, 1, client, f["input"])
    ws.write(5, 0, "Programme starts", f["label"])
    ws.write_datetime(5, 1, _dt(start), f["date"])
    ws.write(6, 0, "Prepared by", f["label"])
    ws.write(6, 1, "", f["input"])

    ws = wb.add_worksheet("Suppliers")
    for i, wdt in enumerate((30, 34, 34, 34, 12, 13, 22, 14, 18, 30)):
        ws.set_column(i, i, wdt)
    ws.set_row(0, 32)
    for i, h in enumerate(SUP_COLS):
        ws.write(0, i, h, f["head"])
    rows = suppliers or [[s.get("name", ""), s.get("address", "")] for s in (sites or [])]
    n = max(len(rows) + 20, 40)
    for r in range(1, n + 1):
        given = rows[r - 1] if r - 1 < len(rows) else []
        for c in range(len(SUP_COLS)):
            v = given[c] if c < len(given) else ""
            if c == 5 and isinstance(v, date):
                ws.write_datetime(r, c, _dt(v), f["date"])
            elif c == 5:
                ws.write(r, c, v, f["date"])
            else:
                ws.write(r, c, v, f["input"])
    lists = wb.add_worksheet("Lists")
    lists.hide()
    for i, t in enumerate(types):
        lists.write(i, 0, t["title"])
    ws.data_validation(1, 2, n, 2, {"validate": "list", "source": f"=Lists!$A$1:$A${len(types)}"})
    ws.data_validation(1, 4, n, 4, {"validate": "list", "source": [c["label"] for c in _cfg()["categories"].values()]})
    ws.data_validation(1, 5, n, 5, {"validate": "date", "criteria": ">", "value": _dt(date(1990, 1, 1)),
                                    "error_message": "Enter a date (yyyy-mm-dd)."})
    ws.data_validation(1, 6, n, 6, {"validate": "list", "source": RESULTS})
    ws.data_validation(1, 7, n, 8, {"validate": "list", "source": YES_NO})
    ws.freeze_panes(1, 1)

    ws = wb.add_worksheet("Self-inspection")
    for i, wdt in enumerate((46, 10, 12, 16)):
        ws.set_column(i, i, wdt)
    for i, h in enumerate(SI_COLS):
        ws.write(0, i, h, f["head"])
    usual = set(scope.site_types()[site_type]["areas"]) if site_type in scope.site_types() else None
    given_areas = {a[0]: a for a in (areas or [])}
    for r, a in enumerate(scope.config()["areas"], start=1):
        g = given_areas.get(a["title"], [])
        ws.write(r, 0, a["title"], f["fixed"])
        ws.write(r, 1, g[1] if len(g) > 1 else ("Yes" if usual is None or a["id"] in usual else "No"), f["input"])
        ws.write(r, 2, g[2] if len(g) > 2 else "Medium", f["input"])
        if len(g) > 3 and isinstance(g[3], date):
            ws.write_datetime(r, 3, _dt(g[3]), f["date"])
        else:
            ws.write(r, 3, g[3] if len(g) > 3 else "", f["date"])
    last = len(scope.config()["areas"])
    ws.data_validation(1, 1, last, 1, {"validate": "list", "source": YES_NO})
    ws.data_validation(1, 2, last, 2, {"validate": "list", "source": [v["label"] for v in _cfg()["self_inspection"].values()]})

    ws = wb.add_worksheet("_meta")
    ws.hide()
    ws.write(0, 0, json.dumps({"kind": "gxp-audit-programme-template", "version": 1, "config": scope.config()["_sha"]}))
    wb.close()
    return out.getvalue()


def _dt(d: date):
    from datetime import datetime
    return datetime(d.year, d.month, d.day)


def read(data: bytes) -> dict:
    meta = _sheet_cells(data, "_meta")
    try:
        assert json.loads(meta.get((1, 1), ""))["kind"] == "gxp-audit-programme-template"
    except Exception as e:
        raise WorkbookRefused("This is not an audit programme template downloaded from the assistant.") from e
    problems: list[str] = []
    head = _sheet_cells(data, "Programme")
    try:
        start = parse_date(head.get((6, 2)))
    except ValueError:
        start = None
    if start is None:
        problems.append("Programme sheet: give the date the programme starts.")
    types = {t["title"].lower(): t["id"] for t in scope.config()["site_types"]}
    cats = {c["label"].lower(): k for k, c in _cfg()["categories"].items()}
    results = {r.lower(): i for i, r in enumerate(RESULTS)}
    sup = _sheet_cells(data, "Suppliers")
    suppliers = []
    for r in range(2, max((k[0] for k in sup), default=1) + 1):
        vals = [sup.get((r, c + 1), "") for c in range(len(SUP_COLS))]
        name = str(vals[0] or "").strip()
        if not name and not any(str(v).strip() for v in vals[2:9]):
            continue
        where = f"Suppliers row {r} ({name or 'no name'})"
        if not name:
            problems.append(f"{where}: give the supplier's name.")
            continue
        kind = types.get(str(vals[2]).strip().lower())
        cat = cats.get(str(vals[4]).strip().lower())
        res = results.get(str(vals[6]).strip().lower()) if str(vals[6]).strip() else None
        try:
            last = parse_date(vals[5])
        except ValueError:
            problems.append(f"{where}: “{vals[5]}” is not a date.")
            last = None
        if kind is None:
            problems.append(f"{where}: choose the kind of site from the list.")
        if cat is None:
            problems.append(f"{where}: choose the category (Critical, Major or Minor).")
        if str(vals[6]).strip() and res is None:
            problems.append(f"{where}: choose the last audit result from the list.")
        never = res == 0 or (last is None and res is None)
        if last is None and not never:
            problems.append(f"{where}: give the date of the last audit, or choose “Never audited”.")
        suppliers.append({"name": name, "site": str(vals[1]).strip(), "site_type": kind, "supplies": str(vals[3]).strip(),
                          "category": cat, "last": last, "never": never, "result": res,
                          "regulatory": str(vals[7]).strip().lower() == "yes", "signals": str(vals[8]).strip().lower() == "yes",
                          "notes": str(vals[9]).strip()})
    si = _sheet_cells(data, "Self-inspection")
    risks = {v["label"].lower(): k for k, v in _cfg()["self_inspection"].items()}
    by_title = {a["title"]: a["id"] for a in scope.config()["areas"]}
    areas = []
    for r in range(2, max((k[0] for k in si), default=1) + 1):
        title = str(si.get((r, 1), "")).strip()
        if not title or str(si.get((r, 2), "")).strip().lower() != "yes":
            continue
        risk = risks.get(str(si.get((r, 3), "")).strip().lower())
        if risk is None:
            problems.append(f"Self-inspection: choose the risk for “{title}”.")
            continue
        try:
            last = parse_date(si.get((r, 4)))
        except ValueError:
            problems.append(f"Self-inspection: “{si.get((r, 4))}” is not a date for “{title}”.")
            last = None
        areas.append({"id": by_title.get(title, title), "title": title, "risk": risk, "last": last})
    if not suppliers and not areas:
        problems.append("List at least one supplier or include at least one self-inspection area.")
    return {"client": str(head.get((5, 2), "")).strip(), "start": start, "by": str(head.get((7, 2), "")).strip(),
            "suppliers": suppliers, "areas": areas, "problems": problems}


# --- the schedule ----------------------------------------------------------------------------------

class ProgrammeRefused(ValueError):
    def __init__(self, problems: list[str]):
        super().__init__("The programme inputs are not complete.")
        self.problems = problems


def schedule(inputs: dict) -> dict:
    if inputs["problems"]:
        raise ProgrammeRefused(inputs["problems"])
    cfg = _cfg()
    start = inputs["start"]
    end = add_months(start, 12)
    audits = []
    for s in inputs["suppliers"]:
        cat = cfg["categories"][s["category"]]
        due, method, reason, urgent = None, cat["method"], None, False
        for rule in cfg["supplier_rules"]:
            hit = {"never_audited": s["never"] and s["category"] in rule.get("categories", []),
                   "last_critical": s["result"] == 4, "regulatory_action": s["regulatory"],
                   "last_major": s["result"] == 3, "quality_signal": s["signals"] and s["last"] is not None,
                   "always": True}[rule["when"]]
            if not hit:
                continue
            if rule["when"] == "never_audited":
                due = start
            elif rule["when"] == "regulatory_action":
                due = add_months(start, rule["months"])
            elif rule.get("halve"):
                due = add_months(s["last"], cat["interval_months"] // 2)
            elif "months" in rule:
                due = add_months(s["last"], rule["months"])
            else:
                due = add_months(s["last"], cat["interval_months"]) if s["last"] else start
            method = rule.get("method", method)
            reason = " ".join(rule["reason"].split())
            urgent = rule["when"] in ("never_audited", "last_critical")
            break
        if s["category"] == "minor" and method not in ("Follow-up audit", "For-cause audit"):
            method = cat["method"]
        days = cfg["days"].get(s["site_type"], 2)
        if method == cat["method"] == _cfg()["categories"]["minor"]["method"]:
            days = 0.5
        elif method in ("Follow-up audit", "For-cause audit") or method.startswith("Remote"):
            days = max(1, days - 1)
        audits.append(_entry("Supplier", s["name"], s["site"], cat["label"], method, days, due, start, end, reason,
                             s["last"], urgent=urgent, extra={"supplies": s["supplies"],
                                               "site_type": scope.site_types()[s["site_type"]]["title"]}))
    for a in inputs["areas"]:
        risk = cfg["self_inspection"][a["risk"]]
        due = add_months(a["last"], risk["interval_months"]) if a["last"] else start
        reason = " ".join(cfg["self_inspection_reason"].split()) + (" Not inspected before." if not a["last"] else "")
        audits.append(_entry("Self-inspection", a["title"], "", risk["label"], "Self-inspection", 1, due, start, end, reason, a["last"],
                             first_time=a["last"] is None))
    months = [add_months(date(start.year, start.month, 1), i) for i in range(12)]
    _level(audits, months, start, end)
    audits.sort(key=lambda x: (x["planned"], x["kind"], x["name"]))
    load = {m.isoformat()[:7]: sum(x["days"] for x in audits if x["in_year"] and x["planned"].isoformat()[:7] == m.isoformat()[:7])
            for m in months}
    return {"client": inputs["client"], "by": inputs["by"], "start": start, "end": end, "audits": audits, "months": months,
            "load": load, "overdue": sum(1 for x in audits if x["overdue"]),
            "in_year": sum(1 for x in audits if x["in_year"]), "days": sum(x["days"] for x in audits if x["in_year"])}


def _entry(kind, name, site, level, method, days, due, start, end, reason, last, *, urgent=False, first_time=False,
           extra=None) -> dict:
    overdue = due < start
    # the months the audit may be planned in: urgent ones at once, other overdue ones within three months, an area
    # never inspected at any time in the year, and anything else up to two months before it is due
    if urgent:
        window = (start, max(start, due))
    elif overdue:
        window = (start, add_months(start, 2))
    elif first_time:
        window = (start, add_months(start, 11))
        due = add_months(start, 11)
    else:
        window = (max(start, add_months(due, -2)), due)
    return {"kind": kind, "name": name, "site": site, "level": level, "method": method, "days": days, "due": due,
            "planned": None, "window": window, "overdue": overdue, "urgent": urgent, "in_year": window[0] < end,
            "reason": reason, "last": last, **(extra or {})}


def _level(audits: list[dict], months: list[date], start: date, end: date) -> None:
    """Spread the audits over the year: each goes into the least loaded month of its window (the earliest on a tie),
    the tightest windows first, so urgent audits stay at the start and the rest do not pile up in one month."""
    load = {m: 0.0 for m in months}
    key = lambda d: date(d.year, d.month, 1)  # noqa: E731
    for a in sorted(audits, key=lambda x: (not x["urgent"], x["window"][1], -x["days"], x["name"])):
        lo, hi = key(a["window"][0]), key(a["window"][1])
        choices = [m for m in months if lo <= m <= hi]
        if not choices:          # due after this programme year
            a["planned"], a["in_year"] = a["due"], False
            continue
        best = min(choices, key=lambda m: (load[m], m)) if not a["urgent"] else choices[0]
        load[best] += a["days"]
        a["planned"] = max(best, start) if best != key(a["due"]) else max(a["due"], start)


# --- outputs ------------------------------------------------------------------------------------

def workbook(p: dict) -> bytes:
    out = io.BytesIO()
    wb = xlsxwriter.Workbook(out, {"in_memory": True})
    hd = wb.add_format({"bold": True, "font_size": 10, "font_name": "Arial", "font_color": "white", "bg_color": NAVY, "text_wrap": True,
                        "valign": "vcenter"})
    cell = wb.add_format({"font_size": 9, "font_name": "Arial", "text_wrap": True, "valign": "top", "border": 1, "border_color": "#C9D3DC"})
    late = wb.add_format({"font_size": 9, "font_name": "Arial", "text_wrap": True, "valign": "top", "border": 1, "border_color": "#C9D3DC",
                          "bg_color": "#FBEAEA", "font_color": "#B42318", "bold": True})
    title = wb.add_format({"bold": True, "font_size": 16, "font_color": NAVY, "font_name": "Arial"})
    note = wb.add_format({"italic": True, "font_size": 9, "font_color": GREY, "font_name": "Arial", "text_wrap": True})
    mark = wb.add_format({"font_size": 9, "font_name": "Arial", "align": "center", "bg_color": "#2F7DA6", "font_color": "white", "border": 1,
                          "border_color": "#C9D3DC"})
    tot = wb.add_format({"bold": True, "font_size": 9, "font_name": "Arial", "align": "center", "bg_color": LIGHT, "border": 1,
                         "border_color": "#C9D3DC"})
    ws = wb.add_worksheet("Programme")
    cols = ["Planned", "Due by", "Audit", "Type", "Category or risk", "Method", "Days", "Last audit", "Why this date"]
    for i, wdt in enumerate((11, 11, 34, 15, 14, 26, 6, 11, 60)):
        ws.set_column(i, i, wdt)
    ws.write(0, 0, f"Audit programme {p['start'].isoformat()} to {add_months(p['start'], 12).isoformat()}" + (f": {p['client']}" if p["client"] else ""), title)
    ws.write(1, 0, p.get("notice", scope.notice()), note)
    for i, h in enumerate(cols):
        ws.write(3, i, h, hd)
    r = 4
    for a in p["audits"]:
        planned = a["planned"].isoformat()[:7] if a["in_year"] else "Later"
        vals = [planned, a["due"].isoformat(), a["name"] + (f" ({a['site']})" if a["site"] else ""), a["kind"], a["level"],
                a["method"], a["days"], a["last"].isoformat() if a["last"] else "Never", ("OVERDUE. " if a["overdue"] else "") + a["reason"]]
        for c, v in enumerate(vals):
            ws.write(r, c, v, late if a["overdue"] and c in (0, 1) else cell)
        r += 1
    ws.freeze_panes(4, 3)
    ws.autofilter(3, 0, r - 1, len(cols) - 1)

    ws = wb.add_worksheet("Calendar")
    ws.set_column(0, 0, 40)
    ws.set_column(1, 12, 7)
    ws.write(0, 0, "Audit days by month", title)
    ws.write(2, 0, "Audit", hd)
    for i, m in enumerate(p["months"], start=1):
        ws.write(2, i, f"{month_abbr[m.month]} {str(m.year)[2:]}", hd)
    r = 3
    for a in [x for x in p["audits"] if x["in_year"]]:
        ws.write(r, 0, a["name"], cell)
        for i, m in enumerate(p["months"], start=1):
            on = a["planned"].isoformat()[:7] == m.isoformat()[:7]
            ws.write(r, i, a["days"] if on else "", mark if on else cell)
        r += 1
    ws.write(r, 0, "Audit days", tot)
    for i, m in enumerate(p["months"], start=1):
        ws.write(r, i, p["load"][m.isoformat()[:7]], tot)
    ws.freeze_panes(3, 1)

    ws = wb.add_worksheet("Rules")
    ws.set_column(0, 0, 30)
    ws.set_column(1, 1, 100)
    for i, (k, v) in enumerate(_rule_rows()):
        ws.write(i, 0, k, hd if i == 0 else cell)
        ws.write(i, 1, v, hd if i == 0 else cell)
    wb.close()
    return out.getvalue()


def _rule_rows() -> list[tuple[str, str]]:
    cfg = _cfg()
    rows = [("Rule", "How the date is set")]
    for k, c in cfg["categories"].items():
        rows.append((f"{c['label']} supplier", f"Every {c['interval_months'] // 12} years: {c['method'].lower()}."))
    for r in cfg["supplier_rules"]:
        if r["when"] != "always":
            rows.append((r["when"].replace("_", " ").capitalize(), " ".join(r["reason"].split())))
    for k, v in cfg["self_inspection"].items():
        rows.append((f"Self-inspection, {v['label'].lower()} risk", f"Every {v['interval_months']} months."))
    return rows


def document(p: dict) -> bytes:
    from app.audits.report import _doc, _grid, _kv_table, _bytes
    doc = _doc(f"Audit programme{' · ' + p['client'] if p['client'] else ''}", "Audit programme",
               f"Audit programme {p['start'].isoformat()} to {p['end'].isoformat()}", p.get("notice", scope.notice()))
    doc.add_paragraph("Audit programme", style="Title")
    _kv_table(doc, [("Client", p["client"]), ("Period", f"{p['start'].isoformat()} to {p['end'].isoformat()}"),
                    ("Prepared by", p["by"]), ("Audits in the period", str(p["in_year"])),
                    ("Audit days in the period", f"{p['days']:g}"), ("Overdue at the start", str(p["overdue"]))])
    doc.add_paragraph("1. Purpose and basis", style="Heading 1")
    doc.add_paragraph("This programme sets when each supplier is audited and each area is self-inspected during the period, "
                      "with the reason for each date. The frequency follows the risk of each supplier and area.")
    for key in _cfg()["basis"]:
        q = src.quote(key)
        p_ = doc.add_paragraph()
        p_.add_run(f"“{q['quote']}”").italic = True
        p_.add_run(f" ({q['cite']})").font.color.rgb = w.GREY
    doc.add_paragraph("2. How dates are set", style="Heading 1")
    _grid(doc, ["Rule", "How the date is set"], [list(r) for r in _rule_rows()[1:]], [50, w.TEXT_W_MM - 50])
    doc.add_paragraph("3. Schedule", style="Heading 1")
    rows = [[a["planned"].isoformat()[:7] if a["in_year"] else "Later", a["name"] + (f", {a['site']}" if a["site"] else ""),
             f"{a['kind']} · {a['level']}", a["method"], f"{a['days']:g}", ("Overdue. " if a["overdue"] else "") + a["reason"]]
            for a in p["audits"]]
    _grid(doc, ["Planned", "Audit", "Type", "Method", "Days", "Why this date"], rows, [16, 38, 24, 28, 10, w.TEXT_W_MM - 116])
    doc.add_paragraph("4. Audit days by quarter", style="Heading 1")
    quarters: dict[str, float] = {}
    for m in p["months"]:
        key = f"{m.year} Q{(m.month - 1) // 3 + 1}"
        quarters[key] = quarters.get(key, 0) + p["load"][m.isoformat()[:7]]
    _grid(doc, ["Quarter", "Audit days"], [[k, f"{v:g}"] for k, v in quarters.items()], [60, 30])
    doc.add_paragraph("5. Approval", style="Heading 1")
    _grid(doc, ["Role", "Name", "Signature", "Date"], [["Prepared by", p["by"], "", ""], ["Approved by (Quality)", "", "", ""]],
          [40, 55, 45, 30])
    return _bytes(doc)


def bundle(p: dict) -> tuple[str, bytes]:
    stem = re.sub(r"[^\w .-]+", "", f"{p['client'] or 'Audit'} programme {p['start'].year}").strip()[:60]
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(f"{stem}.xlsx", workbook(p))
        z.writestr(f"{stem}.docx", document(p))
    return f"{stem}.zip", out.getvalue()


def register_sites(client_id: str) -> tuple[str, list[dict]]:
    c = drafting.load_register()["clients"].get(client_id)
    return (c["legal_name"], c.get("sites") or []) if c else ("", [])
