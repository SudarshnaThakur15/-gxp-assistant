"""Decision tables: what applies to this client, decided by rules over the answers, and recorded.

Tables run in pack order; a later table sees the flags set by earlier ones. Hit policy `first` takes
the first row whose condition holds, `collect` takes every such row. A row's outputs:

  cite: [source ids]       adds documents to the References section
  set:  {flag: value}      a derived fact, read by conditions as rules.<flag>
  add:  {flag: [values]}   appends to a list flag

The result records which rows fired and why (their `basis`), so a reviewer can see how the engine
decided, e.g., that Annex 11 is cited or that product availability is suggested.
"""

from app.sop.conditions import holds


def run(tables: list[dict], values: dict, profile: dict) -> dict:
    flags: dict = {}
    cite: list[str] = []
    fired: list[dict] = []
    for table in tables:
        for i, row in enumerate(table["rules"]):
            if not holds(row.get("when"), {"answers": values, "rules": flags, "profile": profile}):
                continue
            then = row.get("then") or {}
            cite += [c for c in then.get("cite", []) if c not in cite]
            flags.update(then.get("set", {}))
            for flag, more in (then.get("add") or {}).items():
                flags[flag] = list(flags.get(flag) or []) + [m for m in more if m not in (flags.get(flag) or [])]
            fired.append({"table": table["id"], "row": i + 1, "basis": row.get("basis")})
            if table.get("hit_policy", "collect") == "first":
                break
    return {"flags": flags, "cite": cite, "fired": fired}
