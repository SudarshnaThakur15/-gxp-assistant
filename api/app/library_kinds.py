"""The audit pack and the core training topics as knowledge packs in the library (docs/knowledge-pack-library.md).

Like the SOP packs and statement-of-work templates, both are authored wording PQP relies on without a model:

  aud.audit   drafting/audit/audit.yaml: the grading scale, report conclusions, letter and CAPA form wording,
              audit areas, kinds of site, and the programme and plan rules
  trn.GX-nn   drafting/training/topics/GX-nn.yaml: one core GxP training topic (slides, quiz, speaker notes)

This module gives each one the library's shapes: the pack with its fingerprint, its reviewable items, the template
read as a document, the requirements it quotes and a worked example for a fictional client. Neither has regional
content of its own, so each is approved once for every region.

The fingerprint covers the file and the verified quotations it uses, so a change to a quoted requirement makes a
new version that needs approval again.
"""

import hashlib
import io
import json
import zipfile
from datetime import date, timedelta

from docx import Document

from app.audits import scope
from app.training import sources as src
from app.training import topics

KINDS = ("aud", "trn")
AUDIT = "audit"


def ids() -> list[str]:
    return [f"aud.{AUDIT}"] + [f"trn.{t}" for t in topics.load_all()]


def _text(value) -> str:
    return " ".join(str(value).split()) if value is not None else ""


def _plain(text: str) -> str:
    return _text(text).replace("**", "")


def _fingerprint(file_sha: str, reqs: list[str]) -> str:
    quotes = [src.quote(r) for r in reqs]
    return hashlib.sha256((file_sha + json.dumps(quotes, sort_keys=True)).encode()).hexdigest()


def _audit_reqs(cfg: dict) -> list[str]:
    return list(cfg["programme"]["basis"])


def _topic_reqs(t: dict) -> list[str]:
    out = [s["req"] for s in t["slides"] if s["kind"] == "rule"] + [q["req"] for q in t["quiz"] if q.get("req")]
    return list(dict.fromkeys(out))


def load(kind: str, key: str) -> dict | None:
    if kind == "aud" and key == AUDIT:
        cfg = scope.config()
        return {**cfg, "id": AUDIT, "sha256": _fingerprint(cfg["_sha"], _audit_reqs(cfg))}
    if kind == "trn" and key in topics.load_all():
        t = topics.load_all()[key]
        return {**t, "sha256": _fingerprint(t["_sha"], _topic_reqs(t))}
    return None


def describe(kind: str, pack: dict) -> dict:
    if kind == "aud":
        return {"title": "Audit documents", "doc_type": "Audit documents", "area": "Audits", "label": str(pack["version"]),
                "code": "AUD", "summary": "The grading scale, report conclusions, observation letter and CAPA form wording, "
                                          "audit areas, kinds of site, and the rules for the audit programme and plan."}
    return {"title": pack["title"], "doc_type": "Training topic", "area": "Training", "label": str(pack.get("version", "0.1")),
            "code": pack["id"], "summary": _text(pack["subtitle"])}


# --- what an SME reviews ------------------------------------------------------------------------------

def _area_text(a: dict) -> str:
    return f"{a['id']} {a['title']}: knowledge packs {', '.join(a['packs'])}."


def _site_text(s: dict, cfg: dict) -> str:
    areas = {a["id"]: a["title"] for a in cfg["areas"]}
    prof = s["profile"]
    bits = [f"Evaluated as {', '.join(prof.get('org_types', []))}"
            + (f", products {', '.join(prof['products'])}" if prof.get("products") else "")
            + (", sterile" if prof.get("sterile") else ", not sterile" if "sterile" in prof else "") + ".",
            "Usual areas: " + ", ".join(areas.get(x, x) for x in s["areas"]) + "."]
    if s.get("exclude_sources"):
        bits.append("Leaves out: " + ", ".join(s["exclude_sources"]) + ".")
    days = cfg["programme"]["days"].get(s["id"])
    if days:
        bits.append(f"Routine audit: {days} day{'s' if days != 1 else ''}.")
    return " ".join(bits)


def _grade_text(g: dict) -> str:
    response = (f"Response within {g['respond_days']} days." if g.get("respond_days")
                else "No response required." if g["finding"] else "Not an observation.")
    return f"{g['label']}: {_text(g['meaning'])} {response}"


def _rule_text(r: dict, cfg: dict) -> str:
    cats = cfg["programme"]["categories"]
    when = {"never_audited": "Never audited", "last_critical": "Last audit found a critical observation",
            "regulatory_action": "Open regulatory action", "last_major": "Last audit found major observations",
            "quality_signal": "Quality signals since the last audit", "always": "Otherwise"}.get(r["when"], r["when"])
    if r.get("categories"):
        when += f" ({', '.join(cats[c]['label'] for c in r['categories'])} suppliers)"
    due = ("at once" if r.get("months") == 0 else f"within {r['months']} months" if r.get("months")
           else "half the usual interval" if r.get("halve") else "the category's interval")
    return f"{when}: due {due}" + (f", {r['method'].lower()}" if r.get("method") else "") + f". Reason shown: {_text(r['reason'])}"


def _audit_entries(cfg: dict) -> list[dict]:
    """The audit pack as a document: (block kind, text, item) in reading order. Headings have no item."""
    out: list[dict] = []

    def h(text, level="h2"):
        out.append({"kind": level, "text": text, "item": None})

    def p(item_kind, item_id, label, text, content):
        out.append({"kind": "p", "text": text, "item": (item_kind, item_id, label, content)})

    h("Notice on every audit document")
    p("wording", "notice", "Notice on every audit document", _text(cfg["notice"]), cfg["notice"])
    p("wording", "pack_notice", "Notice when quoted packs are not approved", _text(cfg["pack_notice"]), cfg["pack_notice"])
    h("Grading scale")
    for g in cfg["grades"]:
        p("grade", g["id"], g["label"], _grade_text(g), g)
    h("Report conclusion, by the most serious grade found")
    for k, v in cfg["conclusions"].items():
        p("wording", f"conclusion.{k}", f"Conclusion: {k}", f"{k.capitalize()}: {_text(v)}", v)
    h("Fixed wording of the report, letter and CAPA form")
    for k, v in cfg["letter"].items():
        p("wording", f"letter.{k}", f"Letter: {k.replace('_', ' ')}", _text(v), v)
    h("Audit areas")
    for a in cfg["areas"]:
        p("area", a["id"], a["title"], _area_text(a), a)
    h("Kinds of site")
    for s in cfg["site_types"]:
        h(s["title"], "h3")
        p("site", s["id"], s["title"], _site_text(s, cfg), s | {"days": cfg["programme"]["days"].get(s["id"])})
    prog = cfg["programme"]
    h("Audit programme: how each date is set")
    for i, r in enumerate(prog["supplier_rules"]):
        p("rule", f"programme.rule.{i}", f"Programme rule {i + 1}", _rule_text(r, cfg), r)
    for k, c in prog["categories"].items():
        p("setting", f"programme.category.{k}", f"{c['label']} suppliers",
          f"{c['label']} suppliers: every {c['interval_months']} months, {c['method'].lower()}.", c)
    si = prog["self_inspection"]
    p("setting", "programme.self_inspection", "Self-inspection intervals",
      "Self-inspection: " + "; ".join(f"{v['label'].lower()} risk every {v['interval_months']} months" for v in si.values())
      + f". {_text(prog['self_inspection_reason'])}", {"intervals": si, "reason": prog["self_inspection_reason"]})
    h("Audit plan")
    pl = cfg["plan"]
    p("setting", "plan.timings", "Audit plan timings",
      f"Each day runs {pl['day_start']} to {pl['day_end']}, lunch {pl['lunch'][0]} to {pl['lunch'][1]}. Opening meeting "
      f"{pl['opening_minutes']} minutes, auditors' wrap-up {pl['wrap_up_minutes']} minutes, closing meeting "
      f"{pl['closing_minutes']} minutes. Each area at least {pl['min_area_minutes']} minutes; up to "
      f"{pl['records_per_area']} records requested in advance per area.",
      {k: v for k, v in pl.items() if k != "confidentiality"})
    p("wording", "plan.confidentiality", "Audit plan: confidentiality", _text(pl["confidentiality"]), pl["confidentiality"])
    return out


def _slide_lines(s: dict) -> list[str]:
    """A slide's content as lines of text, as it is printed."""
    k = s["kind"]
    if k == "bullets":
        return [_plain(b if isinstance(b, str) else b["text"]) for b in s["bullets"]]
    if k == "rule":
        q = src.quote(s["req"])
        return [f"“{q['quote']}” ({q['cite']})"] + [f"What it means: {_plain(m)}" for m in s.get("means", [])]
    if k == "columns":
        return [f"{c['heading']}: " + "; ".join(_plain(x) for x in c["items"]) for c in s["columns"]]
    if k == "scenario":
        return [_plain(s["situation"])] + [f"Ask: {_plain(q)}" for q in s.get("questions", [])] + [f"Suggested answer: {_plain(s['answer'])}"]
    if k == "steps":
        return [f"{x['n']}. {_plain(x['text'])}" + (f" ({x['role']})" if x.get("role") else "") for x in s["steps"]]
    if k == "table":
        return [" | ".join(s["header"])] + [" | ".join(_plain(c) for c in r) for r in s["rows"]]
    return [_plain(json.dumps(s))]


def _topic_entries(t: dict) -> list[dict]:
    out: list[dict] = []

    def add(kind, text, item=None):
        out.append({"kind": kind, "text": text, "item": item})

    add("p", f"{_text(t['subtitle'])}. Audience: {_text(t['audience'])}. About {t['minutes']} minutes.",
        ("pack", "topic", "Title, audience and length", {k: t[k] for k in ("title", "subtitle", "audience", "minutes")}))
    add("h2", "What people will be able to do")
    for i, o in enumerate(t["objectives"]):
        add("p", _plain(o), ("wording", f"objective.{i}", f"Objective {i + 1}", o))
    add("h2", "Slides")
    for i, s in enumerate(t["slides"]):
        add("h3", f"Slide {i + 1}: {s.get('title', s['kind'])}", ("slide", f"slide.{i}", s.get("title", f"Slide {i + 1}"), s))
        add("bullets", json.dumps(_slide_lines(s)))
        if s.get("notes"):
            add("p", f"Speaker notes: {_plain(s['notes'])}")
    add("h2", "Quiz")
    for i, q in enumerate(t["quiz"]):
        lines = [f"Right: {q['right']}", "Wrong: " + "; ".join(q["wrong"]), f"Why: {_plain(q['why'])}"]
        if q.get("req"):
            lines.append(f"Rests on {src.quote(q['req'])['cite']}")
        add("h3", f"Question {i + 1}: {q['q']}", ("question", f"quiz.{i}", q["q"], q))
        add("bullets", json.dumps(lines))
    return out


def _entries(kind: str, pack: dict) -> list[dict]:
    return _audit_entries(pack) if kind == "aud" else _topic_entries(pack)


def _requirement_ids(kind: str, pack: dict) -> list[str]:
    return _audit_reqs(pack) if kind == "aud" else _topic_reqs(pack)


def items(kind: str, pack: dict) -> list[dict]:
    """Every reviewable item: the wording and settings in the document, then the requirements quoted."""
    out = [{"kind": e["item"][0], "id": e["item"][1], "label": e["item"][2], "content": e["item"][3], "regions": None,
            "section": None} for e in _entries(kind, pack) if e["item"]]
    for key in _requirement_ids(kind, pack):
        q = src.quote(key)
        out.append({"kind": "requirement", "id": key, "label": q["cite"], "content": q, "regions": None, "section": None})
    return out


def template(kind: str, pack: dict) -> dict:
    """The pack read as a document; each block names the item a comment on it is about."""
    return {"body": [{"id": f"body.{i}", "kind": e["kind"], "text": e["text"],
                      "target": {"kind": e["item"][0], "id": e["item"][1], "label": _text(e["item"][2])[:90]} if e["item"] else None}
                     for i, e in enumerate(_entries(kind, pack))]}


def requirements(kind: str, pack: dict) -> list[dict]:
    out = []
    for key in _requirement_ids(kind, pack):
        r = src.requirements()[key]
        out.append({"id": key, "source": r["source"], "source_title": src.sources()[r["source"]]["title"],
                    "locator": r["locator"], "quote": _text(r["quote"]), "class": r.get("class", ""), "regions": None,
                    "applies_when": None})
    return out


# --- worked examples: a fictional client and fictional suppliers ---------------------------------------

AUDITEE = "Northgate Sterile Fill Ltd (fictional)"
FIELDS = {"auditee": AUDITEE, "site": "Unit 4, Example Park", "start": "", "end": "", "lead": "A. Example (lead auditor)",
          "auditors": "B. Example", "reference": "EXAMPLE-AUD-0001", "mode": "Onsite", "contact": "C. Example",
          "contact_title": "Head of Quality", "scope_text": "Routine audit of aseptic filling and release testing (example)."}
FINDINGS = [   # (grade label, finding): fictional, written to show each grade
    ("Critical", "Environmental monitoring excursions in the grade A filling zone in three batches were not investigated."),
    ("Major", "The cleaning validation for the filling line does not cover the worst-case product now made on it."),
    ("Minor", "Two logbook entries were corrected without the reason for the correction."),
    ("Recommendation", "Trend gowning qualification failures by operator to target retraining."),
]


def _example_audit(client: str) -> tuple[dict, dict, dict, bytes]:
    from app.audits import checklist, programme, report

    content = scope.build("sterile_cmo", ["GB", "EU"], qp_certification=True)
    refs = [r["ref"] for a in content["areas"] for t in a["topics"] for r in t["requirements"]]
    start = date.today() + timedelta(days=21)
    while start.weekday() >= 4:   # a two-day audit within the working week
        start += timedelta(days=1)
    fields = FIELDS | {"client": client, "start": start.isoformat(), "end": (start + timedelta(days=1)).isoformat()}
    answers = {r: ("Compliant", "", "") for r in refs[:40]}
    for r, (grade, finding) in zip(refs[2::9], FINDINGS):
        answers[r] = (grade, finding, "Records seen during the audit (example).")
    filled = checklist.build(content, fields=fields, answers=answers)
    assembled = report.assemble(checklist.read(filled))
    T = {s["id"]: s["title"] for s in scope.config()["site_types"]}
    year = date(date.today().year + 1, 1, 1)
    suppliers = [
        [AUDITEE, "Example Park", T["sterile_cmo"], "Fill and finish", "Critical", year - timedelta(days=700), "Major observations", "No", "No"],
        ["Example Cold Chain Ltd (fictional)", "", T["distributor"], "Storage and transport", "Major", year - timedelta(days=900),
         "Minor observations only", "No", "Yes"],
        ["Example Glass AB (fictional)", "", T["cmo"], "Primary packaging", "Critical", "", "Never audited", "No", "No"],
        ["Example Analytics (fictional)", "", T["qc_lab"], "Release testing", "Major", year - timedelta(days=400),
         "Critical observations", "No", "No"],
    ]
    prog = programme.schedule(programme.read(programme.template(client=client, start=year, suppliers=suppliers, site_type="cmo")))
    return content, fields, {"assembled": assembled, "programme": prog}, filled


def audit_example(client: str) -> dict:
    """Every audit document for a fictional site: on screen (the Word documents' text) and as one zip."""
    from app.audits import plan, programme, report

    content, fields, built, filled = _example_audit(client)
    a, prog = built["assembled"], built["programme"]
    plan_doc = plan.plan_docx(content, auditee=AUDITEE, site=fields["site"], client=client, reference=fields["reference"],
                              start=date.fromisoformat(fields["start"]), end=date.fromisoformat(fields["end"]), mode="Onsite",
                              lead=fields["lead"], auditors=fields["auditors"],
                              contact=f"{fields['contact']}, {fields['contact_title']}")
    docs = [("1 Audit programme.docx", programme.document(prog)), ("2 Audit plan.docx", plan_doc),
            ("4 Audit report.docx", report.report_docx(a)), ("5 Observation letter.docx", report.letter_docx(a)),
            ("6 CAPA response form.docx", report.capa_form_docx(a))]
    preview = []
    for name, data in docs:
        blocks = docx_blocks(data)
        if not blocks or blocks[0]["kind"] != "h1":   # the letter opens with the letterhead, not a title
            blocks.insert(0, {"kind": "h1", "segments": _seg(name.split(" ", 1)[1].rsplit(".", 1)[0])})
        preview += blocks
        if name.startswith("2 "):   # the checklist is a workbook: shown here as its size by area
            preview += [{"kind": "h1", "segments": _seg("Audit checklist")},
                        {"kind": "p", "segments": _seg(f"{content['count']} requirements for {content['site_type_title']} "
                                                       f"({', '.join(content['markets'])}), quoted word for word from the "
                                                       "knowledge packs. The filled workbook is in the zip.")},
                        {"kind": "table", "header": [_seg("Area"), _seg("Topics"), _seg("Requirements")],
                         "rows": [[_seg(a["title"]), _seg(str(len(a["topics"]))),
                                   _seg(str(sum(len(t["requirements"]) for t in a["topics"])))] for a in content["areas"]]}]
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("1 Audit programme.xlsx", programme.workbook(prog))
        z.writestr("3 Audit checklist (filled).xlsx", filled)
        for name, data in docs:
            z.writestr(name, data)
    return {"preview": preview, "file": ("aud.audit_worked-example.zip", out.getvalue())}


def topic_example(topic_id: str, client: str) -> dict:
    from app.training import deck

    d = topics.deck_for(topic_id, client=client, approved=False)
    return {"preview": deck_blocks(d), "file": (f"trn.{topic_id}_worked-example.pptx", deck.build(d))}


# --- documents as preview blocks (the shapes DraftPreview renders) -------------------------------------

def _seg(text: str) -> list[dict]:
    return [{"text": text}]


def docx_blocks(data: bytes) -> list[dict]:
    """A Word document's text in reading order: headings, paragraphs, bullets and tables."""
    doc = Document(io.BytesIO(data))
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    out: list[dict] = []
    for el in doc.element.body.iterchildren():
        tag = el.tag.rsplit("}", 1)[-1]
        if tag == "p":
            para = Paragraph(el, doc)
            text = para.text.strip()
            if not text:
                continue
            style = para.style.name if para.style is not None else ""
            if style == "List Bullet":
                if out and out[-1]["kind"] == "bullets":
                    out[-1]["items"].append(_seg(text))
                else:
                    out.append({"kind": "bullets", "items": [_seg(text)]})
                continue
            kind = {"Title": "h1", "Heading 1": "h2", "Heading 2": "h3"}.get(style, "p")
            out.append({"kind": kind, "segments": _seg(text)})
        elif tag == "tbl":
            table = Table(el, doc)
            rows = [[_seg(c.text.strip()) for c in r.cells] for r in table.rows]
            if not rows:
                continue
            first = table.rows[0]._tr.trPr
            header = first is not None and first.find("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}tblHeader") is not None
            out.append({"kind": "table", "header": rows[0] if header else [], "rows": rows[1:] if header else rows})
    return out


def deck_blocks(d: dict) -> list[dict]:
    """A training deck's slides as text: each slide's title, content and speaker notes."""
    out: list[dict] = [{"kind": "h1", "segments": _seg(d["title"])}, {"kind": "p", "segments": _seg(d["subtitle"])}]
    for i, s in enumerate(d["slides"], start=1):
        k = s["kind"]
        title = s.get("title") or {"title": d["title"], "quiz": f"Question {s.get('n')} of {s.get('of')}",
                                    "answers": "Answers", "sources": "Sources"}.get(k, k)
        out.append({"kind": "h3", "segments": _seg(f"{i}. {_plain(title)}")})
        if k == "title":
            lines = [s.get("subtitle", "")] + list(s.get("meta", [])) + ([s["stamp"]] if s.get("stamp") else [])
        elif k == "quiz":
            lines = [s["q"]] + [f"{'ABCD'[j]}. {o}" for j, o in enumerate(s["options"])]
        elif k == "answers":
            lines = [f"{r['n']}. {r['letter']}: {_plain(r['why'])}" for r in s["rows"]]
        elif k == "record":
            lines = [f"{a}: {b or '________'}" for a, b in s["lines"]] + [f"Attendance table, {s['rows']} rows"]
        elif k == "sources":
            lines = [f"{t}" + (f" ({v})" if v else "") for t, v in s["rows"]] + ([_text(s["note"])] if s.get("note") else [])
        elif k == "rule":
            lines = [f"“{s['quote']}” ({s['cite']})"] + [_plain(m) for m in s.get("means", [])]
        else:
            lines = _slide_lines(s)
        lines = [x for x in lines if x]
        if lines:
            out.append({"kind": "bullets", "items": [_seg(x) for x in lines]})
        if s.get("notes"):
            out.append({"kind": "p", "segments": _seg(f"Speaker notes: {_plain(s['notes'])}")})
    return out
