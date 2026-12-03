"""The knowledge pack library (docs/knowledge-pack-library.md).

Every document template PQP drafts from (SOP knowledge packs, statement-of-work templates, the audit
pack and the core training topics, app/library_kinds.py) is listed here with its content, a worked example per region, the questions it asks and the requirements it
cites. PQP staff review it as SMEs: feedback on a specific item, reference templates, and a signed
decision per region.

Versions. A pack lives in files; each content state is registered as a version the first time it is
seen (its fingerprint is the pack's SHA-256). With it go a fingerprint per region of the content that
applies to that region. Content applies to a region when its condition names the region's market, or
when every requirement it rests on comes from that region's law or guidance; anything else applies
to every region. A new version therefore reopens approval only for the regions whose content changed,
and approvals of the other regions carry over (VER-04, APP-04). A change to shared content changes
every region's fingerprint, and one decision can cover them all (APP-09).
"""

import hashlib
import json
import re
from datetime import UTC, date, datetime, timedelta

import psycopg

from app import drafting, rates
from app import library_kinds as kinds
from app.audit import append_event
from app.review import (
    FAILED_ATTEMPTS_SQL,
    LOCKOUT_MINUTES,
    MAX_FAILED_ATTEMPTS,
    SignatureRefused,
    verify_password,
)
from app.sop import engine
from app.sop import pack as packs

ALL = "ALL"   # a pack without region-specific content is approved once, for every region
REGION_NAMES = {"GB": "Great Britain", "EU": "European Union", "US": "United States", ALL: "All regions"}
MEANINGS = {
    "approved": "Approved by an SME: content reviewed and approved for drafting for clients in {regions}",
    "changes_requested": "Changes requested by an SME for {regions}: not approved",
}
REFERENCE_TYPES = {
    "application/pdf": ".pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ".docx",
    "application/msword": ".doc",
}
AREAS = {  # the 13 areas of the SOP taxonomy (docs/sop-drafting-engine.md, 4.1), by code prefix
    "QS": "Quality system", "DC": "Documentation", "EV": "Events and changes", "AU": "Audits and oversight",
    "PE": "Personnel", "RL": "Release", "FE": "Facilities, equipment and systems", "MA": "Materials",
    "PR": "Production", "PK": "Packaging and labelling", "LB": "Laboratory", "DS": "Storage and distribution",
    "CT": "Clinical supply",
}


class LibraryRefused(Exception):
    def __init__(self, code: str, message: str, status: int = 422):
        super().__init__(message)
        self.code, self.status = code, status


def _staff(conn: psycopg.Connection, persona_id: str, act: bool = False) -> drafting.Persona:
    """PQP staff see the library; any of them except read-only auditors may act as an SME (ROLE-01)."""
    p = drafting.persona(conn, persona_id)
    if p.tenant_id != "pqp":
        raise LibraryRefused("not_allowed", "The knowledge pack library is open to PQP staff only.", 403)
    if act and p.role == "auditor":
        raise LibraryRefused("not_allowed", "Auditors read the library; they do not review packs.", 403)
    return p


# --- the packs and their items ----------------------------------------------------------------------

def pack_ids() -> list[str]:
    return [f"sop.{t}" for t in packs.type_ids()] + [f"tpl.{t}" for t in drafting.template_ids()] + kinds.ids()


def _load(pack_id: str) -> tuple[str, dict]:
    kind, _, key = pack_id.partition(".")
    try:
        if kind == "sop":
            return kind, packs.load_pack(key)
        if kind == "tpl" and key in drafting.template_ids():
            return kind, drafting.load_template(key)
        if kind in kinds.KINDS and (pack := kinds.load(kind, key)) is not None:
            return kind, pack
    except (packs.PackError, FileNotFoundError, ValueError) as e:
        raise LibraryRefused("unknown", f"No knowledge pack called {pack_id}.", 404) from e
    raise LibraryRefused("unknown", f"No knowledge pack called {pack_id}.", 404)


def _condition_regions(cond) -> set[str] | None:
    """Regions a condition limits content to, when it tests the client's markets."""
    found: set[str] = set()

    def walk(node):
        if isinstance(node, dict):
            for op, args in node.items():
                if op in ("includes", "includes_any", "in") and isinstance(args, list) and args \
                        and isinstance(args[0], str) and args[0].endswith(".markets"):
                    value = args[1]
                    found.update(value if isinstance(value, list) else [value])
                elif op != "not":
                    walk(args)
        elif isinstance(node, list):
            for x in node:
                walk(x)

    walk(cond or {})
    return found or None


def _basis_regions(basis, pack: dict) -> set[str] | None:
    """Regions of the requirements content rests on, when none of them applies everywhere."""
    regions: set[str] = set()
    for rid in basis or []:
        req = pack["requirements"].get(rid)
        if req is None:
            return None
        juris = pack["sources"][req["source"]]["jurisdictions"]
        if "international" in juris:
            return None
        regions.update(juris)
    return regions or None


def _regions(pack: dict, cond=None, basis=None) -> list[str] | None:
    found = _condition_regions(cond) or _basis_regions(basis, pack)
    return sorted(found) if found else None


def pack_regions(kind: str, pack: dict) -> list[str]:
    if kind != "sop":
        return [ALL]
    found = {j for s in pack["sources"].values() for j in s["jurisdictions"] if j != "international"}
    return sorted(found) or [ALL]


def _text(value) -> str:
    return " ".join(str(value).split()) if value is not None else ""


def items(kind: str, pack: dict) -> list[dict]:
    """Every reviewable item of a pack: what it is, its label, its content and the regions it applies to
    (None: every region)."""
    out: list[dict] = []

    def add(item_kind, item_id, label, content, regions=None, section=None):
        out.append({"kind": item_kind, "id": item_id, "label": label, "content": content, "regions": regions,
                    "section": section})

    if kind in kinds.KINDS:
        return kinds.items(kind, pack)
    if kind == "tpl":
        for f in pack["fields"]:
            add("question", f["name"], f.get("ask") or f["label"], f)
        for i, b in enumerate(pack["body"]):
            text = next((v for k, v in b.items() if isinstance(v, str)), json.dumps(b))
            add("wording", f"body.{i}", _text(text)[:90], b)
        return out
    sop = pack["sop"]
    for s in sop["sections"]:
        add("section", s["id"], s["title"], {k: v for k, v in s.items() if k != "blocks"}, _regions(pack, s.get("when")),
            s["id"])
        for i, b in enumerate(s.get("blocks", [])):
            text = b.get("p") or (b.get("table") or {}).get("caption") or json.dumps(b.get("bullets") or b)
            add("wording", f"{s['id']}.{i}", _text(text)[:90], b, _regions(pack, b.get("when"), b.get("basis")), s["id"])
        for term in s.get("terms", []):
            spec = term if isinstance(term, dict) else {"term": term}
            g = pack["glossary"].get(spec["term"], {})
            add("definition", spec["term"], spec["term"], g, _regions(pack, spec.get("when")), s["id"])
        for a in s.get("acronyms", []):
            add("acronym", a["term"], a["term"], a, _regions(pack, a.get("when")), s["id"])
    for q in pack["questions"]:
        add("question", q["id"], q["text"], q, _regions(pack, q.get("visible_when")))
    for t in pack["tables"]:
        for i, r in enumerate(t["rules"]):
            add("rule", f"{t['id']}.{i}", _text(r.get("basis") or t["id"]), r, _regions(pack, r.get("when")))
    proc = pack["procedure"]
    for n in proc["nodes"]:
        add("step", n["id"], n.get("label") if isinstance(n.get("label"), str) else n["id"], n,
            _regions(pack, n.get("when"), n.get("basis")))
    add("procedure", "flow", "Lanes, phases and connections",
        {k: proc.get(k) for k in ("lanes", "phases", "edges", "routes")})
    for rid, r in pack["requirements"].items():
        juris = pack["sources"][r["source"]]["jurisdictions"]
        add("requirement", rid, f"{pack['sources'][r['source']]['title'].split(':')[0]} {r['locator']}", r,
            None if "international" in juris else sorted(juris))
    for sid, src in pack["sources"].items():
        juris = src["jurisdictions"]
        add("source", sid, src["title"], src, None if "international" in juris else sorted(juris))
    for rid, role in pack["roles"].items():
        add("role", rid, role.get("name", rid), role)
    add("pack", "sop", sop["title"], {k: v for k, v in sop.items() if k not in ("sections",)})
    return out


def _print(entries: list[dict]) -> str:
    return hashlib.sha256(json.dumps(sorted(([e["kind"], e["id"], e["content"]] for e in entries), key=str),
                                     sort_keys=True, default=str).encode()).hexdigest()


def region_prints(kind: str, pack: dict) -> dict[str, str]:
    """For each region the pack covers, a fingerprint of all the content that applies to it."""
    all_items = items(kind, pack)
    return {r: _print([i for i in all_items if i["regions"] is None or r == ALL or r in i["regions"]])
            for r in pack_regions(kind, pack)}


def _describe(kind: str, pack: dict) -> dict:
    if kind in kinds.KINDS:
        return kinds.describe(kind, pack)
    if kind == "sop":
        sop = pack["sop"]
        return {"title": sop["title"], "doc_type": "Standard operating procedure", "summary": _text(sop["summary"]),
                "area": AREAS.get(pack["id"][:2], pack["id"][:2]), "label": sop["version"], "code": pack["id"]}
    return {"title": pack["title"], "doc_type": "Statement of work", "summary": _text(pack.get("summary")),
            "area": "Audits", "label": str(pack["version"]), "code": pack["id"]}


# --- versions -----------------------------------------------------------------------------------

VERSION_SQL = "SELECT version_no, sha256, label, regions, region_prints, summary, created_at FROM pack_versions"


def _versions(conn: psycopg.Connection, pack_id: str) -> list[dict]:
    rows = conn.execute(VERSION_SQL + " WHERE pack_id = %s ORDER BY version_no", (pack_id,)).fetchall()
    return [{"version_no": r[0], "sha256": r[1], "label": r[2], "regions": r[3], "region_prints": r[4],
             "summary": r[5], "created_at": r[6].isoformat()} for r in rows]


def ensure_version(conn: psycopg.Connection, pack_id: str) -> dict:
    """The pack's current version, registered (with any approvals carried over) if it is new."""
    kind, pack = _load(pack_id)
    current = next((v for v in _versions(conn, pack_id) if v["sha256"] == pack["sha256"]), None)
    if current:
        return current
    conn.execute("SELECT pg_advisory_xact_lock(hashtext('audit_log'))")
    versions = _versions(conn, pack_id)
    current = next((v for v in versions if v["sha256"] == pack["sha256"]), None)
    if current:
        return current
    previous = versions[-1] if versions else None
    prints = region_prints(kind, pack)
    regions = list(prints)
    number = previous["version_no"] + 1 if previous else 1
    changed = sorted(r for r in regions if not previous or previous["region_prints"].get(r) != prints[r])
    summary = ("First version in the library" if not previous else
               f"Content changed for {', '.join(REGION_NAMES.get(r, r) for r in changed)}" if changed else
               "Changed without affecting any region's content")
    snapshot = {"items": [{k: i[k] for k in ("kind", "id", "label", "regions", "content")} for i in items(kind, pack)]}
    conn.execute("INSERT INTO pack_versions (pack_id, version_no, sha256, label, regions, region_prints, snapshot, summary) "
                 "VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                 (pack_id, number, pack["sha256"], _describe(kind, pack)["label"], regions, json.dumps(prints),
                  json.dumps(snapshot, default=str), summary))
    append_event(conn, "system:library", "pack_version",
                 {"pack": pack_id, "version": number, "sha256": pack["sha256"], "regions": regions,
                  "changed_regions": changed, "previous": previous["version_no"] if previous else None})
    if previous:   # APP-04: approvals of regions this version did not change carry over
        held = _status(conn, pack_id, previous["version_no"], previous["regions"])
        for r in regions:
            d = held.get(r)
            if r not in changed and d and d["decision"] == "approved":
                recorded = append_event(conn, "system:library", "pack_approval_carried",
                                        {"pack": pack_id, "region": r, "from_version": d["approved_on"],
                                         "to_version": number, "signer": d["signer"]})
                conn.execute("INSERT INTO pack_decisions (pack_id, version_no, region, decision, signer, signer_name, "
                             "meaning, carried_from, audit_seq) VALUES (%s, %s, %s, 'approved', %s, %s, %s, %s, %s)",
                             (pack_id, number, r, d["signer"], d["signer_name"], d["meaning"], d["approved_on"],
                              recorded["seq"]))
    return next(v for v in _versions(conn, pack_id) if v["sha256"] == pack["sha256"])


def _status(conn: psycopg.Connection, pack_id: str, version_no: int, regions: list[str]) -> dict[str, dict]:
    """The latest decision per region on one version (none: in SME review)."""
    rows = conn.execute(
        "SELECT DISTINCT ON (region) region, decision, signer, signer_name, meaning, reason, carried_from, signed_at "
        "FROM pack_decisions WHERE pack_id = %s AND version_no = %s ORDER BY region, id DESC",
        (pack_id, version_no)).fetchall()
    return _decisions(rows, regions, version_no)


def _decisions(rows, regions: list[str], version_no: int) -> dict[str, dict]:
    return {r[0]: {"decision": r[1], "signer": r[2], "signer_name": r[3], "meaning": r[4], "reason": r[5],
                   "carried_from": r[6], "signed_at": r[7].isoformat(), "approved_on": r[6] if r[6] else version_no}
            for r in rows if r[0] in regions}


def approvals(conn: psycopg.Connection, pack_id: str, sha256: str) -> dict[str, dict]:
    """The approved regions of the pack version with this fingerprint (for drafts, APP-06 and APP-07)."""
    row = conn.execute("SELECT version_no, regions FROM pack_versions WHERE pack_id = %s AND sha256 = %s",
                       (pack_id, sha256)).fetchone()
    if row is None:
        return {}
    return {r: {"version": row[0], "signer_name": d["signer_name"], "signed_at": d["signed_at"],
                "carried_from": d["carried_from"]}
            for r, d in _status(conn, pack_id, row[0], row[1]).items() if d["decision"] == "approved"}


def current_approvals(conn: psycopg.Connection, ids: list[str]) -> dict[str, set[str]]:
    """For each pack, the regions its current content is SME-approved for (empty when that content is not yet
    registered or not approved). Two queries for any number of packs."""
    shas = {pid: _load(pid)[1]["sha256"] for pid in ids}
    rows = conn.execute("SELECT pack_id, version_no, regions, sha256 FROM pack_versions WHERE pack_id = ANY(%s)",
                        (list(shas),)).fetchall()
    current = {r[0]: (r[1], r[2]) for r in rows if shas.get(r[0]) == r[3]}
    out: dict[str, set[str]] = {pid: set() for pid in ids}
    if not current:
        return out
    held = list(current)
    for r in conn.execute(LATEST_DECISIONS_SQL, (held, [current[p][0] for p in held])).fetchall():
        if r[2] == "approved" and r[1] in current[r[0]][1]:
            out[r[0]].add(r[1])
    return out


def approved_for(regions: set[str], markets: list[str]) -> bool:
    """Approved for a client in these markets: for every region, or for each of the markets (as for SOP drafts)."""
    return ALL in regions or (bool(markets) and set(markets) <= regions)


def _state(decision: dict | None) -> str:
    if decision is None:
        return "in_review"
    return "approved" if decision["decision"] == "approved" else "changes_requested"


# --- the library and a pack ---------------------------------------------------------------------

LATEST_DECISIONS_SQL = """
SELECT DISTINCT ON (d.pack_id, d.region) d.pack_id, d.region, d.decision, d.signer, d.signer_name, d.meaning, d.reason,
       d.carried_from, d.signed_at
  FROM pack_decisions d JOIN unnest(%s::text[], %s::int[]) AS v(pack_id, version_no)
    ON v.pack_id = d.pack_id AND v.version_no = d.version_no
 ORDER BY d.pack_id, d.region, d.id DESC
"""


def library(conn: psycopg.Connection, persona_id: str) -> list[dict]:
    """Every pack with its status. Four queries for the whole library, not several per pack: the database is
    a network hop away, and the library has dozens of packs."""
    _staff(conn, persona_id)
    ids = pack_ids()
    registered: dict[str, list[dict]] = {}
    for r in conn.execute(VERSION_SQL.replace("SELECT ", "SELECT pack_id, ", 1) + " ORDER BY pack_id, version_no").fetchall():
        registered.setdefault(r[0], []).append({"version_no": r[1], "sha256": r[2], "label": r[3], "regions": r[4],
                                                "region_prints": r[5], "summary": r[6], "created_at": r[7].isoformat()})
    current = {}
    for pid in ids:
        sha = _load(pid)[1]["sha256"]
        current[pid] = next((v for v in registered.get(pid, []) if v["sha256"] == sha), None) or ensure_version(conn, pid)
    rows: dict[str, list] = {}
    for r in conn.execute(LATEST_DECISIONS_SQL, (ids, [current[p]["version_no"] for p in ids])).fetchall():
        rows.setdefault(r[0], []).append(r[1:])
    last = dict(conn.execute("SELECT pack_id, max(signed_at) FROM pack_decisions WHERE carried_from IS NULL "
                             "GROUP BY pack_id").fetchall())
    feedback = dict(conn.execute("SELECT pack_id, count(*) FROM pack_feedback WHERE status = 'open' "
                                 "GROUP BY pack_id").fetchall())
    out = []
    for pid in ids:
        kind, pack = _load(pid)
        version = current[pid]
        decisions = _decisions(rows.get(pid, []), version["regions"], version["version_no"])
        last_at, open_feedback = last.get(pid), feedback.get(pid, 0)
        out.append(_describe(kind, pack) | {
            "id": pid, "kind": kind, "version": version["version_no"], "since": version["created_at"],
            "regions": version["regions"],
            "status": {r: _state(decisions.get(r)) for r in version["regions"]},
            "last_decision": last_at.isoformat() if last_at else None, "open_feedback": open_feedback,
            "search": " ".join(_text(i["label"]) + " " + _text(json.dumps(i["content"], default=str))
                               for i in items(kind, pack))[:20000].lower(),
        })
    return out


def _cond_text(cond, questions: dict) -> str | None:
    """A condition in words: which answer it depends on."""
    if not cond:
        return None
    parts = []

    def name(path: str) -> str:
        key = path.split(".", 1)[1] if "." in path else path
        if path.startswith("answers.") and key in questions:
            return f"“{questions[key]['text']}”"
        return key.replace("_", " ")

    def walk(node, negate=False):
        for op, args in node.items():
            if op in ("all", "any"):
                for a in args:
                    walk(a, negate)
            elif op == "not":
                walk(args, not negate)
            elif isinstance(args, list) and args and isinstance(args[0], str):
                value = args[1] if len(args) > 1 else None
                shown = ", ".join(map(str, value)) if isinstance(value, list) else (
                    "yes" if value is True else "no" if value is False else str(value))
                verb = {"eq": "is", "ne": "is not", "includes": "includes", "includes_any": "includes any of",
                        "in": "is one of", "includes_row": "has a row with", "gt": ">", "gte": "≥", "lt": "<",
                        "lte": "≤"}.get(op, op)
                parts.append(f"{'not: ' if negate else ''}{name(args[0])} {verb} {shown}")
            elif op == "exists":
                parts.append(f"{name(args)} is known")

    walk(cond)
    return "; ".join(parts) or None


def pack_detail(conn: psycopg.Connection, persona_id: str, pack_id: str) -> dict:
    p = _staff(conn, persona_id)
    kind, pack = _load(pack_id)
    version = ensure_version(conn, pack_id)
    versions = _versions(conn, pack_id)
    questions = {q["id"]: q for q in pack["questions"]} if kind == "sop" else {}
    all_items = items(kind, pack)
    history = []
    for v in versions:
        rows = conn.execute("SELECT id, region, decision, signer_name, meaning, reason, carried_from, signed_at, audit_seq "
                            "FROM pack_decisions WHERE pack_id = %s AND version_no = %s ORDER BY id",
                            (pack_id, v["version_no"])).fetchall()
        history.append({k: v[k] for k in ("version_no", "label", "regions", "summary", "created_at", "sha256")}
                       | {"decisions": [{"id": r[0], "region": r[1], "decision": r[2], "signer_name": r[3],
                                         "meaning": r[4], "reason": r[5], "carried_from": r[6],
                                         "signed_at": r[7].isoformat(), "audit_seq": r[8]} for r in rows]})
    decisions = _status(conn, pack_id, version["version_no"], version["regions"])
    out = _describe(kind, pack) | {
        "id": pack_id, "kind": kind, "version": version["version_no"], "sha256": version["sha256"],
        "regions": version["regions"], "region_names": {r: REGION_NAMES.get(r, r) for r in version["regions"]},
        "status": {r: _state(decisions.get(r)) for r in version["regions"]},
        "decisions": decisions, "versions": history,
        "can_act": p.role != "auditor",
        "items": [{"kind": i["kind"], "id": i["id"], "label": i["label"], "regions": i["regions"],
                   "section": i["section"]} for i in all_items],
        "feedback": feedback(conn, pack_id), "references": references(conn, pack_id),
        "to_update": documents_to_update(conn, persona_id, pack_id),
    }
    changed = item_changes_since(conn, pack_id, out["feedback"])
    for f in out["feedback"]:
        f["item_changed_in"] = changed.get(f["id"])
    if kind == "sop":
        sections = []
        for s in pack["sop"]["sections"]:
            blocks = []
            for i, b in enumerate(s.get("blocks", [])):
                text = b.get("p") or ("Bullets from: " + b["bullets"]["from"] if "bullets" in b else
                                      f"Table: {b['table']['caption']} (from “{questions.get(b['table']['from'], {}).get('text', b['table']['from'])}”)"
                                      if "table" in b else json.dumps(b))
                blocks.append({"id": f"{s['id']}.{i}", "text": _text(text), "when": _cond_text(b.get("when"), questions),
                               "regions": _regions(pack, b.get("when"), b.get("basis")), "basis": b.get("basis") or []})
            sections.append({"id": s["id"], "title": s["title"], "parent": s.get("parent"), "generate": s.get("generate"),
                             "when": _cond_text(s.get("when"), questions), "regions": _regions(pack, s.get("when")),
                             "blocks": blocks})
        out["template"] = {"sections": sections,
                           "steps": [{"id": n["id"], "kind": n["kind"], "lane": n["lane"], "phase": n["phase"],
                                      "label": n.get("label") if isinstance(n.get("label"), str) else None,
                                      "text": _text(n["text"]) if isinstance(n.get("text"), str) else
                                      " / ".join(_text(t.get("text")) for t in n["text"]),
                                      "when": _cond_text(n.get("when"), questions),
                                      "regions": _regions(pack, n.get("when"), n.get("basis"))}
                                     for n in pack["procedure"]["nodes"]],
                           "phases": pack["procedure"]["phases"],
                           "roles": [{"id": k, "name": v.get("name", k)} for k, v in pack["roles"].items()]}
        out["questions"] = [{"id": q["id"], "layer": q["layer"], "group": q.get("group"), "text": q["text"],
                             "help": q.get("help"), "type": q["type"], "options": q.get("options"),
                             "columns": q.get("columns"), "required": bool(q.get("required")), "policy": bool(q.get("policy")),
                             "profile": q.get("profile"), "when": _cond_text(q.get("visible_when"), questions),
                             "regions": _regions(pack, q.get("visible_when")),
                             "default": ({k: q["default"].get(k) for k in ("value", "class", "note")}
                                         | {"mode": q["default"].get("mode", "offer" if q.get("policy") else "apply")})
                             if q.get("default") else None}
                            for q in pack["questions"]]
        out["requirements"] = [{"id": rid, "source": r["source"], "source_title": pack["sources"][r["source"]]["title"],
                                "locator": r["locator"], "quote": _text(r["quote"]), "class": r["class"],
                                "regions": None if "international" in pack["sources"][r["source"]]["jurisdictions"]
                                else sorted(pack["sources"][r["source"]]["jurisdictions"]),
                                "applies_when": _cond_text(r.get("applies_when"), questions)}
                               for rid, r in pack["requirements"].items()]
    elif kind in kinds.KINDS:
        out["template"] = kinds.template(kind, pack)
        out["questions"] = []
        out["requirements"] = kinds.requirements(kind, pack)
    else:
        out["template"] = {"body": [{"id": f"body.{i}", "kind": next(iter(b)), "text": _text(next(iter(b.values())))
                                     if isinstance(next(iter(b.values())), str) else json.dumps(next(iter(b.values())))}
                                    for i, b in enumerate(pack["body"])]}
        out["questions"] = [{"id": f["name"], "text": f.get("ask") or f["label"], "label": f["label"],
                             "source": f.get("source"), "type": f.get("type", "text"), "options": f.get("options"),
                             "required": not f.get("optional"), "group": f.get("group"), "help": f.get("hint"),
                             "rule": f.get("rule"), "regions": None, "when": None, "default": None}
                            for f in pack["fields"]]
        out["requirements"] = []
    return out


# --- worked examples (PACK-02, PACK-05): fictional clients only ---------------------------------

EXAMPLE_CLIENT = "halcyra"    # Bluefield Therapeutics, a fictional client written for this demo
EXAMPLE_NOTE = ("Worked example for a fictional client (Bluefield Therapeutics, written for this demo). "
                "No real client data.")


def _sop_example_answers(type_id: str, region: str) -> dict:
    """The fictional client's answers, with the pack's offered suggestions accepted and the region set."""
    answers = {"markets": {"value": [region], "by": "client", "note": "worked example"}} if region != ALL else {}
    for _ in range(3):   # a suggestion can make another question visible
        state = engine.evaluate(type_id, EXAMPLE_CLIENT, answers)
        added = {q["id"]: {"value": q["default"]["value"], "by": "client", "note": "worked example"}
                 for q in state["questions"] if q["visible"] and q["value"] is None and q.get("default")
                 and q["default"]["mode"] == "offer" and q["id"] not in answers}
        if not added:
            break
        answers |= added
    return answers


def _sow_example_inputs(today: date) -> dict:
    def weekday(d: date) -> date:
        while d.weekday() >= 5:
            d += timedelta(days=1)
        return d
    start = weekday(today + timedelta(days=60))
    end = weekday(start + timedelta(days=1))
    site = drafting.load_register()["clients"][EXAMPLE_CLIENT]["sites"][0]["name"]
    return {"client_ref": {"value": "EXAMPLE-AUD-0001"}, "site": {"value": site},
            "audit_start": {"value": start.isoformat()}, "audit_end": {"value": end.isoformat()},
            "audit_mode": {"value": "Onsite"}, "audit_scope": {"value": "Example scope: requalification of a fill and finish line"},
            "sign_by": {"value": weekday(today + timedelta(days=30)).isoformat()},
            # the project statement of work's own questions (each template ignores the other's)
            "project_title": {"value": "Example: quality system remediation"}, "pricing": {"value": "fixed"},
            "project_objective": {"value": "Example objective: close the gaps found at the last inspection and keep "
                                           "the quality system inspection-ready."},
            "project_start": {"value": weekday(today + timedelta(days=45)).isoformat()}}


def worked_example(conn: psycopg.Connection, persona_id: str, pack_id: str, region: str, layout: dict | None) -> dict:
    _staff(conn, persona_id)
    kind, pack = _load(pack_id)
    if region not in pack_regions(kind, pack):
        raise LibraryRefused("invalid", "This pack does not cover that region.")
    if kind in kinds.KINDS:
        client = drafting.load_register()["clients"][EXAMPLE_CLIENT]["legal_name"]
        built = kinds.audit_example(client) if kind == "aud" else kinds.topic_example(pack["id"], client)
        return {"kind": kind, "region": region, "note": EXAMPLE_NOTE, "preview": built["preview"], "ready": True,
                "_file": built["file"]}
    if kind == "sop":
        result = engine.evaluate(pack["id"], EXAMPLE_CLIENT, _sop_example_answers(pack["id"], region), layout,
                                 draft_ref="EXAMPLE")
        return {"kind": "sop", "region": region, "note": EXAMPLE_NOTE, "preview": result["preview"],
                "procedure": result["procedure"], "ready": result["ready"], "layout_ok": result["layout_ok"],
                "_result": result}
    ctx = drafting.Context(EXAMPLE_CLIENT, date.today(), "SOW-EXAMPLE", rates=rates.current(conn)[0])
    result = drafting.evaluate(pack, drafting.load_register(), ctx, _sow_example_inputs(date.today()))
    return {"kind": "tpl", "region": region, "note": EXAMPLE_NOTE, "preview": result["preview"], "ready": result["ready"],
            "_result": result}


def example_docx(conn: psycopg.Connection, persona_id: str, pack_id: str, region: str, layout: dict | None) -> tuple[str, bytes]:
    example = worked_example(conn, persona_id, pack_id, region, layout)
    stamp = "WORKED EXAMPLE · FICTIONAL CLIENT · NOT FOR USE"
    if "_file" in example:   # the audit pack (a zip of every document) and training topics (a deck)
        return example["_file"]
    if example["kind"] == "sop":
        if not example["layout_ok"]:
            raise LibraryRefused("not_ready", "The worked example's flowchart is not laid out.")
        content, _ = engine._files(example["_result"], layout, stamp=stamp, approved=False,
                                   footer=EXAMPLE_NOTE, author="PQP knowledge pack library")
        return f"{pack_id}_worked-example_{region}.docx", content
    result = example["_result"]
    template = _load(pack_id)[1]
    content = drafting.build_docx(result["preview"], stamp=stamp, footer=EXAMPLE_NOTE,
                                  title=f"{template['title']} (worked example)", author="PQP knowledge pack library")
    return f"{pack_id}_worked-example.docx", content


# --- feedback (section D) ---------------------------------------------------------------------------

FEEDBACK_SQL = """
SELECT f.id, f.version_no, f.item_kind, f.item_id, f.item_label, f.author, a.name, f.created_at, f.body,
       f.proposed_text, f.status, f.status_reason, s.name, f.status_at, f.resolved_in
  FROM pack_feedback f JOIN users a ON a.id = f.author LEFT JOIN users s ON s.id = f.status_by
"""


def feedback(conn: psycopg.Connection, pack_id: str) -> list[dict]:
    rows = conn.execute(FEEDBACK_SQL + " WHERE f.pack_id = %s ORDER BY f.id DESC", (pack_id,)).fetchall()
    return [{"id": r[0], "version": r[1], "item_kind": r[2], "item_id": r[3], "item_label": r[4], "author": r[5],
             "author_name": r[6], "created_at": r[7].isoformat(), "body": r[8], "proposed_text": r[9], "status": r[10],
             "status_reason": r[11], "status_by_name": r[12], "status_at": r[13].isoformat() if r[13] else None,
             "resolved_in": r[14]} for r in rows]


def add_feedback(conn: psycopg.Connection, persona_id: str, pack_id: str, item_kind: str, item_id: str, body: str,
                 proposed_text: str | None) -> dict:
    p = _staff(conn, persona_id, act=True)
    kind, pack = _load(pack_id)
    version = ensure_version(conn, pack_id)
    body, proposed = (body or "").strip(), (proposed_text or "").strip() or None
    if len(body) < 2:
        raise LibraryRefused("invalid", "Write the feedback first.")
    if item_kind == "pack" and item_id == "whole":
        label = "The whole pack"
    else:
        item = next((i for i in items(kind, pack) if i["kind"] == item_kind and i["id"] == item_id), None)
        if item is None:
            raise LibraryRefused("invalid", "That item is not part of this pack.")
        label = _text(item["label"])[:200]
    row = conn.execute("INSERT INTO pack_feedback (pack_id, version_no, item_kind, item_id, item_label, author, body, "
                       "proposed_text) VALUES (%s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
                       (pack_id, version["version_no"], item_kind, item_id, label, p.id, body, proposed)).fetchone()
    append_event(conn, f"user:{p.id}", "pack_feedback",
                 {"pack": pack_id, "version": version["version_no"], "feedback": row[0], "item": f"{item_kind}:{item_id}",
                  "body": body, "proposed_text": proposed})
    return {"id": row[0]}


def set_feedback_status(conn: psycopg.Connection, persona_id: str, feedback_id: int, status: str, reason: str | None,
                        resolved_in: int | None) -> dict:
    p = _staff(conn, persona_id, act=True)
    row = conn.execute("SELECT pack_id, status FROM pack_feedback WHERE id = %s FOR UPDATE", (feedback_id,)).fetchone()
    if row is None:
        raise LibraryRefused("unknown", "This feedback could not be found.", 404)
    if status not in ("open", "accepted", "not_accepted", "resolved"):
        raise LibraryRefused("invalid", "Unknown feedback status.")
    reason = (reason or "").strip() or None
    if status == "not_accepted" and not reason:
        raise LibraryRefused("invalid", "Say why the feedback is not accepted.")
    if status == "resolved":
        versions = {v["version_no"] for v in _versions(conn, row[0])}
        if resolved_in not in versions:
            raise LibraryRefused("invalid", "Name the version that resolves it.")
    conn.execute("UPDATE pack_feedback SET status = %s, status_reason = %s, status_by = %s, status_at = now(), "
                 "resolved_in = %s WHERE id = %s",
                 (status, reason, p.id, resolved_in if status == "resolved" else None, feedback_id))
    append_event(conn, f"user:{p.id}", "pack_feedback_status",
                 {"pack": row[0], "feedback": feedback_id, "from": row[1], "to": status, "reason": reason,
                  "resolved_in": resolved_in if status == "resolved" else None})
    return {"id": feedback_id, "status": status}


# --- reference templates (section E) ------------------------------------------------------------------

def references(conn: psycopg.Connection, pack_id: str) -> list[dict]:
    rows = conn.execute(
        "SELECT r.id, r.filename, r.content_type, r.size_bytes, r.sha256, r.note, u.name, r.uploaded_at, d.name, "
        "r.deleted_at, r.delete_reason FROM pack_references r JOIN users u ON u.id = r.uploaded_by "
        "LEFT JOIN users d ON d.id = r.deleted_by WHERE r.pack_id = %s ORDER BY r.id DESC", (pack_id,)).fetchall()
    return [{"id": r[0], "filename": r[1], "content_type": r[2], "size_bytes": r[3], "sha256": r[4], "note": r[5],
             "uploaded_by_name": r[6], "uploaded_at": r[7].isoformat(), "deleted_by_name": r[8],
             "deleted_at": r[9].isoformat() if r[9] else None, "delete_reason": r[10]} for r in rows]


def upload_reference(conn: psycopg.Connection, persona_id: str, pack_id: str, filename: str, content_type: str,
                     content: bytes, note: str | None) -> dict:
    p = _staff(conn, persona_id, act=True)
    _load(pack_id)
    name = re.sub(r"[\x00-\x1f/\\]+", "_", (filename or "").strip())[:255]
    ext = name.lower().rsplit(".", 1)[-1] if "." in name else ""
    if content_type not in REFERENCE_TYPES or ext not in ("pdf", "docx", "doc"):
        raise LibraryRefused("invalid", "Upload a Word (.docx, .doc) or PDF file.")
    if not content:
        raise LibraryRefused("invalid", "The file is empty.")
    magic_ok = content.startswith(b"%PDF") if ext == "pdf" else content.startswith(b"PK") if ext == "docx" \
        else content.startswith(b"\xd0\xcf\x11\xe0")
    if not magic_ok:
        raise LibraryRefused("invalid", "The file's content does not match its type.")
    sha = hashlib.sha256(content).hexdigest()
    row = conn.execute("INSERT INTO pack_references (pack_id, filename, content_type, size_bytes, sha256, note, "
                       "uploaded_by, content) VALUES (%s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
                       (pack_id, name, content_type, len(content), sha, (note or "").strip() or None, p.id,
                        content)).fetchone()
    append_event(conn, f"user:{p.id}", "pack_reference_uploaded",
                 {"pack": pack_id, "reference": row[0], "filename": name, "sha256": sha, "size": len(content),
                  "note": (note or "").strip() or None})
    return {"id": row[0], "sha256": sha}


def open_reference(conn: psycopg.Connection, persona_id: str, reference_id: int) -> tuple[str, str, bytes]:
    p = _staff(conn, persona_id)
    row = conn.execute("SELECT pack_id, filename, content_type, content, sha256 FROM pack_references WHERE id = %s",
                       (reference_id,)).fetchone()
    if row is None or row[3] is None:
        raise LibraryRefused("unknown", "This reference template is not available.", 404)
    if hashlib.sha256(bytes(row[3])).hexdigest() != row[4]:
        raise LibraryRefused("unknown", "This file has changed since it was uploaded and is not served.", 409)
    append_event(conn, f"user:{p.id}", "pack_reference_opened", {"pack": row[0], "reference": reference_id})
    return row[1], row[2], bytes(row[3])


def delete_reference(conn: psycopg.Connection, persona_id: str, reference_id: int, reason: str) -> dict:
    p = _staff(conn, persona_id, act=True)
    reason = (reason or "").strip()
    if len(reason) < 3:
        raise LibraryRefused("invalid", "Say why the file is being deleted.")
    row = conn.execute("SELECT pack_id, filename, sha256, deleted_at FROM pack_references WHERE id = %s FOR UPDATE",
                       (reference_id,)).fetchone()
    if row is None or row[3] is not None:
        raise LibraryRefused("unknown", "This reference template is not available.", 404)
    conn.execute("UPDATE pack_references SET content = NULL, deleted_by = %s, deleted_at = now(), delete_reason = %s "
                 "WHERE id = %s", (p.id, reason, reference_id))
    append_event(conn, f"user:{p.id}", "pack_reference_deleted",
                 {"pack": row[0], "reference": reference_id, "filename": row[1], "sha256": row[2], "reason": reason})
    return {"id": reference_id, "deleted": True}


# --- SME decisions (section G): electronic signatures per region -----------------------------------

SME_SQL = "SELECT name, title, tenant_id, role, signing_password_hash FROM users WHERE id = %s"
SME_FAILED_SQL = FAILED_ATTEMPTS_SQL.replace("('review', 'draft_review')", "('review', 'draft_review', 'pack_decision')")


def _authenticate_sme(conn: psycopg.Connection, actor: str, persona_id: str, password: str) -> tuple[str, str]:
    """Any PQP staff member may sign as an SME (ROLE-01), with their own signing password and the same
    lockout after wrong passwords as every other signature."""
    row = conn.execute(SME_SQL, (persona_id,)).fetchone()
    if row is None or row[2] != "pqp" or row[3] == "auditor":
        raise SignatureRefused("not_a_signer", "Only PQP staff may sign as an SME.")
    name, title, _, _, password_hash = row
    if password_hash is None:
        raise SignatureRefused("no_signing_password", "No signing password has been set for you. "
                                                      "Set one with: uv run python -m app.review_cli set-password <your id>")
    failed = conn.execute(SME_FAILED_SQL, {"actor": actor, "minutes": LOCKOUT_MINUTES}).fetchone()[0]
    if failed >= MAX_FAILED_ATTEMPTS:
        raise SignatureRefused("locked", f"Signing is locked after {failed} wrong passwords. "
                                         f"Try again in {LOCKOUT_MINUTES} minutes.")
    if not verify_password(password, password_hash):
        left = MAX_FAILED_ATTEMPTS - failed - 1
        raise SignatureRefused("wrong_password", f"Wrong password. {left} attempt(s) left before signing is locked."
                               if left else f"Wrong password. Signing is now locked for {LOCKOUT_MINUTES} minutes.")
    return name, title


def decide(conn: psycopg.Connection, persona_id: str, pack_id: str, version_no: int, regions: list[str],
           decision: str, password: str, reason: str | None) -> dict:
    """Approve, or request changes to, one pack version for the chosen regions. Caller commits, also when
    SignatureRefused is raised: every refused attempt is recorded."""
    actor = f"user:{persona_id}"[:80]
    try:
        return _decide(conn, actor, persona_id, pack_id, version_no, regions, decision, password, reason)
    except SignatureRefused as e:
        append_event(conn, actor, "signature_refused",
                     {"pack": pack_id, "version": version_no, "decision": decision, "code": e.code, "detail": str(e)})
        raise


def _decide(conn, actor, persona_id, pack_id, version_no, regions, decision, password, reason) -> dict:
    if decision not in MEANINGS:
        raise LibraryRefused("invalid", "Choose to approve or to request changes.")
    reason = (reason or "").strip() or None
    if decision == "changes_requested" and not reason:
        raise LibraryRefused("invalid", "Say which changes are needed.")
    name, title = _authenticate_sme(conn, actor, persona_id, password)
    current = ensure_version(conn, pack_id)
    if version_no != current["version_no"]:
        raise SignatureRefused("not_in_force", f"Version {version_no} is no longer the current version "
                                              f"({current['version_no']}). Review the current version.")
    chosen = sorted(set(regions or []))
    if not chosen or any(r not in current["regions"] for r in chosen):
        raise LibraryRefused("invalid", "Choose the regions you decide for.")
    named = ", ".join(REGION_NAMES.get(r, r) for r in chosen)
    meaning = MEANINGS[decision].format(regions=named)
    recorded = append_event(conn, actor, "pack_decision",
                            {"pack": pack_id, "version": version_no, "sha256": current["sha256"], "regions": chosen,
                             "decision": decision, "meaning": meaning, "reason": reason,
                             "signer": {"id": persona_id, "name": name, "title": title},
                             "signed_at": datetime.now(UTC).isoformat(), "method": "password re-entered (scrypt)"})
    for r in chosen:
        conn.execute("INSERT INTO pack_decisions (pack_id, version_no, region, decision, signer, signer_name, meaning, "
                     "reason, audit_seq) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
                     (pack_id, version_no, r, decision, persona_id, name, meaning, reason, recorded["seq"]))
    return {"pack": pack_id, "version": version_no, "regions": chosen, "decision": decision,
            "signature": f"{name} ({title}), {meaning}", "receipt": {"audit_seq": recorded["seq"], "audit_hash": recorded["hash"]}}


# --- stage 2: comparing versions (VER-02), documents to update (VER-05), feedback against changes (FB-05)

GROUPS = {"wording": "Wording and sections", "section": "Wording and sections", "question": "Questions",
          "rule": "Rules", "step": "Procedure", "procedure": "Procedure", "requirement": "Requirements and sources",
          "source": "Requirements and sources", "definition": "Definitions and acronyms",
          "acronym": "Definitions and acronyms", "role": "Roles", "pack": "The pack as a whole"}
GROUP_ORDER = list(dict.fromkeys(GROUPS.values()))


def _snapshot(conn: psycopg.Connection, pack_id: str, version_no: int) -> dict[tuple[str, str], dict]:
    row = conn.execute("SELECT snapshot FROM pack_versions WHERE pack_id = %s AND version_no = %s",
                       (pack_id, version_no)).fetchone()
    if row is None:
        raise LibraryRefused("unknown", f"Version {version_no} of this pack is not in the library.", 404)
    return {(i["kind"], i["id"]): i for i in row[0]["items"]}


def _flatten(value, prefix: str = "") -> dict[str, str]:
    """Every leaf of a value as path -> text, so two versions of an item compare field by field."""
    out: dict[str, str] = {}
    if isinstance(value, dict):
        for k in sorted(value):
            out |= _flatten(value[k], f"{prefix}.{k}" if prefix else str(k))
    elif isinstance(value, list) and value and all(isinstance(v, (dict, list)) for v in value):
        for i, v in enumerate(value):
            out |= _flatten(v, f"{prefix}[{i + 1}]")
    else:
        out[prefix or "value"] = _text(", ".join(map(str, value)) if isinstance(value, list) else value)
    return out


def _word_diff(before: str, after: str) -> list[dict]:
    """Word-level differences: kept, removed and added runs of words."""
    import difflib
    a, b = before.split(), after.split()
    out = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(a=a, b=b, autojunk=False).get_opcodes():
        if op == "equal":
            out.append({"op": "same", "text": " ".join(a[i1:i2])})
        if op in ("delete", "replace"):
            out.append({"op": "removed", "text": " ".join(a[i1:i2])})
        if op in ("insert", "replace"):
            out.append({"op": "added", "text": " ".join(b[j1:j2])})
    return out


def _applies(regions: list[str] | None, wanted: list[str] | None) -> bool:
    return wanted is None or regions is None or ALL in wanted or bool(set(regions) & set(wanted))


def changes_between(conn: psycopg.Connection, pack_id: str, from_v: int, to_v: int,
                    regions: list[str] | None = None) -> list[dict]:
    """What changed from one version to another, item by item; only items that apply to `regions` when given."""
    before, after = _snapshot(conn, pack_id, from_v), _snapshot(conn, pack_id, to_v)
    out = []
    for key in sorted(set(before) | set(after), key=lambda k: (GROUP_ORDER.index(GROUPS.get(k[0], "The pack as a whole")), k)):
        a, b = before.get(key), after.get(key)
        if a and b and a["content"] == b["content"] and a["regions"] == b["regions"]:
            continue
        item = b or a
        item_regions = None if (a and a["regions"] is None) or (b and b["regions"] is None) else \
            sorted(set((a or {}).get("regions") or []) | set((b or {}).get("regions") or []))
        if not _applies(item_regions, regions):
            continue
        fields = []
        if a and b:
            fa, fb = _flatten(a["content"]), _flatten(b["content"])
            for path in sorted(set(fa) | set(fb)):
                if fa.get(path) != fb.get(path):
                    fields.append({"field": path, "before": fa.get(path), "after": fb.get(path),
                                   "diff": _word_diff(fa.get(path) or "", fb.get(path) or "")})
            if a["regions"] != b["regions"]:
                fields.append({"field": "regions", "before": ", ".join(a["regions"] or ["all"]),
                               "after": ", ".join(b["regions"] or ["all"]), "diff": []})
        out.append({"kind": key[0], "id": key[1], "group": GROUPS.get(key[0], "The pack as a whole"),
                    "label": _text(item["label"]), "regions": item_regions,
                    "change": "added" if not a else "removed" if not b else "changed",
                    "text": None if (a and b) else _text(" ".join(_flatten(item["content"]).values()))[:600],
                    "fields": fields})
    return out


def compare(conn: psycopg.Connection, persona_id: str, pack_id: str, from_v: int, to_v: int) -> dict:
    _staff(conn, persona_id)
    ensure_version(conn, pack_id)
    versions = {v["version_no"]: v for v in _versions(conn, pack_id)}
    if from_v not in versions or to_v not in versions or from_v == to_v:
        raise LibraryRefused("invalid", "Choose two different versions of this pack.")
    changes = changes_between(conn, pack_id, from_v, to_v)
    a, b = versions[from_v], versions[to_v]
    return {"pack": pack_id, "from": from_v, "to": to_v, "changes": changes,
            "regions_changed": sorted(r for r in b["regions"] if a["region_prints"].get(r) != b["region_prints"].get(r)),
            "counts": {g: sum(c["group"] == g for c in changes) for g in GROUP_ORDER if any(c["group"] == g for c in changes)}}


def _pack_of(payload: dict) -> str:
    return f"{'sop' if payload.get('kind') == 'sop' else 'tpl'}.{payload['template']['id']}"


def draft_regions(payload: dict) -> list[str]:
    """The regions of the client a draft was made for (every region for a template without any)."""
    if payload.get("kind") != "sop":
        return [ALL]
    regions = (payload.get("approval") or {}).get("regions") or \
        ((payload.get("answers") or {}).get("markets") or {}).get("value") or []
    return sorted(regions) or [ALL]


def _approved_for(conn: psycopg.Connection, pack_id: str, version: dict, regions: list[str]) -> bool:
    wanted = [r for r in regions if r in version["regions"]] or version["regions"]
    held = _status(conn, pack_id, version["version_no"], version["regions"])
    return all(held.get(r, {}).get("decision") == "approved" for r in wanted)


def update_for(conn: psycopg.Connection, payload: dict, with_changes: bool = False,
               cache: dict | None = None) -> dict | None:
    """VER-05: whether a draft was built from an earlier pack version than one now approved for its
    client's regions, and (on request) the changes that apply to those regions."""
    pack_id = _pack_of(payload)
    cache = cache if cache is not None else {}
    if pack_id not in cache:   # read only: versions are registered when the library is opened
        cache[pack_id] = _versions(conn, pack_id)
    versions = cache[pack_id]
    regions = draft_regions(payload)
    built = next((v for v in versions if v["sha256"] == payload["template"]["sha256"]), None)
    newer = [v for v in versions if built is None or v["version_no"] > built["version_no"]]
    target = next((v for v in reversed(newer) if _approved_for(conn, pack_id, v, regions)), None)
    if target is None or (built is not None and target["version_no"] <= built["version_no"]):
        return None
    out = {"pack": pack_id, "from_version": built["version_no"] if built else None, "to_version": target["version_no"],
           "regions": regions}
    if built is None:
        out["note"] = ("This document was built from a pack state older than the library. Generate it again from "
                       f"version {target['version_no']} to take up every change.")
        out["count"] = None
        return out
    changes = changes_between(conn, pack_id, built["version_no"], target["version_no"], regions)
    out["count"] = len(changes)
    if not changes:
        return None   # nothing that applies to this client's regions changed
    if with_changes:
        out["changes"] = changes
    return out


def documents_to_update(conn: psycopg.Connection, persona_id: str, pack_id: str) -> list[dict]:
    """Drafts and issued documents built from an earlier version of this pack that now need an update."""
    viewer = _staff(conn, persona_id)
    from app.drafting import DRAFTS_SQL, _visible, client_name
    from app.drafting import _status as draft_status
    out, cache = [], {}
    for seq, at, _, _, _, payload, _, _, review in conn.execute(DRAFTS_SQL + " ORDER BY a.seq DESC").fetchall():
        if _pack_of(payload) != pack_id or not _visible(viewer, payload):
            continue
        update = update_for(conn, payload, cache=cache)
        if update:
            out.append({"seq": seq, "number": payload["number"], "client_name": client_name(payload["client"], payload),
                        "status": draft_status(review), "recorded_at": at.isoformat()} | update)
    return out


def item_changes_since(conn: psycopg.Connection, pack_id: str, feedback_items: list[dict]) -> dict[int, int]:
    """FB-05: for each feedback item, the first later version in which its item changed."""
    versions = [v["version_no"] for v in _versions(conn, pack_id)]
    snaps: dict[int, dict] = {}
    out = {}
    for f in feedback_items:
        if f["item_kind"] == "pack":
            continue
        key = (f["item_kind"], f["item_id"])
        for v in versions:
            if v <= f["version"]:
                continue
            for n in (f["version"], v):
                if n not in snaps:
                    snaps[n] = _snapshot(conn, pack_id, n)
            if (snaps[f["version"]].get(key) or {}).get("content") != (snaps[v].get(key) or {}).get("content"):
                out[f["id"]] = v
                break
    return out
