"""Good documentation practice (DC-02), training (PE-01) and data governance (QS-08): the behaviour
specific to each. The checks every pack passes are in test_sop_packs.py. No database, no AI.

    uv run pytest -q tests/test_sop_batch1_rules.py
"""

import json
from datetime import date

from app.sop import engine

TODAY = date(2026, 11, 27)


def evaluate(type_id: str, client: str, **changes) -> dict:
    first = engine.evaluate(type_id, client, {}, today=TODAY)
    answers = {q["id"]: {"value": q["default"]["value"], "by": "client"}
               for q in first["questions"] if q.get("default") and q["default"]["mode"] == "offer" and q["visible"]}
    answers |= {k: {"value": v, "by": "client"} for k, v in changes.items()}
    return engine.evaluate(type_id, client, answers, today=TODAY)


def applying(result: dict) -> set[str]:
    return {c["id"] for c in result["coverage"] if c["applies"]}


def test_gdp_lists_the_alcoa_principles_and_handles_wrong_and_late_entries():
    result = evaluate("DC-02", "ferrowmoor")
    text = json.dumps(result["preview"])
    assert "contemporaneous: it is made at the time of the activity" in text
    outs = {e["to"] for e in result["procedure"]["edges"] if e["from"] == "gdp.error"}
    assert outs == {"gdp.correct", "gdp.late", "gdp.verify"}
    assert "Electronic records" not in json.dumps(evaluate("DC-02", "ferrowmoor", computerised_systems=False)["preview"])


def test_gdp_cites_the_mhra_guidance_only_for_great_britain():
    assert "MHRA-GXP-DI" in evaluate("DC-02", "ferrowmoor")["rules"]["cite"]
    us_only = evaluate("DC-02", "halcyra", markets=["US"])
    assert "MHRA-GXP-DI" not in us_only["rules"]["cite"] and applying(us_only) == {"CFR-211.100b-time"}


def test_training_for_a_manufacturing_site_adds_its_own_rules():
    site, sponsor = evaluate("PE-01", "ferrowmoor"), evaluate("PE-01", "halcyra")
    for rid in ("EU-CH2-2.10", "EU-CH2-2.11-approved", "EU-CH2-2.13", "EU-CH2-2.12"):
        assert rid in applying(site) and rid not in applying(sponsor), rid
    assert "Visitors and untrained people" in json.dumps(site["preview"])
    assert "Visitors and untrained people" not in json.dumps(sponsor["preview"])


def test_a_failed_assessment_means_training_again():
    edges = {(e["from"], e["to"], e["kind"]) for e in evaluate("PE-01", "halcyra")["procedure"]["edges"]}
    assert ("tr.assess", "tr.deliver", "rework") in edges


def test_data_governance_without_computerised_systems_keeps_only_the_paper_controls():
    paper = evaluate("QS-08", "ferrowmoor", computerised_systems=False)
    nodes = {n["id"] for n in paper["procedure"]["nodes"]}
    assert not {"di.access", "di.audit_trail", "di.backup"} & nodes and "di.paper" in nodes
    assert not {"ANX11-9", "ANX11-12.1"} & applying(paper)
    edges = {(e["from"], e["to"]) for e in paper["procedure"]["edges"]}
    assert ("di.adequate", "di.paper") in edges   # bypassed, not broken


def test_significant_data_integrity_incidents_are_notified():
    step = next(i for b in evaluate("QS-08", "ferrowmoor")["preview"] if b["kind"] == "steps"
                for i in b["items"] if i["node"] == "di.handle")
    assert "notify the regulatory authorities where it is significant" in "".join(s["text"] for s in step["segments"])
