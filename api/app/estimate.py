"""Statements of work built from an estimate: buckets of work, line items, who does each part, where
and for how long, what that costs PQP, what the client pays and the margin.

The estimate is the source of every number in a statement of work: the fee, the invoices, the team's
days and the budget all come from it, so the document and the workbook cannot disagree. A template
declares a default estimate (its buckets, lines and typical effort); the person edits it; this module
recomputes everything from the rate card and never trusts a number from the browser.

Effort is entered in hours per unit of a line (a line for "SOP updates" with a quantity of 10 holds
the hours for one SOP). Internal cost and margin are for PQP only: the client's document shows the
work, the days and the fee, never the cost or the margin."""

import math
import re
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from functools import cache
from pathlib import Path

import yaml

RATE_CARD = Path(__file__).resolve().parents[2] / "drafting" / "registers" / "rate-card.yaml"
WHERE = {"remote": "Remote", "onsite": "On site"}
MAX_BUCKETS, MAX_LINES, MAX_TEXT, MAX_NAME = 12, 40, 300, 160
ID = re.compile(r"^[a-z0-9][a-z0-9_-]{0,39}$")


def xround(value: float, places: int = 0):
    """Round half away from zero, as Excel's ROUND does (Python's round() rounds halves to even), so the
    app and the workbook always agree to the cent."""
    q = Decimal(repr(float(value))).quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)
    return int(q) if places == 0 else float(q)


@cache
def rate_card() -> dict:
    return yaml.safe_load(RATE_CARD.read_text())


# --- reading what the person sent -----------------------------------------------------------------

def _text(value, limit: int = MAX_TEXT) -> str:
    return " ".join(str(value).split())[:limit] if isinstance(value, (str, int, float)) else ""


def _number(value, low: float, high: float, default: float = 0.0, places: int = 2) -> float:
    try:
        n = float(str(value).replace(",", "")) if value not in (None, "") else default
    except ValueError:
        return default
    return xround(min(max(n, low), high), places) if math.isfinite(n) else default


def _money(value, high: int = 10_000_000) -> int:
    return int(_number(value, 0, high, 0, 0))


def default_input(template: dict) -> dict:
    """The template's own estimate, as the person first sees it."""
    spec = template.get("estimate") or {}
    return {"profile": None, "discount": 0, "pm_share": spec.get("pm", {}).get("share", 0.1),
            "buckets": [{k: v for k, v in b.items() if k != "lines"} | {"lines": [dict(line) for line in b.get("lines", [])]}
                        for b in spec.get("buckets", [])]}


def normalise(raw: dict | None, template: dict, card: dict | None = None) -> tuple[dict, list[dict]]:
    """Clean what the browser sent: known roles only, bounded numbers and text. Returns the input as it
    will be recorded and the problems found while reading it."""
    card, issues = card or rate_card(), []
    if not isinstance(raw, dict) or not isinstance(raw.get("buckets"), list):
        raw = default_input(template)
    fields = {f["name"] for f in template["fields"]}
    out = {"profile": raw.get("profile") if raw.get("profile") in card["profiles"] else None,
           "discount": _number(raw.get("discount"), 0, card["max_discount"], 0, 3),
           "pm_share": _number(raw.get("pm_share"), 0, 0.3, 0.1, 3), "buckets": []}
    seen: set[str] = set()

    def ident(value, fallback: str) -> str:
        v = str(value) if isinstance(value, str) and ID.match(value) and value not in seen else fallback
        while v in seen:
            v += "x"
        seen.add(v)
        return v

    for bi, b in enumerate([b for b in raw["buckets"] if isinstance(b, dict)][:MAX_BUCKETS]):
        bucket = {"id": ident(b.get("id"), f"b{bi + 1}"), "name": _text(b.get("name"), MAX_NAME) or f"Bucket {bi + 1}",
                  "start_week": int(_number(b.get("start_week"), 0, 260, 0, 0)),
                  "weeks": int(_number(b.get("weeks"), 1, 260, 1, 0)), "lines": []}
        for li, line in enumerate([x for x in (b.get("lines") or []) if isinstance(x, dict)][:MAX_LINES]):
            effort = {}
            for code, hours in (line.get("effort") or {}).items():
                if code not in card["roles"]:
                    issues.append({"line": line.get("id"), "issue": f"Unknown role {str(code)[:12]!r} was removed."})
                    continue
                h = _number(hours, 0, 5000)
                if h:
                    effort[code] = h
            item = {"id": ident(line.get("id"), f"{bucket['id']}-{li + 1}"),
                    "name": _text(line.get("name"), MAX_NAME) or "Untitled work item",
                    "deliverable": _text(line.get("deliverable")), "dependency": _text(line.get("dependency")),
                    "where": line.get("where") if line.get("where") in WHERE else "remote",
                    "qty": _number(line.get("qty"), 0, 999, 1), "unit": _text(line.get("unit"), 30),
                    "optional": bool(line.get("optional")), "effort": effort,
                    "fixed_price": _money(line.get("fixed_price")), "fixed_cost": _money(line.get("fixed_cost")),
                    "comment": _text(line.get("comment")),
                    # hours the assistant suggested, and why; a person confirms them before a draft is made
                    "suggested": bool(line.get("suggested")), "basis": _text(line.get("basis"))}
            # bindings to the document's fields come from the template only, never from the browser
            for key in ("qty_from", "where_from"):
                if line.get(key) in fields:
                    item[key] = line[key]
            when = line.get("when")
            if isinstance(when, dict) and all(k in fields for k in when):
                item["when"] = {k: v for k, v in when.items() if isinstance(v, (str, int, bool))}
            bucket["lines"].append(item)
        out["buckets"].append(bucket)
    return out, issues


# --- the numbers -----------------------------------------------------------------------------------

def _as_date(value) -> date | None:
    try:
        return date.fromisoformat(str(value)) if value else None
    except ValueError:
        return None


def compute(raw: dict | None, template: dict, values: dict, card: dict | None = None) -> dict:
    """Every number of the statement of work, from the estimate and the rate card in force."""
    card = card or rate_card()
    days = lambda hours: xround(hours / card["hours_per_day"], 1)
    spec = template.get("estimate") or {}
    est, issues = normalise(raw, template, card)
    profile_id = est["profile"] or ("framework" if values.get("agreement") == "msa" else "standard")
    multiplier = card["profiles"][profile_id]["multiplier"]
    rate = {code: xround(r["rate"] * multiplier, 2) for code, r in card["roles"].items()}
    cost = {code: r["cost"] for code, r in card["roles"].items()}
    pm_role, share = spec.get("pm", {}).get("role", "PM2"), est["pm_share"]
    if pm_role not in card["roles"]:   # a rate card without the template's project manager: use its first role
        pm_role = next(iter(card["roles"]))
    pricing = values.get("pricing") or spec.get("pricing", "fixed")

    def applies(line: dict) -> bool:
        return all(values.get(k) == v for k, v in (line.get("when") or {}).items())

    by_role: dict[str, float] = {}
    buckets, optional = [], []
    onsite_hours = 0.0
    for b in est["buckets"]:
        lines, committed_hours = [], 0.0
        price = cost_sum = 0.0
        for line in b["lines"]:
            qty = line["qty"]
            if line.get("qty_from") and isinstance(values.get(line["qty_from"]), (int, float)):
                qty = float(values[line["qty_from"]])
            where = line["where"]
            if line.get("where_from"):
                where = "onsite" if str(values.get(line["where_from"]) or "").lower().startswith("onsite") else "remote"
            active = applies(line)
            per_role = {c: xround(h * qty, 2) for c, h in line["effort"].items()}
            hours = xround(sum(per_role.values()), 2)
            line_price = xround(qty * sum(h * rate[c] for c, h in line["effort"].items())) + line["fixed_price"]
            line_cost = xround(qty * sum(h * cost[c] for c, h in line["effort"].items())) + line["fixed_cost"]
            row = line | {"qty": qty, "where": where, "active": active, "hours": hours, "days": days(hours),
                          "effort_total": per_role, "price": line_price, "cost": line_cost}
            if active and not line["optional"]:
                committed_hours += hours
                price += line_price
                cost_sum += line_cost
                for c, h in per_role.items():
                    by_role[c] = by_role.get(c, 0) + h
                if where == "onsite":
                    onsite_hours += hours
                if not line["deliverable"]:
                    issues.append({"line": line["id"], "issue": f"“{line['name']}” has no deliverable: say what the client gets."})
                if not hours and not line["fixed_price"]:
                    issues.append({"line": line["id"], "issue": f"“{line['name']}” has no effort and no price."})
            elif active:
                pm_extra_h = xround(hours * share, 2)
                row |= {"price": line_price + xround(pm_extra_h * rate[pm_role]),
                        "cost": line_cost + xround(pm_extra_h * cost[pm_role]), "pm_hours": pm_extra_h}
                optional.append(row | {"bucket": b["name"]})
            row["margin"] = row["price"] - row["cost"]
            lines.append(row)
        pm_hours = xround(committed_hours * share, 2)
        pm = {"hours": pm_hours, "days": days(pm_hours), "price": xround(pm_hours * rate[pm_role]),
              "cost": xround(pm_hours * cost[pm_role])}
        if pm_hours:
            by_role[pm_role] = by_role.get(pm_role, 0) + pm_hours
        b_price, b_cost = int(price) + pm["price"], int(cost_sum) + pm["cost"]
        b_hours = xround(committed_hours + pm_hours, 2)
        buckets.append({k: v for k, v in b.items() if k != "lines"} | {
            "lines": lines, "pm": pm, "hours": b_hours, "days": days(b_hours), "price": b_price, "cost": b_cost,
            "margin": b_price - b_cost})

    list_price = sum(b["price"] for b in buckets)
    discount = xround(list_price * est["discount"])
    total_price = list_price - discount
    total_cost = sum(b["cost"] for b in buckets)
    margin = total_price - total_cost
    margin_pct = xround(margin / total_price, 4) if total_price else 0.0
    if not any(line["active"] and not line["optional"] for b in buckets for line in b["lines"]):
        issues.append({"line": None, "issue": "The estimate has no work in it."})
    to_confirm = [x["id"] for b in buckets for x in b["lines"] if x["active"] and x["suggested"]]
    if to_confirm:
        n = len(to_confirm)
        issues.append({"line": None, "issue": f"{n} line{'s have' if n != 1 else ' has'} suggested hours to confirm."})
    hours = xround(sum(b["hours"] for b in buckets), 2)
    onsite_days = xround(onsite_hours / card["hours_per_day"], 1)
    used = [c for c in card["roles"] if c in by_role or any(c in line["effort"] for b in est["buckets"] for line in b["lines"])]
    if pm_role not in used:
        used.append(pm_role)

    result = {
        "input": est, "currency": card["currency"], "rate_label": card["label"], "hours_per_day": card["hours_per_day"],
        "pricing": pricing, "profile": {"id": profile_id, "label": card["profiles"][profile_id]["label"], "multiplier": multiplier},
        "profiles": [{"id": k, "label": v["label"]} for k, v in card["profiles"].items()],
        "pm_role": pm_role, "max_discount": card["max_discount"], "minimum_margin": card["minimum_margin"],
        "roles": [{"code": c, "name": r["name"], "discipline": r["discipline"], "rate": rate[c], "cost": cost[c],
                   "list_rate": r["rate"], "day_rate": xround(rate[c] * card["hours_per_day"])} for c, r in card["roles"].items()],
        "used_roles": used,
        "by_role": [{"code": c, "name": card["roles"][c]["name"], "hours": xround(by_role[c], 2), "days": days(by_role[c]),
                     "day_rate": xround(rate[c] * card["hours_per_day"]), "cost": xround(by_role[c] * cost[c]),
                     "price": xround(by_role[c] * rate[c])} for c in card["roles"] if by_role.get(c)],
        "buckets": buckets, "optional": optional,
        "totals": {"hours": hours, "days": days(hours), "list_price": list_price, "discount": discount,
                   "discount_rate": est["discount"], "price": total_price, "cost": total_cost, "margin": margin,
                   "margin_pct": margin_pct, "optional_price": sum(o["price"] for o in optional),
                   "onsite_days": onsite_days, "travel_budget": xround(onsite_days * card["travel_per_onsite_day"])},
        "below_minimum": bool(total_price) and margin_pct < card["minimum_margin"],
        "issues": issues, "to_confirm": to_confirm,
    }
    result["timeline"] = _timeline(buckets, _as_date(values.get(spec.get("start_from", ""))))
    result["payments"] = _payments(spec, result, _as_date(values.get(spec.get("start_from", ""))))
    return result


def _timeline(buckets: list[dict], start: date | None) -> list[dict]:
    out = []
    for b in buckets:
        row = {"id": b["id"], "name": b["name"], "start_week": b["start_week"], "weeks": b["weeks"]}
        if start:
            row["start"] = (start + timedelta(weeks=b["start_week"])).isoformat()
            row["end"] = (start + timedelta(weeks=b["start_week"] + b["weeks"], days=-1)).isoformat()
        out.append(row)
    return out


def _split(amounts: list[float], total: int) -> list[int]:
    """Round each amount and let the last absorb the rounding, so the parts add up to the total."""
    if not amounts:
        return []
    whole = sum(amounts) or 1
    parts = [xround(total * a / whole) for a in amounts[:-1]]
    return parts + [total - sum(parts)]


def _payments(spec: dict, result: dict, start: date | None) -> dict:
    plan = spec.get("payments", "milestones")
    total = result["totals"]["price"]
    if plan == "monthly":
        if not start:
            return {"kind": "monthly", "rows": [], "note": "Set the start date to see the monthly invoices."}
        months: dict[str, float] = {}
        for b in result["buckets"]:
            weekly = b["price"] / b["weeks"]
            for w in range(b["weeks"]):
                d = start + timedelta(weeks=b["start_week"] + w)
                months[f"{d:%Y-%m}"] = months.get(f"{d:%Y-%m}", 0) + weekly
        keys = sorted(months)
        amounts = _split([months[k] for k in keys], total)
        return {"kind": "monthly", "rows": [{"label": f"{date.fromisoformat(k + '-01'):%B %Y}", "amount": a}
                                             for k, a in zip(keys, amounts)]}
    stages = [p for p in plan if isinstance(p, dict)] if isinstance(plan, list) else []
    if not stages:
        return {"kind": "milestones", "rows": [{"label": "On signature", "amount": total}]}
    by_id = {b["id"]: b["price"] for b in result["buckets"]}
    keep = 1 - result["totals"]["discount_rate"]
    # each invoice is its buckets' fees less the discount; the last takes the rest (and any bucket added
    # since the template was written), so the invoices always add up to the fee
    amounts = [xround(sum(by_id.get(i, 0) for i in p.get("buckets", [])) * keep) for p in stages[:-1]]
    amounts.append(total - sum(amounts))
    return {"kind": "milestones", "rows": [{"label": p["label"], "amount": a, "buckets": list(p.get("buckets", []))}
                                            for p, a in zip(stages, amounts)]}
