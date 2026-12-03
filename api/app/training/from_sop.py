"""A training deck for a client's SOP draft.

Input: the result of `app.sop.engine.evaluate` (the draft the client has answered) and, when the flowchart
has been laid out, its layout. Output: a deck dict for `deck.build`. Nothing is written that the SOP does not say:
the purpose, scope, terms, general requirements, steps, roles and records are the draft's own text, the rules
shown are the requirements the draft meets (verbatim quotes), and the quiz is made from the draft's own steps,
roles, records and sources. The same draft always gives the same deck, quiz included.
"""

import hashlib
import random
import re

from app.sop import diagram as dg
from app.training import sources as src

SENTENCE = re.compile(r"(?<=[.;:])\s+(?=[A-Z“(])")
MAX_QUOTE = 330
MAX_RULES = 6
MAX_QUESTIONS = 8
SKIP_GENERAL = {"responsibilities", "records", "references", "definitions", "acronyms"}


def plain(x) -> str:
    """Text of a segment list, a plain string or a list of either."""
    if x is None:
        return ""
    if isinstance(x, list) and x and all(isinstance(i, str) for i in x):
        return " ".join(x)
    if isinstance(x, str):
        return x
    if isinstance(x, dict):
        return x.get("text", "")
    return "".join(plain(i) for i in x)


def _bullets(text: str) -> list[str]:
    parts = [p.strip() for p in SENTENCE.split(" ".join(text.split())) if p.strip()]
    return parts or [text]


def _short(text: str, n: int = 170) -> str:
    text = " ".join(text.split())
    if len(text) <= n:
        return text
    first = SENTENCE.split(text)[0]
    return first if len(first) <= n else text[: n - 1].rsplit(" ", 1)[0] + "…"


def _walk(preview: list[dict]) -> dict:
    """Group the draft's blocks by section."""
    out = {"purpose": [], "scope": [], "general": [], "terms": [], "roles": [], "records": [], "refs": [], "related": [],
           "phases": [], "diagram": None}
    h2 = h3 = None
    for b in preview:
        k = b["kind"]
        if k == "h2":
            h2, h3 = b.get("section"), None
        elif k == "h3":
            h3 = b
            if h2 == "procedure":
                out["phases"].append({"title": re.sub(r"^\d+(\.\d+)*\.?\s*", "", b["text"]), "steps": []})
            elif h2 == "general":
                out["general"].append({"id": b.get("section"), "title": re.sub(r"^\d+(\.\d+)*\.?\s*", "", b["text"]), "blocks": []})
        elif k == "terms":
            out["terms"] += b["items"]
        elif k == "refs":
            out["refs"] += b["items"]
        elif k == "related":
            out["related"] += b["items"]
        elif k == "roles":
            out["roles"] += b["items"]
        elif k == "records":
            out["records"] += b["items"]
        elif k == "diagram":
            out["diagram"] = b
        elif k == "steps" and out["phases"]:
            out["phases"][-1]["steps"] += b["items"]
        elif k in ("p", "bullets", "table"):
            if h2 in ("purpose", "scope"):
                out[h2].append(b)
            elif h2 == "general" and out["general"] and h3 is not None:
                out["general"][-1]["blocks"].append(b)
    return out


def _cites(basis: list[str], reqs: dict) -> str:
    seen = []
    for rid in basis or []:
        r = reqs.get(rid)
        if r:
            c = src.cite(r["source"], r["locator"])
            if c not in seen:
                seen.append(c)
    return "; ".join(seen)


def _where(met_by: list[str]) -> str:
    places = []
    for m in met_by:
        m = re.sub(r"^section\s+", "", m)
        if m not in places:
            places.append(m)
    return "Where this SOP meets it: " + ", ".join(places[:6]) + " (section and step numbers)"


def _rank_rules(result: dict) -> list[dict]:
    """The requirements this draft meets that are worth showing: most used first, one quote per source first."""
    rows = [c for c in result["coverage"] if c["applies"] and c["met_by"] and 40 <= len(c["quote"]) <= MAX_QUOTE]
    rows.sort(key=lambda c: (-len(c["met_by"]), c["class"] != "U", c["id"]))
    chosen, used = [], set()
    for c in rows:
        if c["source"] not in used:
            chosen.append(c)
            used.add(c["source"])
    for c in rows:
        if c not in chosen:
            chosen.append(c)
    return chosen[:MAX_RULES]


def _quiz(result: dict, walked: dict, rules: list[dict], rng: random.Random) -> list[dict]:
    qs: list[dict] = []
    steps = [(p["title"], s) for p in walked["phases"] for s in p["steps"]
             if s["kind"] in ("task", "decision", "subprocess") and "[" not in plain(s["segments"])]
    roles = sorted({s["role"] for _, s in steps})
    if len(roles) >= 3 and steps:
        for _, s in rng.sample(steps, min(3, len(steps))):
            wrong = rng.sample([r for r in roles if r != s["role"]], min(3, len(roles) - 1))
            opts = [s["role"]] + wrong
            rng.shuffle(opts)
            qs.append({"q": f"Who carries out this step? “{_short(plain(s['segments']), 150)}”", "options": opts,
                       "answer": opts.index(s["role"]),
                       "why": f"Step {s['step']} is done by the {s['role']}."})
    records = [r for r in walked["records"] if r["steps"]]
    if len(records) >= 3:
        for r in rng.sample(records, min(2, len(records))):
            step = r["steps"][0]
            wrong = rng.sample([x["record"] for x in records if x["record"] != r["record"]], min(3, len(records) - 1))
            opts = [r["record"]] + wrong
            rng.shuffle(opts)
            owner = next((s for _, s in steps if s["step"] == step), None)
            what = _short(plain(owner["segments"]), 130) if owner else f"step {step}"
            qs.append({"q": f"Which record is made at step {step}? “{what}”", "options": opts, "answer": opts.index(r["record"]),
                       "why": f"The {r['record'].lower()} is made at step {step}."})
    # what comes next: from the procedure model's own sequence edges
    inst = result["_instance"]
    by_id = {n["id"]: n for n in inst["nodes"]}
    tasks = [n for n in inst["nodes"] if n["kind"] in ("task", "subprocess") and n.get("step")]
    labels = sorted({n["label"] for n in inst["nodes"] if n["kind"] in ("task", "subprocess", "decision") and n.get("step")})
    pairs = []
    for n in tasks:
        outs = [e for e in inst["edges"] if e["from"] == n["id"] and e.get("kind") == "sequence"]
        if len(outs) == 1 and by_id[outs[0]["to"]]["kind"] in ("task", "subprocess") and by_id[outs[0]["to"]].get("step"):
            pairs.append((n, by_id[outs[0]["to"]]))
    if len(labels) >= 4:
        for n, nxt in rng.sample(pairs, min(3, len(pairs))):
            pool = [x for x in labels if x not in (n["label"], nxt["label"])]
            if len(pool) < 2:
                continue
            opts = [nxt["label"]] + rng.sample(pool, min(3, len(pool)))
            rng.shuffle(opts)
            qs.append({"q": f"After step {n['step']}, “{n['label']}”, what is the next step?", "options": opts,
                       "answer": opts.index(nxt["label"]), "why": f"Step {n['step']} is followed by step {nxt['step']}, “{nxt['label']}”."})
    cites = {}
    for c in rules:
        cites.setdefault(src.cite(c["source"], c["locator"]), c)
    if len(cites) >= 3:
        for cite, c in rng.sample(sorted(cites.items()), min(2, len(cites))):
            wrong = rng.sample([k for k in cites if k != cite], min(3, len(cites) - 1))
            opts = [cite] + wrong
            rng.shuffle(opts)
            qs.append({"q": f"Which document says this? “{c['quote']}”", "options": opts, "answer": opts.index(cite),
                       "why": f"It is {cite}."})
    # what a term means: the wrong answers are real definitions of other terms in the shared glossary
    glossary = src.glossary()
    for t in rng.sample(walked["terms"], min(2, len(walked["terms"]))):
        pool = sorted({g["definition"] for g in glossary if g["term"] != t["term"] and g["definition"] != t["definition"]
                       and len(g["definition"]) <= 220})
        if len(t["definition"]) > 220 or len(pool) < 3:
            continue
        opts = [t["definition"]] + rng.sample(pool, 3)
        rng.shuffle(opts)
        qs.append({"q": f"In this procedure, what does “{t['term']}” mean?", "options": opts, "answer": opts.index(t["definition"]),
                   "why": f"{t['term']}: {t['definition']} ({t['source']})"})
    rng.shuffle(qs)
    return qs[:MAX_QUESTIONS]


def deck_for(result: dict, *, layout: dict | None = None, presenter: str = "PQP") -> dict:
    """A deck dict from an evaluated SOP draft."""
    pack, client = result["pack"], result["client_name"]
    title = pack["title"] if "title" in pack else result["procedure"]["title"]
    walked = _walk(result["preview"])
    reqs = {c["id"]: c for c in result["coverage"]}
    seed = hashlib.sha256(f"{result['client']}|{pack['id']}|{pack.get('sha256', '')}".encode()).hexdigest()
    rng = random.Random(seed)
    nodes = {n["step"]: n for n in result["_instance"]["nodes"] if n.get("step")}
    n_steps = sum(len(p["steps"]) for p in walked["phases"])
    approved = result["approval"]["approved"]
    notice = "" if approved else pack.get("notice", "")
    slides: list[dict] = []
    walked_rules = _rank_rules(result)
    quiz = _quiz(result, walked, walked_rules, rng)

    slides.append({"kind": "title", "title": f"Training: {title}", "subtitle": f"{client}: how we carry out this procedure",
                   "meta": [f"Based on the draft SOP “{title}” ({pack['id']}, knowledge pack v{pack['version']})",
                            f"Roles trained: {', '.join(r['title'] for r in walked['roles'])}" if walked["roles"] else ""],
                   "stamp": None if approved else "DRAFT · PENDING REVIEW",
                   "notes": "Welcome the group, say why this procedure matters to them and how long the session takes. "
                            "Tell them there is a short quiz at the end and that attendance is recorded."})
    agenda = ["Why we have this procedure", "Who does what"]
    if walked["general"]:
        agenda.append("The rules we follow")
    agenda += ["The procedure, step by step", "Records we keep", "The requirements behind it"]
    agenda.append("Check your understanding" if quiz else "Questions and discussion")
    slides.append({"kind": "agenda", "items": agenda,
                   "notes": "Explain the order. Each part ends with a chance for questions."})

    # purpose and scope
    purpose = [t for b in walked["purpose"] if b["kind"] == "p" for t in _bullets(plain(b["segments"]))]
    scope: list = []
    for b in walked["scope"]:
        if b["kind"] == "p":
            scope += _bullets(plain(b["segments"]))
        elif b["kind"] == "bullets":
            scope += [{"text": plain(i), "level": 1} for i in b["items"]]
    slides.append({"kind": "part", "title": "Why we have this procedure"})
    slides.append({"kind": "bullets", "title": "Purpose and scope", "bullets": [{"text": t} for t in purpose] + [{"text": t} for t in scope[:12]],
                   "notes": "Ask who in the room is covered by the scope. Point out what is outside it."})
    if walked["terms"]:
        slides.append({"kind": "table", "title": "Words we use", "header": ["Term", "What it means"],
                       "rows": [[t["term"], t["definition"]] for t in walked["terms"]], "widths": [0.25, 0.75],
                       "notes": "Check the group uses these words the same way. Definitions come from the sources named in the SOP."})

    # roles
    slides.append({"kind": "part", "title": "Who does what"})
    if walked["roles"]:
        slides.append({"kind": "table", "title": "Roles and what each one does", "header": ["Role", "What they do"],
                       "rows": [[r["title"], _short(plain(r["duties"]), 260)] for r in walked["roles"]], "widths": [0.27, 0.73],
                       "notes": "Ask each person which role they hold. Where one person holds two roles, say which steps apply to each."})

    # the rules we follow (general requirements)
    if walked["general"]:
        slides.append({"kind": "part", "title": "The rules we follow"})
    rules_list, tables = [], []
    for g in walked["general"]:
        if g["id"] in SKIP_GENERAL or not g["blocks"]:
            continue
        part_items = []
        for b in g["blocks"]:
            if b["kind"] == "p":
                part_items += [{"text": t} for t in _bullets(plain(b["segments"]))]
            elif b["kind"] == "bullets":
                part_items += [{"text": plain(i), "level": 1} for i in b["items"]]
            elif b["kind"] == "table":
                tables.append((g, b))
        if part_items:
            rules_list += [{"text": g["title"], "head": True}] + part_items
    if rules_list:
        slides.append({"kind": "bullets", "title": "The rules we follow", "bullets": rules_list,
                       "notes": "Go through each heading and ask for an example from the group's own work."})
    for g, t in tables:
        slides.append({"kind": "table", "title": t.get("caption") or g["title"], "header": t["header"], "rows": t["rows"],
                       "notes": "Walk across one row as an example, then ask the group to place a recent case in the table."})

    # the procedure
    slides.append({"kind": "part", "title": "The procedure, step by step"})
    result_png = None
    if layout is not None and result["layout_ok"] or layout is not None:
        try:
            drawing = dg.draw(result["_instance"], layout, "")
            result_png = dg.to_png(drawing, scale=1.5)
        except Exception:   # a layout that does not fit the model: leave the picture out rather than fail the deck
            result_png = None
    if result_png:
        slides.append({"kind": "flow", "title": "The procedure at a glance", "png": result_png,
                       "alt": f"Swimlane flowchart of {title}: each lane is a role and the numbers match the steps that follow.",
                       "caption": "Each lane is a role. The step numbers match the slides that follow.",
                       "notes": "Trace one case from start to end with your finger. Ask where the decisions are."})
    for p in walked["phases"]:
        if not p["steps"]:
            continue
        items = []
        for s in p["steps"]:
            then = plain(s.get("then"))
            items.append({"n": s["step"], "text": plain(s["segments"]), "role": s["role"], "then": then})
        basis = sorted({b for s in p["steps"] for b in (nodes.get(s["step"], {}).get("basis") or [])})
        slides.append({"kind": "steps", "title": p["title"], "steps": items,
                       "notes": "Take the steps in order. For each, ask who does it and what record is made. "
                                + (f"Requirements behind these steps: {_cites(basis, reqs)}." if _cites(basis, reqs) else "")})

    # records
    slides.append({"kind": "part", "title": "Records we keep"})
    if walked["records"]:
        slides.append({"kind": "table", "title": "Records this procedure creates", "header": ["Record", "Made at step"],
                       "rows": [[r["record"], ", ".join(r["steps"]) or "Throughout"] for r in walked["records"]], "widths": [0.7, 0.3],
                       "notes": "Ask where each record is kept and who can find it. Retention periods are in the SOP."})

    # the requirements behind it
    rules = walked_rules
    if rules:
        slides.append({"kind": "part", "title": "The requirements behind it"})
    for c in rules:   # the pack's own extract: the same id can carry a different extract in another pack
        slides.append({"kind": "rule", "title": src.cite(c["source"], c["locator"]), "quote": c["quote"],
                       "cite": f"{c['source_title']}, {c['locator']}",
                       "means": [_where(c["met_by"])] if c["met_by"] else [],
                       "notes": "Read the quotation aloud, then say where in the procedure it shows up."})

    # related documents
    rel = [[i["title"], i["doc"]["text"]] for i in walked["related"]]
    if rel:
        slides.append({"kind": "table", "title": "Related procedures", "header": ["Topic", "Procedure"], "rows": rel, "widths": [0.45, 0.55],
                       "notes": "Where a procedure says “not yet written”, the client has no document for that topic yet."})

    # quiz
    if quiz:
        slides.append({"kind": "part", "title": "Check your understanding"})
    for i, q in enumerate(quiz, start=1):
        slides.append({"kind": "quiz", "n": i, "of": len(quiz), "q": q["q"], "options": q["options"],
                       "notes": f"Answer: {'ABCD'[q['answer']]}. {q['why']}"})
    if quiz:
        slides.append({"kind": "answers", "rows": [{"n": i, "letter": "ABCD"[q["answer"]], "why": q["why"]}
                                                 for i, q in enumerate(quiz, start=1)],
                       "notes": "Go through each answer and explain why the wrong options are wrong."})

    slides.append({"kind": "record", "title": "Training record", "rows": 10,
                   "lines": [["Course", f"{title}"], ["Client", client], ["Trainer", ""], ["Date", ""], ["Assessment", f"Pass mark: ____ of {len(quiz)} questions" if quiz else "Discussion only, no quiz for this procedure"]],
                   "notes": "Every attendee signs. File the signed record in the training system and update each person's training matrix."})
    cited = sorted({c["source"] for c in result["coverage"] if c["applies"] and c["met_by"]})
    src_rows = [(pack_src["title"], pack_src.get("version", "")) for sid in cited
                for pack_src in [src.sources()[sid]]]
    slides.append({"kind": "sources", "rows": src_rows,
                   "note": ("Quotations are copied word for word from these documents. " + (notice or "")).strip(),
                   "notes": "Point people to the SOP and these sources for the full text."})
    return {"title": f"Training: {title}", "subtitle": f"{client}", "presenter": presenter, "notice": notice,
            "footer": f"{client}  ·  Training: {title}" + ("  ·  Draft, pending review" if not approved else ""),
            "slides": [s for s in slides if s],
            "quiz": quiz}
