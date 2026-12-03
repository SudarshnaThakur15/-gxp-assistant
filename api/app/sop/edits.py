"""The client's own changes to an SOP's roles and steps, made by clicking on the flowchart (no AI).

A consultant may, for one SOP of one client:

  roles    add a role of the client's own (e.g. "QA2" when Quality Assurance is split between two people)
  assign   give an existing step to another role: the step keeps its approved wording
  steps    add a step in the client's own words after an existing step

Renaming a role of the pack is the `roles` question (the client's titles); renaming a role added here is
its title. Steps of the pack are never removed or reworded, and a Qualified Person's steps stay with the
Qualified Person (EU GMP Annex 16). The changes are applied to the procedure model, so the numbered
steps, the responsibilities table and the flowchart change together and cannot disagree. Every step
added here is marked as the client's wording, not the approved pack's, and listed for the QP reviewer.

The changes are one value, `procedure_edits`, recorded with the draft like any answer, and kept in the
client's profile for the next SOP of the same type.
"""

import re

from app.sop.questions import JUNK

KEY = "procedure_edits"
LABEL = "Changes to the procedure's roles and steps"
LOCKED_ROLES = {"R-QP"}   # certification and release stay with the Qualified Person
STEP_KINDS = ("task", "decision", "subprocess")
CLIENT_ROLE = "Added for the client"
CLIENT_DUTIES = "Carries out the steps listed."
LIMITS = {"roles": 10, "assign": 60, "steps": 20}
ROLE_ID = re.compile(r"^c-[a-z0-9-]{1,40}$")
STEP_ID = re.compile(r"^x-[a-z0-9-]{1,40}$")
REF = re.compile(r"^[A-Za-z0-9_.>:-]{1,80}$")


def _text(value, limit: int) -> str | None:
    if not isinstance(value, str):
        return None
    text = " ".join(value.split())
    return text if 0 < len(text) <= limit else None


def normalise(value) -> dict | None:
    """The stored form, or None if the value is not a well-formed set of changes. An empty set of
    changes is kept: it says "no changes", which overrides the client profile."""
    if not isinstance(value, dict) or set(value) - {"roles", "assign", "steps"}:
        return None
    roles, assign, steps = value.get("roles") or [], value.get("assign") or {}, value.get("steps") or []
    if not (isinstance(roles, list) and isinstance(assign, dict) and isinstance(steps, list)):
        return None
    if len(roles) > LIMITS["roles"] or len(assign) > LIMITS["assign"] or len(steps) > LIMITS["steps"]:
        return None
    out = {"roles": [], "assign": {}, "steps": []}
    for r in roles:
        if not isinstance(r, dict) or not ROLE_ID.match(str(r.get("id", ""))):
            return None
        title = _text(r.get("title"), 80)
        duties = _text(r.get("duties"), 300) if r.get("duties") not in (None, "") else None
        if title is None or (r.get("duties") not in (None, "") and duties is None):
            return None
        out["roles"].append({"id": r["id"], "title": title} | ({"duties": duties} if duties else {}))
    for node, lane in assign.items():
        if not (REF.match(str(node)) and isinstance(lane, str) and REF.match(lane)):
            return None
        out["assign"][str(node)] = lane
    for s in steps:
        if not isinstance(s, dict) or not STEP_ID.match(str(s.get("id", ""))):
            return None
        label, text = _text(s.get("label"), 60), _text(s.get("text"), 400)
        after, role = s.get("after"), s.get("role")
        if label is None or text is None or not (isinstance(after, str) and REF.match(after)
                                                  and isinstance(role, str) and REF.match(role)):
            return None
        out["steps"].append({"id": s["id"], "after": after, "role": role, "label": label, "text": text})
    if len({r["id"] for r in out["roles"]}) != len(out["roles"]) or len({s["id"] for s in out["steps"]}) != len(out["steps"]):
        return None
    return out


def problem(value) -> str | None:
    """Why a set of changes cannot be saved, in words the consultant can act on."""
    clean = normalise(value)
    if clean is None:
        return "These changes to the roles and steps are not in the expected form."
    for r in clean["roles"]:
        if JUNK.search(r["title"]) or JUNK.search(r.get("duties") or ""):
            return f"The role \"{r['title']}\" looks like a placeholder. Use the client's real title."
    for s in clean["steps"]:
        if JUNK.search(s["label"]) or JUNK.search(s["text"]):
            return f"The step \"{s['label']}\" looks like a placeholder. Write the client's real step."
    return None


def empty(edits: dict | None) -> bool:
    return not edits or not (edits["roles"] or edits["assign"] or edits["steps"])


def apply(instance: dict, edits: dict | None) -> list[dict]:
    """Change the procedure model in place; returns warnings for the reviewer. A change that no
    longer fits (its step left the procedure after an answer changed) is skipped and reported."""
    if empty(edits):
        return []
    warnings: list[dict] = []

    def warn(code, message, where=None):
        warnings.append({"code": code, "where": where, "label": "Roles and steps", "message": message})

    nodes = instance["nodes"]
    by_id = {n["id"]: n for n in nodes}
    lanes = {l["id"]: l for l in instance["lanes"]}
    pack_lane = {n["id"]: n["lane"] for n in nodes}
    added = {}
    for r in edits["roles"]:
        added[r["id"]] = {"id": r["id"], "role": r["id"], "role_name": CLIENT_ROLE, "label": r["title"], "mapped": True,
                          "duties": [{"text": r.get("duties") or CLIENT_DUTIES}], "basis": [], "client": True}
    targets = set(lanes) | set(added)

    moved: dict[tuple[str, str], list[str]] = {}
    for node_id, lane in edits["assign"].items():
        n = by_id.get(node_id)
        if n is None or n["kind"] not in STEP_KINDS:
            warn("E-03", "A change no longer applies: a step given to another role is not in this procedure now.")
            continue
        if lane not in targets:
            warn("E-03", "A change no longer applies: a step was given to a role this procedure no longer has.")
            continue
        if lanes.get(n["lane"], {}).get("role") in LOCKED_ROLES:
            warn("E-03", "A Qualified Person's step stays with the Qualified Person; the change was not applied.")
            continue
        if lane != n["lane"]:
            moved.setdefault((n["lane"], lane), []).append(node_id)
            n["lane"] = lane

    inserted = []
    for s in edits["steps"]:
        a = by_id.get(s["after"])
        if a is None or s["role"] not in targets:
            warn("E-03", f"A change no longer applies: the step \"{s['label']}\" has no place in this procedure now.")
            continue
        outs = [e for e in instance["edges"] if e["from"] == a["id"] and e["kind"] != "rework"]
        if a["kind"] in ("decision", "end") or len(outs) != 1:
            warn("E-03", f"The step \"{s['label']}\" cannot follow a decision or the end; the change was not applied.")
            continue
        node = {"id": s["id"], "kind": "task", "lane": s["role"], "phase": a["phase"], "step": None,
                "segments": [{"text": s["text"]}], "text": s["text"], "label": s["label"], "outcomes": [],
                "records": [], "calls": [], "basis": ["C"], "client": True}
        e = outs[0]
        instance["edges"].append({"id": f"{s['id']}>out", "from": s["id"], "to": e["to"], "kind": e["kind"],
                                  "label": None})
        e["to"] = s["id"]
        nodes.insert(nodes.index(a) + 1, node)
        by_id[s["id"]] = node
        inserted.append(s["id"])

    # lanes: the pack's, then each added role right after the lane its first step came from
    used = {n["lane"] for n in nodes}
    order = [l["id"] for l in instance["lanes"]]
    for rid in added:
        if rid not in used:
            continue
        first = next(n for n in nodes if n["lane"] == rid)
        if first["id"] in pack_lane:   # a step of the pack: the role it was taken from
            origin = pack_lane[first["id"]]
        else:                          # an added step: the role of the step it follows
            after = next(s["after"] for s in edits["steps"] if s["id"] == first["id"])
            origin = pack_lane.get(after) or by_id[after]["lane"]
        at = order.index(origin) + 1 if origin in order else len(order)
        order.insert(at, rid)
    every = lanes | added
    instance["lanes"] = [every[i] for i in order if i in used]

    _renumber(instance)
    title = {l["id"]: l["label"] for l in every.values()}
    for (src, dst), ids in moved.items():
        steps = ", ".join(by_id[i]["step"] for i in ids if by_id[i]["step"])
        warn("E-01", f"Step{'s' if len(ids) > 1 else ''} {steps} given to {title[dst]} instead of {title[src]}: "
                     "check the responsibilities of both roles.", steps)
    for sid in inserted:
        n = by_id[sid]
        warn("E-02", f"Step {n['step']} is the client's own wording, not from the approved knowledge pack.", n["step"])
    return warnings


def _renumber(instance: dict) -> None:
    for phase in instance["phases"]:
        k = 0
        for n in instance["nodes"]:
            if n["phase"] == phase["id"] and n["kind"] in STEP_KINDS:
                k += 1
                n["step"] = f"{phase['number']}.{k}"


def summary(edits: dict | None, titles: dict[str, str] | None = None, steps: dict[str, str] | None = None) -> str:
    """The changes as the reviewer reads them (titles and step labels, never internal ids)."""
    if empty(edits):
        return "No changes"
    titles = dict(titles or {}) | {r["id"]: r["title"] for r in edits["roles"]}
    steps = steps or {}
    parts = [f"Role added: {r['title']}" for r in edits["roles"]]
    parts += [f"\"{steps.get(n, n)}\" given to {titles.get(lane, lane)}" for n, lane in edits["assign"].items()]
    parts += [f"Step added: \"{s['label']}\" ({titles.get(s['role'], s['role'])})" for s in edits["steps"]]
    return "; ".join(parts)
