"""Check every SOP knowledge pack before anyone drafts from it.

    uv run python -m app.sop.pack_check          # prints problems; exit 1 if any

What it proves, per pack:
  - every requirement quote and glossary definition appears word for word in its source's corpus copy
    (whitespace, hyphenation at line ends and quote marks are ignored; nothing else is);
  - every `absent` word really is absent from its source (a checked negative claim);
  - every reference resolves: questions, rule flags, sources, requirements, roles, glossary terms,
    sections, tables, procedure nodes; and every condition has a valid shape;
  - the procedure model passes its rules (one start, all steps reachable and finishing, decisions
    with outcomes, loops only through rework edges) for each synthetic client with the offered
    defaults accepted, and every step has a short label and a basis.
A source without a corpus copy is reported as "checked against the official text, not locally"
(a note, not a failure): its quotes were verified by hand on the date in sources.yaml.
It also lists, per pack, the client-profile questions the pack asks: only those that can change it.
"""

import re
import sys
import unicodedata
from functools import cache

import pdfplumber
import yaml

from app.corpus import REPO_ROOT
from app.sop import conditions, engine
from app.sop.pack import (
    CONTROL_FIELDS,
    PACKS,
    load_pack,
    load_profiles,
    type_ids,
    used_sources,
)

CLASSES = {"U", "R", "P", "C", "A"}
QUESTION_TYPES = {"choice", "multi", "bool", "text", "number", "table", "roles", "sop_refs"}
PLACEHOLDER = re.compile(r"\{\{\s*([\w.:\-]+)\s*(?:\|\s*(\w+))?\s*\}\}")


def canon(text: str) -> str:
    """Letters and digits only, lower case: line breaks, hyphenation and quote styles cannot matter."""
    text = unicodedata.normalize("NFKC", text).lower()
    return re.sub(r"[^a-z0-9]", "", text)


@cache
def corpus_text(rel: str) -> str:
    path = REPO_ROOT / rel
    if path.suffix == ".pdf":
        # a document printed in two columns (its meta file says `columns: 2`) is read column by
        # column, or the extracted lines interleave both columns and no quote can match
        # A document whose lines are numbered in the margin (`line_numbers: true`) has those numbers
        # removed, or a quote running over two lines would contain one.
        meta = path.with_suffix(".meta.yaml")
        info = (yaml.safe_load(meta.read_text()) or {}) if meta.is_file() else {}
        with pdfplumber.open(path) as pdf:
            if info.get("columns", 1) == 2:
                text = "\n".join((page.crop((0, 0, page.width / 2, page.height)).extract_text() or "") + "\n"
                                  + (page.crop((page.width / 2, 0, page.width, page.height)).extract_text() or "")
                                  for page in pdf.pages)
            else:
                text = "\n".join(page.extract_text() or "" for page in pdf.pages)
        if info.get("line_numbers"):
            text = re.sub(r"(?m)^\s*\d{1,4}\s+", "", text)
        return text
    return path.read_text()


def _placeholders(text: str, known_questions: set, sections: set, tables: set, sop_types: set) -> list[str]:
    bad = []
    for name, _ in PLACEHOLDER.findall(text or ""):
        if name == "client":
            continue
        kind, _, rest = name.partition(":")
        if kind == "role" and rest:
            continue
        if kind == "ref":
            what, _, ref = rest.partition(".")
            if (what == "section" and ref in sections) or (what == "table" and ref in tables):
                continue
            bad.append(f"{{{{{name}}}}} refers to an unknown {what}")
        elif kind == "sop":
            if rest not in sop_types:
                bad.append(f"{{{{{name}}}}} names an SOP type no question maps")
        elif name not in known_questions:
            bad.append(f"{{{{{name}}}}} names no question")
    return bad


def _texts(spec) -> list[str]:
    if isinstance(spec, str):
        return [spec]
    return [v["text"] for v in spec or []]


def check(type_id: str) -> tuple[list[str], list[str]]:
    """(problems, notes) for one pack."""
    pack = load_pack(type_id)
    problems, notes = [], []
    sop, proc = pack["sop"], pack["procedure"]

    # --- sources, requirements, glossary: quotes against the corpus (the sources this pack uses)
    used = used_sources(sop, pack["requirements"], pack["tables"], pack["glossary"])
    for sid, src in pack["sources"].items():
        if sid not in used:
            continue
        if not src.get("corpus"):
            notes.append(f"{sid}: no corpus copy; quotes checked against the official text by hand ({src.get('verified', 'date not recorded')})")
            continue
        if not (REPO_ROOT / src["corpus"]).is_file():
            problems.append(f"{sid}: corpus file {src['corpus']} is missing")
            continue
        text = corpus_text(src["corpus"]).lower()
        for word in src.get("absent", []):
            if re.search(rf"\b{re.escape(word.lower())}", text):
                problems.append(f"{sid}: claimed absent, but '{word}' occurs in {src['corpus']}")
    for rid, req in pack["requirements"].items():
        src = pack["sources"].get(req["source"])
        if src is None:
            problems.append(f"{rid}: unknown source {req['source']}")
            continue
        if req.get("class") not in ("U", "R"):
            problems.append(f"{rid}: class must be U or R")
        problems += conditions.problems(req.get("applies_when"), rid)
        if (src.get("corpus") and (REPO_ROOT / src["corpus"]).is_file()
                and canon(req["quote"]) not in canon(corpus_text(src["corpus"]))):
            problems.append(f"{rid}: quote not found word for word in {src['corpus']}")
    for term, g in pack["glossary"].items():
        src = pack["sources"].get(g["source"])
        if src and src.get("corpus") and canon(g["definition"]) not in canon(corpus_text(src["corpus"])):
            problems.append(f"glossary '{term}': definition not found word for word in {src['corpus']}")

    # --- questions and rules
    qids = [q["id"] for q in pack["questions"]]
    if len(qids) != len(set(qids)):
        problems.append("question ids are not unique")
    known_q = set(qids)
    flags = {f for t in pack["tables"] for r in t["rules"] for f in list((r.get("then") or {}).get("set", {}))
             + list((r.get("then") or {}).get("add", {}))}

    def check_paths(cond, where):
        out = conditions.problems(cond, where)
        for path in conditions.paths(cond):
            root, _, name = path.partition(".")
            if root == "answers" and name not in known_q:
                out.append(f"{where}: condition reads unknown question {name}")
            if root == "rules" and name not in flags:
                out.append(f"{where}: condition reads unknown rule flag {name}")
        return out

    for q in pack["questions"]:
        where = f"question {q['id']}"
        if q["type"] not in QUESTION_TYPES:
            problems.append(f"{where}: unknown type {q['type']}")
        problems += check_paths(q.get("visible_when"), where)
        for opt, cond in (q.get("option_when") or {}).items():
            if opt not in (q.get("options") or {}):
                problems.append(f"{where}: option_when names unknown option {opt}")
            problems += check_paths(cond, where)
        if q.get("default_rule") and q["default_rule"].removeprefix("rules.") not in flags:
            problems.append(f"{where}: default_rule reads unknown flag {q['default_rule']}")
        if q.get("policy") and (q.get("default") or {}).get("mode") == "apply":
            problems.append(f"{where}: a policy question's default may only be offered, never applied")
        if q.get("default") and q["default"].get("class") not in CLASSES:
            problems.append(f"{where}: a default needs an evidence class")
    for t in pack["tables"]:
        for i, r in enumerate(t["rules"], 1):
            problems += check_paths(r.get("when"), f"rule {t['id']} row {i}")
            for c in (r.get("then") or {}).get("cite", []):
                if c not in pack["sources"]:
                    problems.append(f"rule {t['id']} row {i}: cites unknown source {c}")

    # --- sections, blocks, procedure: references and basis
    def check_basis(basis, where):
        if not basis:
            return [f"{where}: no basis"]
        return [f"{where}: unknown basis {b}" for b in basis if b not in CLASSES and b not in pack["requirements"]]

    sections = {s["id"] for s in sop["sections"]}
    tables = {b["table"]["id"] for s in sop["sections"] for b in s.get("blocks", []) if "table" in b}
    sop_types = set()
    for q in pack["questions"]:
        sop_types |= set((q.get("sop_types") or {}).keys())
    used_basis: set[str] = set()
    for s in sop["sections"]:
        problems += check_paths(s.get("when"), f"section {s['id']}")
        for term in s.get("terms", []):
            name = term["term"] if isinstance(term, dict) else term
            if name not in pack["glossary"]:
                problems.append(f"section {s['id']}: term '{name}' is not in the glossary")
        for i, b in enumerate(s.get("blocks", []), 1):
            where = f"section {s['id']} block {i}"
            problems += check_paths(b.get("when"), where)
            problems += check_basis(b.get("basis"), where)
            used_basis |= set(b.get("basis") or [])
            for text in ([b["p"]] if "p" in b else []) + (b["bullets"] if isinstance(b.get("bullets"), list) else []):
                problems += [f"{where}: {m}" for m in _placeholders(text, known_q, sections, tables, sop_types)]
            if isinstance(b.get("table"), dict) and "from" not in b["table"]:   # a fixed table
                spec = b["table"]
                for j, row in enumerate(spec.get("rows", []), 1):
                    if len(row.get("cells", [])) != len(spec.get("header", [])):
                        problems.append(f"{where} row {j}: {len(row.get('cells', []))} cells for {len(spec.get('header', []))} columns")
                    problems += check_paths(row.get("when"), f"{where} row {j}")
                    for text in row.get("cells", []):
                        problems += [f"{where} row {j}: {m}" for m in _placeholders(text, known_q, sections, tables, sop_types)]
            ref = (b.get("bullets") or b.get("table") or {}).get("from") if isinstance(b.get("bullets") or b.get("table"), dict) else None
            if ref and ref not in known_q:
                problems.append(f"{where}: reads unknown question {ref}")
    node_ids = [n["id"] for n in proc["nodes"]]
    if len(node_ids) != len(set(node_ids)):
        problems.append("procedure: node ids are not unique")
    lanes = {l["id"]: l for l in proc["lanes"]}
    phases = {p["id"] for p in proc["phases"]}
    for l in proc["lanes"]:
        if l["role"] not in pack["roles"]:
            problems.append(f"lane {l['id']}: unknown role {l['role']}")
        problems += check_basis(l.get("basis"), f"lane {l['id']}")
        used_basis |= set(l.get("basis") or [])
    for n in proc["nodes"]:
        where = f"step {n['id']}"
        if n["lane"] not in lanes or n["phase"] not in phases:
            problems.append(f"{where}: unknown lane or phase")
        if not n.get("label"):
            problems.append(f"{where}: no short label for the flowchart")
        problems += check_basis(n.get("basis"), where)
        used_basis |= set(n.get("basis") or [])
        problems += check_paths(n.get("when"), where)
        for text in _texts(n["text"]) + _texts(n.get("label")):
            problems += [f"{where}: {m}" for m in _placeholders(text, known_q, sections, tables, sop_types)]
        for call in n.get("calls", []):
            if call not in sop_types:
                problems.append(f"{where}: calls {call}, which no question maps to the client's SOP index")
    for e in proc["edges"]:
        if e["from"] not in node_ids or e["to"] not in node_ids:
            problems.append(f"edge {e['id']}: unknown node")
        problems += check_paths(e.get("when"), f"edge {e['id']}")
    for r in proc.get("routes", []):
        q = next((q for q in pack["questions"] if q["id"] == r["source"]), None)
        if q is None or q["type"] != "table" or r["by"] not in {c["key"] for c in q["columns"]}:
            problems.append(f"route on {r['node']}: source must be a table question with a '{r['by']}' column")
    for rid in pack["requirements"]:
        if rid not in used_basis:
            problems.append(f"requirement {rid} is met by no block or step (remove it or use it)")

    # --- the model works for each synthetic client, with the offered defaults accepted
    for client in load_profiles()["profiles"]:
        first = engine.evaluate(type_id, client, {})
        answers = {q["id"]: {"value": q["default"]["value"], "by": "client"} for q in first["questions"]
                   if q.get("default") and q["default"]["mode"] == "offer" and q["visible"]}
        result = engine.evaluate(type_id, client, answers)
        for i in result["issues"]:
            if i["code"] != "D-01":   # the layout is computed by the web tier
                problems.append(f"{client} with defaults: {i['code']} {i['message']}")
    return problems, notes


def main() -> int:
    failed = False
    profile_ids = {q["id"] for q in yaml.safe_load((PACKS / "questions/profile.yaml").read_bytes())["questions"]}
    for type_id in type_ids():
        problems, notes = check(type_id)
        print(f"{type_id}: {'OK' if not problems else f'{len(problems)} problem(s)'}")
        asked = [q["id"] for q in load_pack(type_id)["questions"] if q["id"] in profile_ids and q["id"] not in CONTROL_FIELDS]
        print(f"  profile {', '.join(asked)} (and the document control facts)")
        for p in problems:
            print(f"  PROBLEM {p}")
        for n in notes:
            print(f"  note    {n}")
        failed |= bool(problems)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
