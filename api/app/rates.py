"""PQP's own rates: entered once on the settings page and used by every statement of work.

Each save is an audit log entry (`rate_card_saved`), so who changed which rate and when is on record and
the latest save is the rate card in force. Until PQP saves one, the illustrative card in
drafting/registers/rate-card.yaml applies, and every document says that its rates are illustrative."""

import re

import psycopg

from app.audit import append_event
from app.estimate import rate_card as illustrative

CODE = re.compile(r"^[A-Z][A-Z0-9]{0,5}$")
PROFILE = re.compile(r"^[a-z][a-z0-9-]{0,23}$")
CURRENCIES = ("USD", "EUR", "GBP", "CHF")
LATEST_SQL = ("SELECT payload, actor, recorded_at FROM audit_log WHERE event_type = 'rate_card_saved' "
              "ORDER BY seq DESC LIMIT 1")


class RatesRefused(Exception):
    def __init__(self, message: str, problems: list[str] | None = None):
        super().__init__(message)
        self.problems = problems or []


def current(conn: psycopg.Connection) -> tuple[dict, dict]:
    """The rate card in force and where it came from."""
    row = conn.execute(LATEST_SQL).fetchone()
    if row is None:
        return illustrative(), {"source": "illustrative", "saved_by": None, "saved_at": None}
    return row[0]["card"], {"source": "pqp", "saved_by": row[1].removeprefix("user:"), "saved_at": row[2].isoformat()}


def _number(value, low: float, high: float, what: str, problems: list[str]) -> float | None:
    try:
        n = float(value)
    except (TypeError, ValueError):
        problems.append(f"{what} must be a number.")
        return None
    if not low <= n <= high:
        problems.append(f"{what} must be between {low:g} and {high:g}.")
        return None
    return round(n, 4)


def validate(card: dict) -> dict:
    """A clean rate card, or RatesRefused with every problem found."""
    problems: list[str] = []
    if not isinstance(card, dict):
        raise RatesRefused("The rate card is not readable.")
    out = {"currency": card.get("currency"), "label": " ".join(str(card.get("label") or "").split())[:160]
           or "PQP rates", "roles": {}, "profiles": {}}
    if out["currency"] not in CURRENCIES:
        problems.append(f"Currency must be one of {', '.join(CURRENCIES)}.")
    for key, low, high, what in (("hours_per_day", 4, 12, "Hours per day"), ("minimum_margin", 0, 0.9, "Minimum margin"),
                                 ("max_discount", 0, 0.5, "Largest discount"),
                                 ("travel_per_onsite_day", 0, 10000, "Travel per day on site")):
        out[key] = _number(card.get(key), low, high, what, problems)
    roles = card.get("roles") or {}
    if not isinstance(roles, dict) or not roles:
        problems.append("Add at least one role.")
        roles = {}
    for code, r in list(roles.items())[:60]:
        name = " ".join(str((r or {}).get("name") or "").split())[:60]
        if not CODE.match(str(code)):
            problems.append(f"Role code {str(code)[:12]!r}: use 1 to 6 capital letters or digits, starting with a letter.")
            continue
        if not name:
            problems.append(f"{code}: give the role a name.")
        cost = _number((r or {}).get("cost"), 0, 5000, f"{code} cost per hour", problems)
        rate = _number((r or {}).get("rate"), 0, 5000, f"{code} client rate per hour", problems)
        out["roles"][code] = {"name": name, "discipline": " ".join(str((r or {}).get("discipline") or "").split())[:40]
                              or "Other", "cost": cost, "rate": rate}
    profiles = card.get("profiles") or {}
    for pid, pr in list(profiles.items())[:10] if isinstance(profiles, dict) else []:
        if not PROFILE.match(str(pid)):
            problems.append(f"Profile {str(pid)[:24]!r}: use lower-case letters, digits and hyphens.")
            continue
        label = " ".join(str((pr or {}).get("label") or "").split())[:60]
        mult = _number((pr or {}).get("multiplier"), 0.3, 2, f"{label or pid} multiplier", problems)
        out["profiles"][pid] = {"label": label or pid, "multiplier": mult}
    for needed, label in (("standard", "Standard rates"), ("framework", "Framework agreement rates")):
        out["profiles"].setdefault(needed, {"label": label, "multiplier": 1.0 if needed == "standard" else 0.9})
    if problems:
        raise RatesRefused("The rate card has problems.", problems)
    return out


def save(conn: psycopg.Connection, persona_id: str, card: dict) -> dict:
    clean = validate(card)
    recorded = append_event(conn, f"user:{persona_id}", "rate_card_saved", {"card": clean})
    return {"card": clean, "receipt": {"audit_seq": recorded["seq"], "audit_hash": recorded["hash"]}}
