"""The questionnaire: resolve every question's value, say where it came from, and check it.

Where a value comes from, in order:

  answer     given in this draft, recording who gave it: "client" or "consultant" (with a note)
  register   the client's profile (drafting/registers/sop-profiles.yaml), i.e. given by the client
  rule       derived by a decision table (default_rule), shown and editable
  default    a pack default with mode "apply" (labelled with its evidence class), editable

A *policy* question (scales, acceptance, formality, tools...) is the client's decision. Its pack
default is only OFFERED: it is never used until a person accepts it, and an answer given by a
consultant is flagged "proposed by consultant, client to confirm" for the reviewer.
"""

import re

from app.sop.conditions import holds

JUNK = re.compile(r"x{3,}|\btb[acd]\b|\?\?|\{\{|\}\}|lorem ipsum|\binsert\b|\bplaceholder\b", re.I)
BY = ("client", "consultant")


def _options(q: dict, scope: dict) -> dict | None:
    options = q.get("options")
    if not options:
        return None
    when = q.get("option_when") or {}
    return {k: v for k, v in options.items() if k not in when or holds(when[k], scope)}


def normalise(q: dict, value):
    """The stored form of a value, or None if empty. Never trusts the browser's types."""
    kind = q["type"]
    if value is None:
        return None
    if kind == "bool":
        return value if isinstance(value, bool) else {"true": True, "false": False}.get(str(value).lower())
    if kind == "number":
        try:
            return int(str(value).strip())
        except ValueError:
            return str(value).strip() or None
    if kind == "multi":
        items = value if isinstance(value, list) else [value]
        return [str(v) for v in items if str(v).strip()] or None
    if kind == "table":
        if not isinstance(value, list):
            return None
        rows = []
        for row in value:
            if not isinstance(row, dict):
                continue
            clean = {}
            for col in q["columns"]:
                cell = row.get(col["key"])
                if col["type"] == "number":
                    try:
                        cell = int(str(cell).strip())
                    except ValueError:
                        cell = str(cell).strip() if cell is not None else None
                else:
                    cell = " ".join(str(cell).split()) if cell is not None else ""
                clean[col["key"]] = cell
            if any(v not in ("", None) for v in clean.values()):
                rows.append(clean)
        return rows or None
    if kind in ("roles", "sop_refs"):
        if not isinstance(value, dict):
            return None
        clean = {str(k): " ".join(str(v).split()) for k, v in value.items() if v is not None and str(v).strip()}
        return clean or None
    text = " ".join(str(value).split())
    return text or None


def problem(q: dict, value, options: dict | None) -> str | None:
    kind = q["type"]
    if kind == "choice" and value not in (options or {}):
        return "Choose one of the options."
    if kind == "multi" and any(v not in (options or {}) for v in value):
        return "Choose from the options shown."
    if kind == "bool" and not isinstance(value, bool):
        return "Answer yes or no."
    if kind == "number":
        if not isinstance(value, int):
            return "Use a whole number."
        if value < q.get("min", value) or value > q.get("max", value):
            return f"Use a number from {q.get('min')} to {q.get('max')}."
    if kind == "table":
        if len(value) < q.get("min_rows", 1):
            return f"Give at least {q.get('min_rows', 1)} rows."
        for i, row in enumerate(value, 1):
            for col in q["columns"]:
                cell = row.get(col["key"])
                if cell in ("", None):
                    return f"Row {i}: fill in {col['label'].lower()}."
                if col["type"] == "number" and not isinstance(cell, int):
                    return f"Row {i}: {col['label'].lower()} is a whole number."
                if col["type"] == "choice" and cell not in col["options"]:
                    return f"Row {i}: choose a {col['label'].lower()} from the options."
                if isinstance(cell, str) and JUNK.search(cell):
                    return f"Row {i}: {col['label'].lower()} looks like a placeholder."
    if kind == "text" and JUNK.search(value):
        return "This looks like a placeholder. Replace it with the real value."
    return None


def resolve(questions: list[dict], answers: dict, profile: dict, rules: dict) -> tuple[dict, list[dict]]:
    """Every question's value (for conditions and text) and its full state (for the editor and record)."""
    answers = answers if isinstance(answers, dict) else {}
    values: dict = {}
    items: list[dict] = []
    for q in questions:
        scope = {"answers": values, "rules": rules, "profile": profile}
        visible = holds(q.get("visible_when"), scope)
        options = _options(q, scope)
        default = q.get("default")
        given = answers.get(q["id"]) if isinstance(answers.get(q["id"]), dict) else {}
        item = {"id": q["id"], "layer": q["layer"], "group": q["group"], "text": q["text"], "help": q.get("help"),
                "type": q["type"], "options": options, "columns": q.get("columns"), "policy": bool(q.get("policy")),
                "required": bool(q.get("required")), "visible": visible, "value": None, "source": None, "by": None}
        if q["type"] == "sop_refs":
            item["sop_types"] = q.get("sop_types")
        if default:
            item["default"] = {k: default[k] for k in ("value", "class", "note") if k in default} | {
                "mode": default.get("mode", "offer" if q.get("policy") else "apply")}
        if not visible:
            items.append(item)
            continue

        value, source, by, note = None, None, None, None
        if "value" in given:
            value, source = normalise(q, given["value"]), "answer"
            by = given.get("by") if given.get("by") in BY else "consultant"
            note = (str(given.get("note") or "").strip() or None)
        if value is None and q.get("profile"):
            value = normalise(q, _profile_value(profile, q["profile"]))  # keys may be dotted (systems.qrm)
            if value is not None:
                source, by, note = "register", "client", "client profile"
        if value is None and q.get("default_rule"):
            derived = rules.get(q["default_rule"].removeprefix("rules."))
            value = normalise(q, derived)
            if value is not None and options is not None and q["type"] == "multi":
                value = [v for v in value if v in options] or None
            if value is not None:
                source = "rule"
        if value is None and default and item["default"]["mode"] == "apply":
            value = normalise(q, default.get("value"))
            if value is not None:
                source = "default"
        if q["type"] in ("roles", "sop_refs") and source == "answer":
            merged = dict(normalise(q, _profile_value(profile, q.get("profile", ""))) or {})
            merged.update(value or {})  # what the person typed wins over the profile, row by row
            value = merged or None

        item.update(value=value, source=source, by=by, note=note)
        if value is None:
            if item["required"]:
                offered = default and item["default"]["mode"] == "offer"
                item["issue"] = ("Accept the suggested answer or enter the client's own." if offered
                                 else "Answer this question.")
        elif q["type"] not in ("roles", "sop_refs"):
            issue = problem(q, value, options)
            if issue:
                item["issue"] = issue
        if item["policy"] and source == "answer" and by != "client" and value is not None:
            item["warning"] = "Proposed by a PQP consultant: confirm with the client."
        values[q["id"]] = value
        items.append(item)
    return values, items


def _profile_value(profile: dict, path: str):
    value = profile
    for part in path.split("."):
        if not isinstance(value, dict) or part not in value:
            return None
        value = value[part]
    return value
