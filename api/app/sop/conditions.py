"""Conditions: one small JSON-shaped grammar for every `when` in a pack.

    {} or null                             always true
    {"all": [c, ...]}  {"any": [c, ...]}   {"not": c}
    {"eq": [path, value]}  {"ne": [path, value]}
    {"in": [path, [values]]}               the value at path is one of the values
    {"includes": [path, value]}            the list at path contains the value
    {"includes_any": [path, [values]]}     the list at path contains any of the values
    {"includes_row": [path, key, value]}   the table at path has a row whose `key` equals value
    {"exists": path}                       the value at path is present and not empty
    {"gt" | "gte" | "lt" | "lte": [path, number]}

A path is a dotted name into the scope: answers.<question>, rules.<flag>, profile.<key>. A missing
value makes every comparison false (never an error), so content is enabled only by facts that are
known; that required questions are answered is enforced separately, before a draft can exist.
"""

from numbers import Number

_UNKNOWN = object()


def lookup(scope: dict, path: str):
    value = scope
    for part in path.split("."):
        if not isinstance(value, dict) or part not in value:
            return _UNKNOWN
        value = value[part]
    return value


def _empty(value) -> bool:
    return value is _UNKNOWN or value is None or value == "" or value == [] or value == {}


def holds(cond, scope: dict) -> bool:
    if not cond:
        return True
    (op, arg), = cond.items()
    if op == "all":
        return all(holds(c, scope) for c in arg)
    if op == "any":
        return any(holds(c, scope) for c in arg)
    if op == "not":
        return not holds(arg, scope)
    if op == "exists":
        return not _empty(lookup(scope, arg))
    value = lookup(scope, arg[0])
    if value is _UNKNOWN:
        return False
    if op == "eq":
        return value == arg[1]
    if op == "ne":
        return value is not None and value != arg[1]
    if op == "in":
        return value in arg[1]
    if op == "includes":
        return isinstance(value, list) and arg[1] in value
    if op == "includes_any":
        return isinstance(value, list) and any(v in value for v in arg[1])
    if op == "includes_row":
        return isinstance(value, list) and any(isinstance(r, dict) and r.get(arg[1]) == arg[2] for r in value)
    if op in ("gt", "gte", "lt", "lte"):
        if not isinstance(value, Number) or isinstance(value, bool):
            return False
        return {"gt": value > arg[1], "gte": value >= arg[1], "lt": value < arg[1], "lte": value <= arg[1]}[op]
    raise ValueError(f"unknown condition operator {op!r}")


ARITY = {"eq": 2, "ne": 2, "in": 2, "includes": 2, "includes_any": 2, "includes_row": 3,
         "gt": 2, "gte": 2, "lt": 2, "lte": 2}
ROOTS = ("answers.", "rules.", "profile.")


def problems(cond, where: str = "") -> list[str]:
    """What is wrong with a condition's shape (pack_check). A valid condition returns []."""
    if not cond:
        return []
    if not isinstance(cond, dict) or len(cond) != 1:
        return [f"{where}: a condition is one operator, got {cond!r}"]
    (op, arg), = cond.items()
    if op in ("all", "any"):
        if not isinstance(arg, list):
            return [f"{where}: {op} needs a list"]
        return [p for c in arg for p in problems(c, where)]
    if op == "not":
        return problems(arg, where)
    if op == "exists":
        return [] if isinstance(arg, str) and arg.startswith(ROOTS) else [f"{where}: exists needs a path"]
    if op not in ARITY:
        return [f"{where}: unknown operator {op!r}"]
    if not isinstance(arg, list) or len(arg) != ARITY[op]:
        return [f"{where}: {op} needs {ARITY[op]} arguments"]
    if not (isinstance(arg[0], str) and arg[0].startswith(ROOTS)):
        return [f"{where}: {op} must start with a path (answers., rules. or profile.), got {arg[0]!r}"]
    if op in ("in", "includes_any") and not isinstance(arg[1], list):
        return [f"{where}: {op} needs a list of values"]
    return []


def paths(cond) -> list[str]:
    """Every path a condition reads (pack_check: each must name a real question or rule flag)."""
    if not cond:
        return []
    (op, arg), = cond.items()
    if op in ("all", "any"):
        return [p for c in arg for p in paths(c)]
    if op == "not":
        return paths(arg)
    if op == "exists":
        return [arg]
    return [arg[0]]
