"""Change control pack (EV-04): the behaviour specific to it. The checks every pack passes are in
test_sop_packs.py. No database, no AI.

    uv run pytest -q tests/test_sop_change.py
"""

import json
from datetime import date

from app.sop import engine

TODAY = date(2026, 11, 27)


def evaluate(client: str, **changes) -> dict:
    first = engine.evaluate("EV-04", client, {}, today=TODAY)
    answers = {q["id"]: {"value": q["default"]["value"], "by": "client"}
               for q in first["questions"] if q.get("default") and q["default"]["mode"] == "offer" and q["visible"]}
    answers |= {k: {"value": v, "by": "client"} for k, v in changes.items()}
    return engine.evaluate("EV-04", client, answers, today=TODAY)


def test_the_category_decides_who_approves_and_a_rejected_change_ends_there():
    result = evaluate("ferrowmoor")
    routes = {e["to"]: e["label"] for e in result["procedure"]["edges"] if e["from"] == "cc.route"}
    assert routes == {"cc.qa_approve": "Minor", "cc.board_approve": "Major"}
    edges = {(e["from"], e["to"]) for e in result["procedure"]["edges"]}
    assert ("cc.qa_approve", "cc.rejected") in edges and ("cc.board_approve", "cc.rejected") in edges
    closing = json.dumps(result["preview"])
    assert "It ends when the change is implemented, evaluated and closed, or when the change is not approved" in closing


def test_without_a_board_the_board_lane_disappears():
    first = engine.evaluate("EV-04", "halcyra", {}, today=TODAY)
    rows = next(q for q in first["questions"] if q["id"] == "change_categories")["default"]["value"]
    categories = [r | {"approval": "qa"} for r in rows]
    result = evaluate("halcyra", change_categories=categories)
    assert "ccb" not in {lane["id"] for lane in result["procedure"]["lanes"]}
    assert "cc.board_approve" not in {n["id"] for n in result["procedure"]["nodes"]}


def test_annex_15_applies_to_eu_and_gb_manufacturing_sites_only():
    kingsley, bluefield = evaluate("ferrowmoor"), evaluate("halcyra")   # GB contract manufacturer; GB/US sponsor
    assert "EU-GMP-ANX15" in kingsley["rules"]["cite"] and "EU-GMP-ANX15" not in bluefield["rules"]["cite"]
    applying = lambda r: {c["id"] for c in r["coverage"] if c["applies"]}
    assert "ANX15-11.6" in applying(kingsley) and "ANX15-11.6" not in applying(bluefield)


def test_the_contract_giver_and_its_impact_area_appear_only_for_a_contract_manufacturer():
    kingsley, bluefield = evaluate("ferrowmoor"), evaluate("halcyra")
    nodes = lambda r: {n["id"] for n in r["procedure"]["nodes"]}
    assert "cc.customer" in nodes(kingsley) and "cc.customer" not in nodes(bluefield)
    areas = lambda r: next(q for q in r["questions"] if q["id"] == "impact_areas")["value"]
    assert "customers" in areas(kingsley) and "customers" not in areas(bluefield)
    assert "computerised" in areas(kingsley) and "computerised" in areas(bluefield)


def test_emergency_changes_appear_only_when_the_client_allows_them():
    assert "An emergency change is made only" not in json.dumps(evaluate("halcyra")["preview"])
    allowed = evaluate("halcyra", change_types=["permanent", "temporary", "emergency"])
    assert "An emergency change is made only" in json.dumps(allowed["preview"])
