"""The procedure model instance: one model, rendered both as numbered steps and as the diagram.

From the pack's model (drafting/sop/types/<id>/procedure.json) and the client's answers:

  1. keep the nodes and edges whose `when` holds; a dropped step with one way out is bypassed (its
     incoming edges go to its successor), so an optional step disappears cleanly from text and
     diagram, and a conditional edge gives clients of one kind a path of their own;
  2. expand routes: a decision whose outcomes are the client's own categories (e.g. formality
     levels) gets one outgoing edge per route actually used, labelled with the client's names;
  3. keep only lanes that have steps, labelled with the client's titles;
  4. number phases and steps (5.2.3) in model order, and fill the wording.

Nothing here adds a step: every node comes from the pack, so the diagram cannot show an activity the
text lacks, or the reverse. `checks` applies the model rules (one start, every step reachable and
able to finish, decisions with labelled outcomes, loops only through `rework` edges).
"""

import hashlib
import json

from app.sop.conditions import holds
from app.sop.text import TextContext, plain, segments

STEP_KINDS = ("task", "decision", "subprocess")


def _variant(spec, scope: dict) -> str:
    if isinstance(spec, str):
        return spec
    for v in spec:
        if holds(v.get("when"), scope):
            return v["text"]
    return ""


def instantiate(model: dict, scope: dict, ctx: TextContext, section_number: str) -> dict:
    nodes = {n["id"]: n for n in model["nodes"] if holds(n.get("when"), scope)}
    edges = [dict(e) for e in model["edges"] if holds(e.get("when"), scope)]   # an edge may hold only for some clients
    outcomes: dict[str, list[dict]] = {n["id"]: list(n.get("outcomes") or []) for n in nodes.values()}

    for route in model.get("routes", []):
        rows = scope["answers"].get(route["source"]) or []
        groups: dict[str, list[str]] = {}
        for row in rows:
            groups.setdefault(row.get(route["by"]), []).append(str(row.get(route["label"])))
        taken = []
        order = list(dict.fromkeys(row.get(route["by"]) for row in rows))  # the client's table order
        for key, target in sorted(route["targets"].items(), key=lambda kv: order.index(kv[0]) if kv[0] in order else 99):
            if key in groups and target in nodes and route["node"] in nodes:
                names = groups[key]
                label = names[0] if len(names) == 1 else ", ".join(names[:-1]) + " or " + names[-1]
                taken.append({"id": key, "label": label, "client_label": True})
                edges.append({"id": f"{route['node']}>{key}", "from": route["node"], "to": target,
                              "kind": "outcome", "outcome": key})
            elif target in nodes and not any(e["to"] == target for e in model["edges"]):
                del nodes[target]  # a route no level of the client's uses: the step is not theirs
        outcomes[route["node"]] = taken

    dropped = {n["id"] for n in model["nodes"]} - set(nodes)
    for _ in range(len(model["nodes"])):  # bypass dropped single-exit steps, transitively
        changed = False
        for d in dropped:
            outs = [e for e in edges if e["from"] == d and e["kind"] != "rework"]
            ins = [e for e in edges if e["to"] == d]
            if ins and len(outs) == 1 and outs[0]["to"] != d:
                for e in ins:
                    e["to"] = outs[0]["to"]
                changed = True
        if not changed:
            break
    seen, kept = set(), []
    for e in edges:
        key = (e["from"], e["to"], e["kind"], e.get("outcome"))
        if e["from"] in nodes and e["to"] in nodes and key not in seen:
            seen.add(key)
            kept.append(e)
    edges = kept

    lane_ids = {n["lane"] for n in nodes.values()}
    lanes = []
    for lane in model["lanes"]:
        if lane["id"] not in lane_ids:
            continue
        duties = _variant(lane.get("duties", ""), scope)
        lanes.append({"id": lane["id"], "role": lane["role"], "role_name": ctx.role_names.get(lane["role"], lane["role"]),
                      "label": ctx.roles.get(lane["role"]) or ctx.role_names.get(lane["role"], lane["role"]),
                      "mapped": bool(ctx.roles.get(lane["role"])), "duties": segments(duties, ctx) if duties else [],
                      "basis": lane.get("basis", [])})

    # A phase left with no steps for this client (only its start or end) would be an empty heading:
    # its start or end joins the nearest phase that has steps, the next one for a start.
    order = [p["id"] for p in model["phases"]]
    stepped = [pid for pid in order if any(n["phase"] == pid and n["kind"] in STEP_KINDS
                                           for n in model["nodes"] if n["id"] in nodes)]
    home = {}
    for n in model["nodes"]:
        if n["id"] in nodes and stepped and n["phase"] not in stepped:
            i = order.index(n["phase"])
            later = [pid for pid in stepped if order.index(pid) > i]
            earlier = [pid for pid in stepped if order.index(pid) < i]
            home[n["id"]] = (later[0] if later and n["kind"] != "end" else (earlier[-1] if earlier else later[0]))

    phases, out_nodes = [], []
    phase_of = {}
    for phase in model["phases"]:
        members = [n for n in model["nodes"] if n["id"] in nodes and home.get(n["id"], n["phase"]) == phase["id"]]
        if not members:
            continue
        number = f"{section_number}.{len(phases) + 1}"
        phases.append({"id": phase["id"], "title": phase["title"], "number": number})
        k = 0
        for n in members:
            step = None
            if n["kind"] in STEP_KINDS:
                k += 1
                step = f"{number}.{k}"
            phase_of[n["id"]] = phase["id"]
            segs = segments(_variant(n["text"], scope), ctx)
            label = plain(segments(_variant(n.get("label") or n["text"], scope), ctx))
            out_nodes.append({"id": n["id"], "kind": n["kind"], "lane": n["lane"], "phase": phase["id"], "step": step,
                              "segments": segs, "text": plain(segs), "label": label, "outcomes": outcomes.get(n["id"], []),
                              "records": n.get("records", []), "calls": n.get("calls", []), "basis": n.get("basis", [])})

    labels = {(n["id"], o["id"]): o["label"] for n in out_nodes for o in n["outcomes"]}
    for e in edges:
        base = labels.get((e["from"], e.get("outcome"))) if e.get("outcome") else None
        e["label"] = f"{base}: {e['label'][0].lower()}{e['label'][1:]}" if base and e.get("label") else (base or e.get("label"))
    return {"id": model["id"], "version": model["version"], "title": model["title"],
            "lanes": lanes, "phases": phases, "nodes": out_nodes, "edges": edges}


def model_sha(instance: dict) -> str:
    """Fingerprint of what the diagram depends on (structure, wording, box sizes): a stored layout is
    valid only for the model it was computed for."""
    core = {"lanes": [(l["id"], l["label"]) for l in instance["lanes"]],
            "phases": [(p["id"], p["number"], p["title"]) for p in instance["phases"]],
            "nodes": [(n["id"], n["kind"], n["lane"], n["phase"], n["step"], n["text"], n["label"], n.get("w"), n.get("h"))
                      for n in instance["nodes"]],
            "edges": [(e["id"], e["from"], e["to"], e["kind"], e.get("label")) for e in instance["edges"]]}
    return hashlib.sha256(json.dumps(core, sort_keys=True).encode()).hexdigest()


# --- text: the numbered steps -------------------------------------------------------------

def _lower_first(text: str) -> str:
    """'A need for...' -> 'a need for...', but keep an acronym such as 'QA' or 'CAPA' as it is."""
    first = text.split()[0] if text.split() else ""
    return text if not text or (len(first) > 1 and first.isupper()) else text[0].lower() + text[1:]


def step_items(instance: dict) -> tuple[list[dict], str | None, str | None]:
    """Phases with their numbered steps, plus the opening and closing sentences.

    Every jump the diagram shows is written out: decision outcomes as "If ...: go to 5.3.1", a loop
    as "then go back to", and a step whose successor is not the next step as "then go to"."""
    by_id = {n["id"]: n for n in instance["nodes"]}
    numbered = [n for n in instance["nodes"] if n["step"]]
    nxt = {a["id"]: b["id"] for a, b in zip(numbered, numbered[1:])}
    lanes = {l["id"]: l["label"] for l in instance["lanes"]}

    def where(target: str) -> str:
        t = by_id[target]
        return f"the procedure ends ({_lower_first(t['text'])})" if t["kind"] == "end" else f"go to {t['step']}"

    phases = []
    for phase in instance["phases"]:
        items = []
        for n in numbered:
            if n["phase"] != phase["id"]:
                continue
            outs = [e for e in instance["edges"] if e["from"] == n["id"]]
            then = []
            if n["kind"] == "decision":
                for o in n["outcomes"]:
                    for e in outs:
                        if e.get("outcome") == o["id"]:
                            back = " back" if e["kind"] == "rework" else ""
                            label = o["label"] if o.get("client_label") else _lower_first(o["label"])
                            then.append(f"If {label}: {where(e['to']).replace('go to', f'go{back} to', 1)}.")
            else:
                for e in outs:
                    target = by_id[e["to"]]
                    if e["kind"] == "rework":
                        then.append(f"Then go back to {target['step']}.")
                    elif target["kind"] == "end":
                        then.append(f"This ends the procedure ({_lower_first(target['text'])}).")
                    elif nxt.get(n["id"]) != e["to"]:
                        then.append(f"Then go to {target['step']}.")
            items.append({"node": n["id"], "step": n["step"], "kind": n["kind"], "role": lanes[n["lane"]],
                          "segments": n["segments"], "then": then})
        phases.append({"id": phase["id"], "number": phase["number"], "title": phase["title"], "items": items})
    start = next((n for n in instance["nodes"] if n["kind"] == "start"), None)
    ends = [n for n in instance["nodes"] if n["kind"] == "end"]
    opening = f"The procedure starts when {_lower_first(start['text'])}." if start else None
    # The normal outcome is the first end in the latest phase that has one; any other end (a change
    # not approved, a document withdrawn) is named as an alternative.
    closing = None
    if ends:
        main = next(n for n in ends if n["phase"] == ends[-1]["phase"])
        closing = f"It ends when {_lower_first(main['text'])}"
        closing += "".join(f", or when {_lower_first(n['text'])}" for n in ends if n is not main) + "."
    return phases, opening, closing


# --- model rules (M checks) ---------------------------------------------------------------

def checks(instance: dict) -> list[dict]:
    issues = []

    def flag(code, message, where=None):
        issues.append({"code": code, "where": where, "message": message})

    nodes = {n["id"]: n for n in instance["nodes"]}
    starts = [n for n in nodes.values() if n["kind"] == "start"]
    ends = [n for n in nodes.values() if n["kind"] == "end"]
    if len(starts) != 1:
        flag("M-01", f"The procedure needs exactly one start, found {len(starts)}.")
    if not ends:
        flag("M-01", "The procedure needs at least one end.")
    out_edges: dict[str, list[dict]] = {n: [] for n in nodes}
    in_edges: dict[str, list[dict]] = {n: [] for n in nodes}
    for e in instance["edges"]:
        out_edges[e["from"]].append(e)
        in_edges[e["to"]].append(e)

    def reach(seeds, step):
        seen, todo = set(seeds), list(seeds)
        while todo:
            for nxt in step(todo.pop()):
                if nxt not in seen:
                    seen.add(nxt)
                    todo.append(nxt)
        return seen

    if starts:
        forward = reach([starts[0]["id"]], lambda n: [e["to"] for e in out_edges[n]])
        for n, node in nodes.items():
            if n not in forward:
                flag("M-02", "This step cannot be reached from the start.", node.get("step") or n)
    finishing = reach([n["id"] for n in ends], lambda n: [e["from"] for e in in_edges[n]])
    for n, node in nodes.items():
        if n not in finishing:
            flag("M-02", "From this step the procedure can never finish.", node.get("step") or n)
    for n in nodes.values():
        outs = out_edges[n["id"]]
        if n["kind"] == "decision":
            if len(n["outcomes"]) < 2:
                flag("M-03", "A decision needs at least two outcomes.", n.get("step"))
            for o in n["outcomes"]:
                if sum(e.get("outcome") == o["id"] for e in outs) != 1:
                    flag("M-03", f"Outcome '{o['label']}' needs exactly one next step.", n.get("step"))
            if any(not e.get("outcome") for e in outs):
                flag("M-03", "Every way out of a decision must be one of its outcomes.", n.get("step"))
        elif n["kind"] != "end" and not outs:
            flag("M-02", "This step has no next step.", n.get("step") or n["id"])
    # loops only through rework edges: the rest must be acyclic
    forward_edges = [e for e in instance["edges"] if e["kind"] != "rework"]
    indegree = {n: 0 for n in nodes}
    for e in forward_edges:
        indegree[e["to"]] += 1
    order, todo = [], [n for n, d in indegree.items() if d == 0]
    while todo:
        n = todo.pop()
        order.append(n)
        for e in forward_edges:
            if e["from"] == n:
                indegree[e["to"]] -= 1
                if indegree[e["to"]] == 0:
                    todo.append(e["to"])
    if len(order) != len(nodes):
        flag("M-04", "The procedure loops without a marked rework edge.")
    else:
        rank = {n: i for i, n in enumerate(order)}
        for e in instance["edges"]:
            if e["kind"] == "rework" and rank[e["to"]] > rank[e["from"]]:
                flag("M-04", "A rework edge must go back to an earlier step.", nodes[e["from"]].get("step"))
    lane_ids = {l["id"] for l in instance["lanes"]}
    for n in nodes.values():
        if n["lane"] not in lane_ids:
            flag("M-05", "This step has no lane (no one is responsible for it).", n.get("step"))
        if not n["basis"]:
            flag("M-09", "This step names no basis.", n.get("step") or n["id"])
    return issues
