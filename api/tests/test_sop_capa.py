"""Corrective and preventive action pack (EV-03): the behaviour specific to it. The checks every pack
passes are in test_sop_packs.py. No database, no AI.

    uv run pytest -q tests/test_sop_capa.py
"""

from datetime import date

from app.sop import engine

TODAY = date(2026, 11, 27)


def evaluate(client: str, **changes) -> dict:
    first = engine.evaluate("EV-03", client, {}, today=TODAY)
    answers = {q["id"]: {"value": q["default"]["value"], "by": "client"}
               for q in first["questions"] if q.get("default") and q["default"]["mode"] == "offer" and q["visible"]}
    answers |= {k: {"value": v, "by": "client"} for k, v in changes.items()}
    return engine.evaluate("EV-03", client, answers, today=TODAY)


def test_an_ineffective_capa_or_a_rejected_plan_goes_back_to_planning():
    edges = {(e["from"], e["to"], e["kind"]) for e in evaluate("halcyra")["procedure"]["edges"]}
    assert ("capa.effective", "capa.plan", "rework") in edges and ("capa.approve", "capa.plan", "rework") in edges


def test_changes_go_through_change_control_and_its_code_is_named():
    result = evaluate("halcyra")
    step = next(i for b in result["preview"] if b["kind"] == "steps" for i in b["items"] if i["node"] == "capa.cc")
    assert "BLF-QA-SOP-006 Change Control" in "".join(s["text"] for s in step["segments"])


def test_the_product_quality_review_is_fed_only_by_a_manufacturer():
    assert evaluate("ferrowmoor")["rules"]["flags"]["trend_default"] == ["management_review", "pqr"]
    assert evaluate("halcyra")["rules"]["flags"]["trend_default"] == ["management_review"]
    applying = lambda r: {c["id"] for c in r["coverage"] if c["applies"]}
    assert "EU-CH1-1.10-iv" in applying(evaluate("ferrowmoor")) and "EU-CH1-1.10-iv" not in applying(evaluate("halcyra"))


def test_a_us_only_client_gets_no_eu_requirement():
    result = evaluate("halcyra", markets=["US"])
    applying = {c["id"] for c in result["coverage"] if c["applies"]}
    assert "CFR-211.192-record" in applying and not any(r.startswith("EU-") for r in applying)
    assert not {"EU-GMP-CH1", "EU-GMP-CH8"} & set(result["rules"]["cite"])
