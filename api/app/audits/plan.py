"""The audit plan for one audit: scope, standards, team, a timed agenda and the records to request in advance.

Time on each area is shared out in proportion to the number of requirements the checklist has for it (at least
`min_area_minutes`), around a fixed day (start, lunch, end), an opening meeting on the first day and the auditors'
wrap-up and closing meeting on the last. The same choices as the checklist give the same areas and requirements.
"""

from datetime import date, timedelta

from app.audits import scope
from app.audits.report import _bytes, _doc, _grid, _kv_table
from app.sop import word as w


def _min(t: str) -> int:
    h, m = t.split(":")
    return int(h) * 60 + int(m)


def _hhmm(m: int) -> str:
    return f"{m // 60:02d}:{m % 60:02d}"


def agenda(content: dict, start: date, end: date, *, remote: bool) -> list[dict]:
    cfg = scope.config()["plan"]
    days = [start + timedelta(days=i) for i in range((end - start).days + 1)]
    day0, day1 = _min(cfg["day_start"]), _min(cfg["day_end"])
    lunch0, lunch1 = (_min(x) for x in cfg["lunch"])
    tour = 0 if remote else 45
    fixed = cfg["opening_minutes"] + tour + cfg["wrap_up_minutes"] + cfg["closing_minutes"]
    available = len(days) * (day1 - day0 - (lunch1 - lunch0)) - fixed
    weights = [(a["title"], max(1, sum(len(t["requirements"]) for t in a["topics"]))) for a in content["areas"]]
    total = sum(n for _, n in weights) or 1
    minutes = [max(cfg["min_area_minutes"], round(available * n / total / 15) * 15) for _, n in weights]
    while sum(minutes) > available and max(minutes) > cfg["min_area_minutes"]:   # rounding may overshoot
        minutes[minutes.index(max(minutes))] -= 15
    items = [("Opening meeting: introductions, scope, agenda and the documents requested", cfg["opening_minutes"])]
    if tour:
        items.append(("Tour of the site", tour))
    items += [(title, m) for (title, _), m in zip(weights, minutes)]
    rows, d, t = [], 0, day0
    last_items = [("Auditors' wrap-up", cfg["wrap_up_minutes"]), ("Closing meeting: observations and next steps", cfg["closing_minutes"])]
    for label, length in items:
        while length > 0:
            if t >= day1 or d >= len(days):
                d, t = d + 1, day0
                if d >= len(days):    # out of days: put what is left on the last day, marked as tight
                    d, t = len(days) - 1, day1
            if lunch0 <= t < lunch1:
                rows.append({"day": days[d], "from": _hhmm(lunch0), "to": _hhmm(lunch1), "what": "Lunch"})
                t = lunch1
                continue
            stop = lunch0 if t < lunch0 else day1
            if d == len(days) - 1:
                stop = min(stop, day1 - sum(x[1] for x in last_items)) if t < day1 - sum(x[1] for x in last_items) else stop
            span = min(length, max(stop - t, 15))
            rows.append({"day": days[d], "from": _hhmm(t), "to": _hhmm(t + span), "what": label})
            t += span
            length -= span
            label = label if label.endswith("(continued)") else f"{label} (continued)"
    d = len(days) - 1
    t = max(t if rows and rows[-1]["day"] == days[d] else day0, day1 - sum(x[1] for x in last_items))
    for label, length in last_items:
        rows.append({"day": days[d], "from": _hhmm(t), "to": _hhmm(t + length), "what": label})
        t += length
    return rows


def plan_docx(content: dict, *, auditee: str, site: str, client: str, reference: str, start: date, end: date, mode: str,
              lead: str, auditors: str, contact: str) -> bytes:
    cfg = scope.config()["plan"]
    remote = mode.lower().startswith("remote")
    span = start.isoformat() if end == start else f"{start.isoformat()} to {end.isoformat()}"
    doc = _doc(f"Audit plan · {auditee or content['site_type_title']}", reference or "Audit plan",
               f"Audit plan · {auditee} · {span}", content.get("notice", scope.notice()))
    doc.add_paragraph("Audit plan", style="Title")
    _kv_table(doc, [("Client", client), ("Auditee", auditee), ("Site", site), ("Audit reference", reference),
                    ("Dates", span), ("Mode", mode), ("Lead auditor", lead), ("Other auditors", auditors),
                    ("Auditee contact", contact), ("Kind of site", content["site_type_title"]),
                    ("Markets", ", ".join(content["markets"]))])
    doc.add_paragraph("1. Scope", style="Heading 1")
    doc.add_paragraph("The audit covers these areas, checked against the requirements that apply to this kind of site in the "
                      "markets above:")
    for a in content["areas"]:
        n = sum(len(t["requirements"]) for t in a["topics"])
        doc.add_paragraph(f"{a['title']} ({n} requirement{'s' if n != 1 else ''})", style="List Bullet")
    doc.add_paragraph("2. Standards", style="Heading 1")
    seen = {}
    for a in content["areas"]:
        for t in a["topics"]:
            for r in t["requirements"]:
                seen.setdefault(r["source_title"], None)
    for title in sorted(seen):
        doc.add_paragraph(title, style="List Bullet")
    doc.add_paragraph("3. Agenda", style="Heading 1")
    rows = agenda(content, start, end, remote=remote)
    _grid(doc, ["Day", "From", "To", "Session"],
          [[r["day"].strftime("%a %d %b"), r["from"], r["to"], r["what"]] for r in rows], [26, 16, 16, w.TEXT_W_MM - 58])
    doc.add_paragraph("Times on each area are a guide, set by the number of requirements in it. The lead auditor may change "
                      "the order on the day.")
    doc.add_paragraph("4. Documents to send before the audit", style="Heading 1")
    doc.add_paragraph("Please have these available, or send them in advance for a remote audit:")
    for a in content["areas"]:
        recs = []
        for t in a["topics"]:
            for r in t["records"]:
                if r not in recs:
                    recs.append(r)
        if recs:
            p = doc.add_paragraph(style="List Bullet")
            p.add_run(f"{a['title']}: ").bold = True
            p.add_run("; ".join(recs[: cfg["records_per_area"]]) + ("; and related records." if len(recs) > cfg["records_per_area"] else "."))
    doc.add_paragraph("5. Confidentiality", style="Heading 1")
    doc.add_paragraph(" ".join(cfg["confidentiality"].split()))
    doc.add_paragraph("6. Approval", style="Heading 1")
    _grid(doc, ["Role", "Name", "Signature", "Date"], [["Lead auditor", lead, "", ""], ["Accepted by the auditee", contact, "", ""]],
          [40, 55, 45, 30])
    return _bytes(doc)
