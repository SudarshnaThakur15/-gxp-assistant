"""Fill a pack's wording: {{gap}} placeholders become segments the preview can highlight.

    {{client}}               the client's short name
    {{role:R-QA}}            the client's title for a canonical role
    {{ref:section.scales}}   "section 7"     {{ref:table.risk_levels}}   "Table 4"
    {{sop:EV-04}}            the client's code for a related SOP, or a visible gap
    {{question}}             an answer, shown as its label; filters: |list (a, b and c) |lower

Every gap becomes a segment carrying what filled it, so the preview can link a phrase to the
question it came from and a missing answer shows as [bracketed], never as invented text. Grammar
(lists, case) is done by these filters, deterministically: no rewording by a model.
"""

import re
from dataclasses import dataclass, field

PLACEHOLDER = re.compile(r"\{\{\s*([\w.:\-]+)\s*(?:\|\s*(\w+))?\s*\}\}")


@dataclass
class TextContext:
    questions: dict            # id -> question definition
    values: dict               # id -> resolved value
    client: str = ""
    roles: dict = field(default_factory=dict)        # canonical role -> client's title
    role_names: dict = field(default_factory=dict)   # canonical role -> canonical name
    sections: dict = field(default_factory=dict)     # section id -> "7"
    tables: dict = field(default_factory=dict)       # table id -> 4
    sop_index: dict = field(default_factory=dict)    # SOP type -> the client's code and title
    sop_titles: dict = field(default_factory=dict)   # SOP type -> generic title
    gaps: dict = field(default_factory=dict)         # SOP type -> title, filled as gaps are met


def _sentence_case_item(label: str) -> str:
    """'The departments affected' -> 'the departments affected', but keep 'QC lab' and 'FMEA'."""
    return label[0].lower() + label[1:] if len(label) > 1 and label[1].islower() else label


def join_list(items: list[str]) -> str:
    items = [i for i in items if i]
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + " and " + items[-1]


def labels(q: dict, value) -> list[str]:
    options = q.get("options") or {}
    values = value if isinstance(value, list) else [value]
    if q.get("type") == "multi":   # in the pack's order, whatever order they were ticked in
        values = [v for v in options if v in values] + [v for v in values if v not in options]
    return [options.get(v, str(v)) for v in values if v is not None]


def display(q: dict, value, flt: str | None = None) -> str:
    if value is None or value == [] or value == "":
        return ""
    kind = q.get("type")
    if kind == "bool":
        text = "yes" if value else "no"
    elif kind in ("choice", "multi"):
        items = labels(q, value)
        text = join_list([_sentence_case_item(i) for i in items]) if flt == "list" else ", ".join(items)
    else:
        text = str(value)
    return text.lower() if flt == "lower" else text


def segments(text: str, ctx: TextContext) -> list[dict]:
    text = " ".join(text.split())
    out, at = [], 0
    for m in PLACEHOLDER.finditer(text):
        if m.start() > at:
            out.append({"text": text[at:m.start()]})
        out.append(_fill(m.group(1), m.group(2), ctx))
        at = m.end()
    if at < len(text):
        out.append({"text": text[at:]})
    return out


def _fill(name: str, flt: str | None, ctx: TextContext) -> dict:
    if name == "client":
        return {"text": ctx.client or "[client]", "kind": "client", "filled": bool(ctx.client)}
    if name.startswith("role:"):
        role = name[5:]
        title = ctx.roles.get(role)
        return {"text": title or ctx.role_names.get(role, role), "kind": "role", "role": role, "filled": bool(title)}
    if name.startswith("ref:"):
        kind, _, ref = name[4:].partition(".")
        if kind == "section" and ref in ctx.sections:
            return {"text": f"section {ctx.sections[ref]}", "kind": "ref", "filled": True}
        if kind == "table" and ref in ctx.tables:
            return {"text": f"Table {ctx.tables[ref]}", "kind": "ref", "filled": True}
        return {"text": f"[{kind} {ref}]", "kind": "ref", "filled": False}
    if name.startswith("sop:"):
        sop_type = name[4:]
        code = ctx.sop_index.get(sop_type)
        if code:
            return {"text": code, "kind": "sop", "sop": sop_type, "filled": True}
        title = ctx.sop_titles.get(sop_type, sop_type)
        ctx.gaps[sop_type] = title
        return {"text": f"[{title} SOP: not yet written]", "kind": "gap", "sop": sop_type, "filled": False}
    q = ctx.questions.get(name)
    if q is None:
        return {"text": f"[{name}]", "filled": False}
    shown = display(q, ctx.values.get(name), flt)
    return {"text": shown or f"[{name.replace('_', ' ')}]", "field": name, "filled": bool(shown)}


def plain(segs: list[dict]) -> str:
    return "".join(s["text"] for s in segs)


def unfilled(segs: list[dict]) -> list[dict]:
    return [s for s in segs if s.get("filled") is False]
