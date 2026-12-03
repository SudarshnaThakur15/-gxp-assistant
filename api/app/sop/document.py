"""The SOP document: sections in order, numbered, filled, and checked for requirement coverage.

Sections come from the pack (sop.yaml). A section either holds approved wording blocks, or is
generated from data: responsibilities (from the procedure's lanes), definitions (from the glossary,
quoted), the procedure (from the model), records, references (from the rules), history and the
flowchart. Numbering (sections and tables) is fixed before any text is filled, so a step can say
"the scales in section 7" or "Table 4" and stay right when an optional section drops out.

Coverage: every requirement that applies to this client (by jurisdiction and its `applies_when`) must
be met by at least one included block, step or role. A requirement left uncovered blocks the draft.
"""

from app.sop.conditions import holds
from app.sop.procedure import step_items
from app.sop.text import TextContext, labels, plain, segments

JURISDICTION_NAMES = {"international": "International", "EU": "European Union", "GB": "Great Britain",
                      "US": "United States"}


def numbering(sop: dict, scope: dict) -> tuple[dict, dict, list[dict]]:
    """Section numbers, table numbers and the included sections, before any text is rendered."""
    sections, tables, included = {}, {}, []
    n = t = 0
    children: dict[str, int] = {}
    for s in sop["sections"]:
        if not holds(s.get("when"), scope) or (s.get("parent") and s["parent"] not in sections):
            continue
        included.append(s)
        if s.get("parent"):           # a subsection: 3.1, 3.2... under its parent's number
            children[s["parent"]] = children.get(s["parent"], 0) + 1
            sections[s["id"]] = f"{sections[s['parent']]}.{children[s['parent']]}"
        elif not s.get("appendix"):
            n += 1
            sections[s["id"]] = str(n)
        for b in s.get("blocks", []):
            if "table" in b and holds(b.get("when"), scope):
                t += 1
                tables[b["table"]["id"]] = t
    return sections, tables, included


def applies(req: dict, sources: dict, scope: dict) -> bool:
    jurisdictions = sources[req["source"]]["jurisdictions"]
    markets = scope["answers"].get("markets") or []
    in_force_here = "international" in jurisdictions or any(m in jurisdictions for m in markets)
    return in_force_here and holds(req.get("applies_when"), scope)


def assemble(pack: dict, scope: dict, ctx: TextContext, instance: dict, included: list[dict],
             *, rules: dict, today: str, draft_ref: str | None, diagram: dict, client_name: str) -> tuple[list, list]:
    sop, answers = pack["sop"], scope["answers"]
    where: dict[str, list[str]] = {}   # requirement -> places that meet it

    def met(basis, place):
        for b in basis or []:
            where.setdefault(b, []).append(place)

    blocks = [{"kind": "notice", "text": " ".join(sop["notice"].split())},
              {"kind": "title", "text": sop["title"], "sub": client_name, "label": "Standard operating procedure"},
              {"kind": "control", "rows": _control_rows(pack, answers, draft_ref)}]
    for s in included:
        number = ctx.sections.get(s["id"])
        heading = f"{number}. {s['title']}" if number else s["title"]
        blocks.append({"kind": "h3" if s.get("parent") else "h2", "text": heading, "section": s["id"]})
        place = f"section {number}" if number else s["title"]
        gen = s.get("generate")
        if gen == "responsibilities":
            items = []
            for lane in instance["lanes"]:
                steps = [n["step"] for n in instance["nodes"] if n["lane"] == lane["id"] and n["step"]]
                items.append({"title": lane["label"], "role": lane["role_name"], "duties": lane["duties"], "steps": steps})
                met(lane["basis"], place)
            blocks.append({"kind": "roles", "items": items})
        elif gen == "definitions":
            items = []
            for term in s.get("terms", []):
                spec = term if isinstance(term, dict) else {"term": term}
                if not holds(spec.get("when"), scope):
                    continue
                g = pack["glossary"][spec["term"]]
                src = pack["sources"][g["source"]]["title"].split(":")[0]
                items.append({"term": g["term"], "definition": " ".join(g["definition"].split()),
                              "source": f"{src}, {g['locator']}"})
            blocks.append({"kind": "terms", "items": items})
        elif gen == "procedure":
            phases, opening, closing = step_items(instance)
            if s.get("diagram") == "start":   # the flowchart first, then the steps in a table per phase
                blocks.append(diagram)
                guide = (f"{diagram['caption'].split(':')[0]} shows the whole procedure; the tables below give each "
                         "step, the role responsible for it and where it leads.")
                opening = " ".join(filter(None, [opening, guide]))
            if opening:
                blocks.append({"kind": "p", "segments": [{"text": opening}]})
            for phase in phases:
                blocks.append({"kind": "h3", "text": f"{phase['number']}. {phase['title']}"})
                blocks.append({"kind": "steps", "items": phase["items"]})
            if closing:
                blocks.append({"kind": "p", "segments": [{"text": closing}]})
            for n in instance["nodes"]:
                met(n["basis"], n["step"] or place)
        elif gen == "acronyms":       # only those the draft uses
            rows = [[a["term"], a["meaning"]] for a in s.get("acronyms", []) if holds(a.get("when"), scope)]
            blocks.append({"kind": "table", "caption": None, "header": ["Acronym", "Meaning"], "rows": rows})
        elif gen == "records":
            steps: dict[str, list[str]] = {}
            for n in instance["nodes"]:
                for r in n["records"]:
                    steps.setdefault(r, [])
                    if n["step"]:
                        steps[r].append(n["step"])
            blocks.append({"kind": "records", "items": [{"record": r, "steps": st} for r, st in steps.items()]})
            blocks.append({"kind": "p", "segments": [{"text": "Retention: ", "strong": True}] + segments("{{retention}}", ctx)})
        elif gen == "references":
            blocks += _references(pack, rules, ctx)
        elif gen == "history":
            blocks.append({"kind": "table", "caption": None, "header": ["Version", "Date", "Description of change"],
                           "rows": [["Draft", today, (f"New procedure, drafted from knowledge pack {pack['id']} "
                                                      f"v{sop['version']} ({_status(sop)}).")]]})
        elif gen == "diagram":
            blocks.append(diagram)
        for b in s.get("blocks", []):
            if not holds(b.get("when"), scope):
                continue
            met(b.get("basis"), place)
            if "p" in b:
                blocks.append({"kind": "p", "segments": segments(b["p"], ctx)})
            elif "bullets" in b and isinstance(b["bullets"], list):   # fixed wording from the pack
                blocks.append({"kind": "bullets", "items": [segments(t, ctx) for t in b["bullets"]]})
            elif "bullets" in b:
                qid = b["bullets"]["from"]
                q = ctx.questions[qid]
                blocks.append({"kind": "bullets", "field": qid,
                               "items": [[{"text": t, "field": qid, "filled": True}] for t in labels(q, answers.get(qid) or [])]
                               or [[{"text": f"[{qid.replace('_', ' ')}]", "field": qid, "filled": False}]]})
            elif "table" in b and "from" not in b["table"]:   # fixed in the pack, rows by condition
                blocks.append(_fixed_table(b["table"], ctx, scope))
            elif "table" in b:
                blocks.append(_answer_table(b["table"], ctx))
    # the contents list: every section heading and the procedure's phases, in order
    toc = [{"level": 1 if b["kind"] == "h2" else 2, "text": b["text"], "section": b.get("section")}
           for b in blocks if b["kind"] in ("h2", "h3")]
    blocks.insert(3, {"kind": "toc", "items": toc})
    coverage = []
    for req in pack["requirements"].values():
        source = pack["sources"][req["source"]]
        coverage.append({"id": req["id"], "source": req["source"], "source_title": source["title"],
                         "locator": req["locator"], "quote": " ".join(req["quote"].split()), "class": req["class"],
                         "applies": applies(req, pack["sources"], scope), "met_by": where.get(req["id"], []),
                         "checked_in_corpus": bool(source.get("corpus"))})
    return blocks, coverage


def _status(sop: dict) -> str:
    return "pending SME approval" if sop["status"] != "approved" else "SME-approved"


def _control_rows(pack: dict, answers: dict, draft_ref: str | None) -> list[dict]:
    """The document control block: what identifies this document and its status. `wide` rows take the
    whole width; the others are shown two to a row."""
    years = answers.get("review_interval")
    rows = [("Title", pack["sop"]["title"], True),
            ("Document number", answers.get("sop_number") or "Assigned by the client's document system", False),
            ("Version", f"Draft for review ({draft_ref})" if draft_ref else "Draft for review", False),
            ("Owner", answers.get("owner_department") or "[owner department]", False),
            ("Supersedes", answers.get("supersedes") or "None (new procedure)", False),
            ("Effective date", "Set when the client approves this procedure", False),
            ("Periodic review", f"Within {years} years of the effective date" if years else "[review interval]", False),
            ("Applies to", answers.get("sites") or "[sites]", True),
            ("Approval", "Recorded in the client's document system. This draft is not approved.", True)]
    return [{"label": k, "text": v, "wide": wide} for k, v, wide in rows]


def _fixed_table(spec: dict, ctx: TextContext, scope: dict) -> dict:
    """A table written in the pack (statuses, for instance); a row may hold only when its condition does,
    and its cells may use placeholders such as the client's title for a role."""
    number = ctx.tables.get(spec["id"])
    rows = [[plain(segments(cell, ctx)) for cell in row["cells"]]
            for row in spec["rows"] if holds(row.get("when"), scope)]
    return {"kind": "table", "id": spec["id"], "caption": f"Table {number}: {spec['caption']}" if number else spec["caption"],
            "header": spec["header"], "rows": rows}


def _answer_table(spec: dict, ctx: TextContext) -> dict:
    q = ctx.questions[spec["from"]]
    rows = ctx.values.get(spec["from"]) or []
    columns = q["columns"]

    def cell(col, value):
        if col["type"] == "choice":
            return col["options"].get(value, str(value))
        return "" if value is None else str(value)

    number = ctx.tables.get(spec["id"])
    return {"kind": "table", "field": spec["from"], "id": spec["id"],
            "caption": f"Table {number}: {spec['caption']}" if number else spec["caption"],
            "header": [c["label"] for c in columns],
            "rows": [[cell(c, r.get(c["key"])) for c in columns] for r in rows]
            or [["[" + spec["from"].replace("_", " ") + "]"] + [""] * (len(columns) - 1)]}


def _references(pack: dict, rules: dict, ctx: TextContext) -> list[dict]:
    rows = []
    for sid in rules["cite"]:
        src = pack["sources"][sid]
        juris = src["jurisdictions"]
        where = "All markets" if "international" in juris else ", ".join(JURISDICTION_NAMES.get(j, j) for j in juris)
        note = ("Contains no provision on quality risk management; cited so the procedure does not claim one."
                if src.get("absent") else None)
        rows.append({"title": src["title"], "version": src["version"], "where": where, "note": note})
    rows.sort(key=lambda r: r["where"] != "All markets")   # international guidance first, then by regime
    out = [{"kind": "refs", "items": rows}]
    related = []
    for sop_type, title in ctx.sop_titles.items():
        code = ctx.sop_index.get(sop_type)
        related.append({"title": title, "doc": {"text": code, "kind": "sop", "filled": True} if code else
                        {"text": "Not yet written", "kind": "gap", "sop": sop_type, "filled": False}})
    if related:
        out.append({"kind": "p", "segments": [{"text": "Related procedures", "strong": True}]})
        out.append({"kind": "related", "items": related})
    return out


def plain_lines(blocks: list[dict]) -> list[str]:
    """The document's text, block by block (what tests compare with the Word file)."""
    join = lambda segs: "".join(s["text"] for s in segs)
    lines = []
    for b in blocks:
        k = b["kind"]
        if k in ("notice", "h2", "h3"):
            lines.append(b["text"])
        elif k == "title":
            lines += [b["label"], b["text"], b["sub"]]
        elif k == "control":
            lines += [f"{r['label']}: {r['text']}" for r in b["rows"]]
        elif k == "toc":
            lines += [i["text"] for i in b["items"]]
        elif k == "records":
            lines += [f"{i['record']}: {', '.join(i['steps'])}" for i in b["items"]]
        elif k == "refs":
            lines += [f"{i['title']} ({i['version']}): {i['where']}" for i in b["items"]]
        elif k == "related":
            lines += [f"{i['title']}: {i['doc']['text']}" for i in b["items"]]
        elif k == "p":
            lines.append(join(b["segments"]))
        elif k == "bullets":
            lines += [join(i) for i in b["items"]]
        elif k == "roles":
            lines += [f"{i['title']} ({i['role']}): {join(i['duties'])}" for i in b["items"]]
        elif k == "terms":
            lines += [f"{i['term']}: {i['definition']} ({i['source']})" for i in b["items"]]
        elif k == "table":
            if b.get("caption"):
                lines.append(b["caption"])
            lines += [" | ".join(r) for r in [b["header"], *b["rows"]]]
        elif k == "steps":
            for i in b["items"]:
                lines.append(f"{i['step']} {i['role']}: {join(i['segments'])} {' '.join(i['then'])}".strip())
        elif k == "diagram":
            lines.append(b.get("caption") or "")
    return lines

