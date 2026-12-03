"""Evaluate, generate and record SOP drafts.

evaluate()   pure and repeatable: answers (+ a stored layout) -> questionnaire state, procedure model,
             document blocks with the diagram, coverage, and the issues that block generation.
             Records nothing; the editor calls it as the person answers.
generate()   evaluates again, refuses unless everything is ready, assigns the draft number, writes the
             Word file and records a `draft` audit entry (kind "sop") holding every value used, who
             gave it, the pack fingerprint, the layout and the file hashes. The existing draft list,
             detail page and e-signature review read that entry through detail_view() and
             approved_file().

The pack's status is recorded with every draft; until an SME approves a pack, every draft carries its
notice that it is not a compliance-ready document.
"""

import hashlib
import re
from datetime import date

import psycopg

from app import drafting
from app.audit import append_event
from app.review import SignatureRefused
from app.sop import diagram as dg
from app.sop import edits as ed
from app.sop import document as doc
from app.sop import pack as packs
from app.sop import procedure as pr
from app.sop import questions as qs
from app.sop import rules as rl
from app.sop import word
from app.sop.pack import PackError
from app.sop.text import TextContext, display, plain

# The consultancy's approval releases a draft to the client; it never makes the SOP approved.
DRAFT_STAMP = "DRAFT SOP · PENDING INTERNAL REVIEW"
ISSUE_STAMP = "APPROVED FOR ISSUE TO CLIENT · STILL A DRAFT SOP"
MEANINGS = {
    "approve": "Approved internally for issue to the client as a draft SOP: checked against the knowledge pack and "
               "the client's answers. Not a compliance-ready document; the client approves the SOP in its own system",
    "reject": "Rejected: not released, returned to its author",
}

NOT_IMPERATIVE = re.compile(r"\b(should|may|might|could)\b", re.I)
CLAIMS = re.compile(r"\b(required by (?:law|regulation|21 CFR|the FDA|EU GMP)|in compliance with|is compliant|"
                    r"ensures? compliance|fully compliant)\b", re.I)


def _refused(code: str, message: str, issues=None) -> drafting.DraftRefused:
    return drafting.DraftRefused(code, message, issues)


def _approvals(conn: psycopg.Connection, type_id: str) -> dict:
    """The regions the current version of this pack is SME-approved for (knowledge pack library)."""
    from app import library
    try:
        return library.approvals(conn, f"sop.{type_id}", packs.load_pack(type_id)["sha256"])
    except PackError:
        return {}


def _client(client_id: str) -> dict:
    client = drafting.load_register()["clients"].get(client_id)
    if client is None:
        raise _refused("unknown", f"No client called {client_id!r} in the register.")
    return client


def evaluate(type_id: str, client_id: str, answers: dict, layout: dict | None = None, *,
             today: date | None = None, draft_ref: str | None = None, client: dict | None = None,
             profile: dict | None = None, approvals: dict | None = None) -> dict:
    """`client` and `profile` are the client's library record and profile (the demo register's
    when not given). Only this client's profile ever prefills an answer."""
    try:
        pack = packs.load_pack(type_id)
    except PackError as e:
        raise _refused("unknown", str(e)) from e
    client = client or _client(client_id)
    profile = packs.client_profile(client_id) if profile is None else profile
    today = today or date.today()

    # answers first, then the rules they trigger, then answers again (defaults may come from rules)
    values, _ = qs.resolve(pack["questions"], answers, profile, {})
    first = rl.run(pack["tables"], values, profile)
    values, items = qs.resolve(pack["questions"], answers, profile, first["flags"])
    rules = rl.run(pack["tables"], values, profile)
    scope = {"answers": values, "rules": rules["flags"], "profile": profile}

    sections, tables, included = doc.numbering(pack["sop"], scope)
    sop_question = next((q for q in pack["questions"] if q["type"] == "sop_refs"), {})
    ctx = TextContext(questions={q["id"]: q for q in pack["questions"]}, values=values,
                      client=client["short_name"], roles=values.get("roles") or {},
                      role_names={k: v["name"] for k, v in pack["roles"].items()},
                      sections=sections, tables=tables, sop_index=values.get("sop_refs") or {},
                      sop_titles=sop_question.get("sop_types", {}))
    instance = pr.instantiate(pack["procedure"], scope, ctx, sections.get("procedure", "?"))
    for n in instance["nodes"]:
        n["pack_lane"] = n["lane"]
    edits_item = _edits_item(type_id, answers, profile)
    edit_warnings = ed.apply(instance, edits_item["value"] if edits_item else None)
    dg.measure(instance)
    model_sha = pr.model_sha(instance)

    issues: list[dict] = []
    warnings: list[dict] = []
    for item in items:
        if item.get("issue"):
            issues.append({"code": "Q", "where": item["id"], "label": item["text"], "message": item["issue"]})
        if item.get("warning"):
            warnings.append({"code": "Q-policy", "where": item["id"], "label": item["text"], "message": item["warning"]})
    if edits_item is not None:
        if edits_item.get("issue"):
            issues.append({"code": "E-00", "where": ed.KEY, "label": ed.LABEL, "message": edits_item["issue"]})
        warnings += edit_warnings
        items.append(edits_item)
    roles_item = next((i for i in items if i["type"] == "roles"), None)
    if roles_item is not None:   # R-01: the roles this client's procedure actually uses
        roles_item["roles"] = [{"role": l["role"], "name": l["role_name"], "title": (values.get("roles") or {}).get(l["role"])}
                               for l in instance["lanes"] if not l.get("client")]   # an added role carries its own title
        missing = [r["name"] for r in roles_item["roles"] if not r["title"]]
        if missing and not roles_item.get("issue"):
            roles_item["issue"] = "Give the client's title for: " + ", ".join(missing) + "."
            issues.append({"code": "R-01", "where": "roles", "label": roles_item["text"], "message": roles_item["issue"]})
    waiting = [q["text"] for q in items for r in pack["procedure"].get("routes", [])
               if q["id"] == r["source"] and q["visible"] and q["value"] is None]
    if waiting:  # the procedure's branches come from these answers: check the model once they exist
        issues.append({"code": "M-00", "where": None, "label": "Procedure",
                       "message": "The procedure is incomplete until this is answered: " + "; ".join(waiting)})
    else:
        issues += [i | {"label": f"Procedure step {i['where']}" if i.get("where") else "Procedure"}
                   for i in pr.checks(instance)]

    layout_issues = dg.check_layout(instance, layout, model_sha)
    caption = (f"Figure 1: {pack['sop']['title']}, swimlane flowchart. Each lane is a role; "
               f"step numbers match the steps of section {sections.get('procedure', '?')}.")
    key = ("Key: rounded box, start or end; box, a step; diamond, a decision; box with side bars, a step carried out "
           "under another procedure; dashed line, a loop back. Colours repeat the shapes.")
    if layout_issues:
        diagram_block = {"kind": "diagram", "status": "pending" if not layout else "invalid", "caption": caption, "key": key,
                         "issues": [i["message"] for i in layout_issues]}
    else:
        drawing = dg.draw(instance, layout, caption)
        print_pt, print_pages = dg.print_plan(drawing, layout, word.FIG_W_MM, word.FIG_H_MM)
        diagram_block = {"kind": "diagram", "status": "ready", "caption": caption, "key": key, "svg": dg.to_svg(drawing),
                         "width": drawing["width"], "height": drawing["height"],
                         "print_pt": print_pt, "print_pages": print_pages}
        if print_pt < dg.MIN_LABEL_PT:
            warnings.append({"code": "D-04", "where": None, "label": "Flowchart",
                             "message": f"Flowchart labels print at {print_pt} pt on A4 landscape. "
                                        "Consider fewer lanes or shorter role titles."})

    # APP-06: the notice goes only when this pack version is SME-approved for every region of the client
    markets = set(values.get("markets") or [])
    approved_for = set(approvals or {})
    approved = bool(markets) and ("ALL" in approved_for or markets <= approved_for)
    blocks, coverage = doc.assemble(pack, scope, ctx, instance, included, rules=rules, today=today.isoformat(),
                                    draft_ref=draft_ref, diagram=diagram_block, client_name=client["legal_name"])
    if approved:
        blocks = [b for b in blocks if b["kind"] != "notice"]
    for c in coverage:
        if c["applies"] and not c["met_by"]:
            issues.append({"code": "Q-01", "where": c["id"], "label": f"Requirement {c['locator']}",
                           "message": f"No part of the draft meets {c['source_title'].split(':')[0]} {c['locator']}."})
    markets = set(values.get("markets") or [])
    for sid in rules["cite"]:
        juris = set(pack["sources"][sid]["jurisdictions"])
        if "international" not in juris and not juris & markets:
            issues.append({"code": "Q-04", "where": sid, "label": "References",
                           "message": f"{pack['sources'][sid]['title']} is cited outside its jurisdiction."})
    for b in blocks:
        texts = [plain(b["segments"])] if b["kind"] == "p" else (
            [plain(i["segments"]) for i in b["items"]] if b["kind"] == "steps" else [])
        for t in texts:
            if CLAIMS.search(t):
                issues.append({"code": "T-05", "where": None, "label": "Wording",
                               "message": f"Wording claims compliance: \"{CLAIMS.search(t).group(0)}\"."})
        if b["kind"] == "steps":
            for i in b["items"]:
                m = NOT_IMPERATIVE.search(plain(i["segments"]))
                if m:
                    warnings.append({"code": "T-03", "where": i["step"], "label": f"Step {i['step']}",
                                     "message": f"Write steps as instructions: \"{m.group(0)}\" is not imperative (EU GMP 4.4)."})
    for sop_type, title in ctx.gaps.items():
        warnings.append({"code": "X-01", "where": sop_type, "label": "Related procedures",
                         "message": f"{title}: the client has no procedure for this yet. The draft names it as a gap."})
    issues += [{"code": "D-01", "where": i.get("where"), "label": "Flowchart", "message": i["message"]}
               for i in layout_issues]

    sop = pack["sop"]
    return {
        "pack": packs.summary(pack) | {"files": pack["files"], "engine": pack["engine"]}
                | ({"status": "approved", "notice": ""} if approved else {}),
        "approval": {"approved": approved, "regions": sorted(markets),
                     "approvals": {r: (approvals or {})[r] for r in sorted(approved_for & (markets | {"ALL"}))}},
        "client": client_id, "client_name": client["short_name"],
        "questions": items, "rules": {"flags": rules["flags"], "cite": rules["cite"], "fired": rules["fired"]},
        "procedure": {"model_sha": model_sha, "title": sop["title"],
                      "lanes": [{"id": l["id"], "role": l["role"], "label": l["label"], "lines": l["lines"],
                                 "min_h": l["min_h"], "client": bool(l.get("client")),
                                 "locked": l["role"] in ed.LOCKED_ROLES} for l in instance["lanes"]],
                      "edits": edits_item["value"] if edits_item else None,
                      "client_roles": [{"id": k, "title": v.get("title", k)} for k, v in
                                       sorted(((profile or {}).get("client_roles") or {}).items()) if isinstance(v, dict)],
                      "title_w": instance["title_w"],
                      "page": {"w": word.FIG_W_MM, "h": word.FIG_H_MM},
                      "phases": instance["phases"],
                      "nodes": [{k: n[k] for k in ("id", "kind", "lane", "phase", "step", "text", "label", "lines", "w", "h")}
                                | {"client": bool(n.get("client")), "pack_lane": n.get("pack_lane")}
                                for n in instance["nodes"]],
                      "edges": [{k: e.get(k) for k in ("id", "from", "to", "kind", "label", "label_w")}
                                for e in instance["edges"]]},
        "preview": blocks, "coverage": coverage, "issues": issues, "warnings": warnings,
        "layout_ok": not layout_issues, "ready": not issues,
        "_instance": instance,
    }


def _edits_item(type_id: str, answers: dict, profile: dict | None) -> dict | None:
    """The changes to roles and steps as one recorded value: given in this draft, or kept in the client's
    profile from its last SOP of this type. None when there are neither."""
    given = answers.get(ed.KEY) if isinstance(answers, dict) else None
    item = {"id": ed.KEY, "layer": "L3", "group": "Roles and steps", "text": ed.LABEL, "help": None,
            "type": ed.KEY, "options": None, "columns": None, "policy": False, "required": False, "visible": True,
            "value": None, "source": None, "by": None, "note": None}
    if isinstance(given, dict) and "value" in given:
        value = ed.normalise(given["value"])
        by = given.get("by") if given.get("by") in qs.BY else "consultant"
        item.update(value=value, source="answer", by=by, note=(str(given.get("note") or "").strip() or None))
        if value is None:
            item["issue"] = "The recorded changes to roles and steps cannot be read. Undo them and make them again."
        return item
    stored = ((profile or {}).get(ed.KEY) or {}).get(type_id)
    value = ed.normalise(stored) if stored is not None else None
    if value is None:
        return None
    return item | {"value": value, "source": "register", "by": "client", "note": "client profile"}


def public(result: dict) -> dict:
    """What the API returns (the instance is internal). The changes to roles and steps are recorded like an
    answer but edited on the flowchart: the screen reads them from `procedure.edits`, not as a question."""
    out = {k: v for k, v in result.items() if not k.startswith("_")}
    return out | {"questions": [q for q in out["questions"] if q["id"] != ed.KEY]}


# --- recording a draft -------------------------------------------------------------------------

def evaluate_for(conn: psycopg.Connection, persona_id: str, type_id: str, client_id: str, answers: dict,
                 layout: dict | None, revises: int | None = None) -> dict:
    from app.sop import workspace
    p = drafting.persona(conn, persona_id)
    if not workspace.may_draft_sop(p):
        raise _refused("not_allowed", "Only PQP people who draft documents can prepare SOPs.")
    record = workspace.client_record(conn, client_id)
    if record is None:
        raise _refused("unknown", "This client is not in the client library.")
    number = None
    if revises is not None:
        number = drafting.revision_parent(conn, p, type_id, client_id, revises)["number"]
    return evaluate(type_id, client_id, answers, layout, draft_ref=number, client=record, profile=record["profile"],
                    approvals=_approvals(conn, type_id))


def _recorded_answers(result: dict) -> dict:
    """Every value used, with where it came from and who gave it: enough to rebuild the draft exactly."""
    return {q["id"]: {"value": q["value"], "source": q["source"], "by": q["by"], "note": q.get("note")}
            for q in result["questions"] if q["visible"] and q["value"] is not None}


def _files(result: dict, layout: dict, *, stamp: str, approved: bool, footer: str, author: str,
           signature: str | None = None) -> tuple[bytes, bytes]:
    drawing = dg.draw(result["_instance"], layout, next(b for b in result["preview"] if b["kind"] == "diagram")["caption"])
    pages = dg.print_pages(drawing, layout, page_w_mm=word.FIG_W_MM, page_h_mm=word.FIG_H_MM)
    content = word.build_docx(
        result["preview"], stamp=stamp, approved=approved, footer=footer,
        title=f"{result['procedure']['title']} (draft)", author=author, pages=pages, signature=signature)
    return content, b"".join(p[0] for p in pages)


def _footer(result: dict, number: str, version: int) -> str:
    pack = result["pack"]
    end = " · Not a compliance-ready document" if pack["status"] != "approved" else " · SME-approved knowledge pack"
    return (f"{number} · Document version {version} · Knowledge pack {pack['id']} v{pack['version']} "
            f"({pack['status'].replace('_', ' ')}){end}")


def generate(conn: psycopg.Connection, persona_id: str, type_id: str, client_id: str, answers: dict,
             layout: dict | None, *, revises: int | None = None, today: date | None = None) -> dict:
    """Check everything again, assign the number, write the Word draft and record it. Caller commits."""
    from app.sop import workspace
    p = drafting.persona(conn, persona_id)
    if not workspace.may_draft_sop(p):
        raise _refused("not_allowed", "Only PQP people who draft documents can prepare SOPs.")
    record = workspace.client_record(conn, client_id)
    if record is None:
        raise _refused("unknown", "This client is not in the client library.")
    try:
        pack = packs.load_pack(type_id)
    except PackError as e:
        raise _refused("unknown", str(e)) from e
    conn.execute("SELECT pg_advisory_xact_lock(hashtext('audit_log'))")  # number and entry in one step
    today = today or date.today()
    parent = drafting.revision_parent(conn, p, type_id, client_id, revises) if revises is not None else None
    number, version = (parent["number"], parent.get("version", 1) + 1) if parent else (
        drafting.next_number(conn, pack["sop"], today.year), 1)
    result = evaluate(type_id, client_id, answers, layout, today=today, draft_ref=number, client=record,
                      profile=record["profile"], approvals=_approvals(conn, type_id))
    if not result["ready"]:
        raise _refused("not_ready", "The draft is not ready.",
                       [{"label": i["label"], "issue": i["message"]} for i in result["issues"]])
    client = record
    content, png = _files(result, layout, stamp=DRAFT_STAMP, approved=False,
                          footer=_footer(result, number, version), author=p.name)
    filename = drafting._filename(number, client, "DRAFT", version)
    sha = drafting._store_file(conn, filename, content)
    payload = {
        "kind": "sop",
        "template": {"id": type_id, "version": pack["sop"]["version"], "sha256": pack["sha256"],
                     "status": pack["sop"]["status"], "engine": pack["engine"]},
        "number": number, "client": client_id, "tenant": p.tenant_id, "persona": p.id, "filename": filename,
        "file_sha256": sha, "version": version, "revises": revises, "date": today.isoformat(),
        "notice": result["pack"]["notice"],
        "answers": _recorded_answers(result),
        "rules": result["rules"],
        "model_sha": result["procedure"]["model_sha"],
        "layout": layout,
        "diagram_png_sha256": hashlib.sha256(png).hexdigest(),
        "warnings": result["warnings"],
        "approval": result["approval"],   # APP-07: the client's regions and the approvals the draft rests on
        "coverage": [{"id": c["id"], "applies": c["applies"], "met_by": c["met_by"]} for c in result["coverage"]],
    }
    if record["source"] == "library":   # a client added in the app: keep what the draft was built for
        payload["client_record"] = {k: record[k] for k in ("legal_name", "short_name", "profile")}
    recorded = append_event(conn, f"user:{p.id}", "draft", payload)
    return {"seq": recorded["seq"], "number": number, "filename": filename, "file_sha256": sha,
            "receipt": {"audit_seq": recorded["seq"], "audit_hash": recorded["hash"]}}


def _rebuild(payload: dict) -> dict | None:
    """Evaluate a recorded draft again from exactly the values it recorded; None if its pack changed."""
    pack = packs.load_pack(payload["template"]["id"])
    if pack["sha256"] != payload["template"]["sha256"]:
        return None
    answers = {k: {"value": v["value"], "by": v["by"], "note": v.get("note")} for k, v in payload["answers"].items()}
    record = payload.get("client_record")
    return evaluate(payload["template"]["id"], payload["client"], answers, payload.get("layout"),
                    today=date.fromisoformat(payload["date"]), draft_ref=payload["number"],
                    client=record, profile=record["profile"] if record else None,
                    approvals=(payload.get("approval") or {}).get("approvals"))


def detail_view(payload: dict) -> tuple[dict, list[dict], list[dict] | None, dict]:
    """What the draft detail page shows for an SOP draft: template view, recorded answers, preview."""
    pack = packs.load_pack(payload["template"]["id"])
    result = _rebuild(payload)
    questions = {q["id"]: q for q in pack["questions"]}
    role_names = {k: v["name"] for k, v in pack["roles"].items()}
    fields = []
    for qid, a in payload["answers"].items():
        if qid == ed.KEY:
            titles = {l["id"]: (payload["answers"].get("roles", {}).get("value") or {}).get(l["role"]) or role_names.get(l["role"], l["id"])
                      for l in pack["procedure"]["lanes"]}
            labels = {n["id"]: n["label"] if isinstance(n.get("label"), str) else n["id"] for n in pack["procedure"]["nodes"]}
            fields.append({"name": qid, "label": ed.LABEL, "group": "Roles and steps", "type": ed.KEY, "value": a["value"],
                           "display": ed.summary(ed.normalise(a["value"]), titles, labels), "source": a["source"],
                           "by": a["by"], "note": a.get("note")})
            continue
        q = questions.get(qid, {"text": qid, "group": None, "type": "text"})
        fields.append({"name": qid, "label": q["text"], "group": q.get("group"), "type": q.get("type"),
                       "value": a["value"], "display": _answer_text(q, a["value"], role_names), "source": a["source"],
                       "by": a["by"], "note": a.get("note")})
    template = {"id": pack["id"], "title": pack["sop"]["title"], "notice": payload["notice"],
                "version": payload["template"]["version"], "unchanged": result is not None,
                "status": payload["template"]["status"]}
    extra = {"kind": "sop", "warnings": payload.get("warnings", []),
             "coverage": result["coverage"] if result else None}
    return template, fields, (public(result)["preview"] if result else None), extra


def _answer_text(q: dict, value, role_names: dict | None = None) -> str:
    """An answer as the reviewer reads it: role names and procedure titles, never their internal codes."""
    if q.get("type") == "table":
        return f"{len(value)} rows"
    if q.get("type") == "bool":
        return "Yes" if value else "No"
    if q.get("type") in ("roles", "sop_refs"):
        if q.get("type") == "roles":   # the client's titles for the roles this SOP uses (its profile may hold more)
            names = role_names or {}
            return "; ".join(f"{names[k]}: {v}" for k, v in value.items() if v and k in names)
        return "; ".join(f"{q.get('sop_types', {}).get(k, k)}: {v or 'not yet written'}" for k, v in value.items())
    return display(q, value)


def approved_file(payload: dict, signature: str, signer_name: str) -> tuple[str, bytes]:
    """The approved Word file, rebuilt from the recorded values with the signature in the header."""
    result = _rebuild(payload)
    if result is None:
        raise SignatureRefused("not_in_force", "The knowledge pack changed after this draft was made. "
                                               "Generate the draft again from the current pack.")
    if not result["layout_ok"]:
        raise SignatureRefused("not_in_force", "The flowchart of this draft was laid out by an earlier version "
                                               "of the engine. Generate the draft again.")
    client = payload.get("client_record") or _client(payload["client"])
    version = payload.get("version", 1)
    content, _ = _files(result, payload["layout"], stamp=ISSUE_STAMP, approved=True,
                        footer=_footer(result, payload["number"], version), author=signer_name, signature=signature)
    return drafting._filename(payload["number"], client, "APPROVED", version), content
