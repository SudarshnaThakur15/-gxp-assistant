"""Deviation management pack (EV-01, with investigation and root cause analysis built in): the
behaviour specific to it. The checks every pack passes are in test_sop_packs.py. No database, no AI.

    uv run pytest -q tests/test_sop_deviation.py
"""

import json
from datetime import date

from app.sop import engine

TODAY = date(2026, 11, 27)


def accepted_defaults(client: str) -> dict:
    """The client accepts every offered default (what a consultant records after a workshop)."""
    first = engine.evaluate("EV-01", client, {}, today=TODAY)
    return {q["id"]: {"value": q["default"]["value"], "by": "client", "note": "workshop"}
            for q in first["questions"] if q.get("default") and q["default"]["mode"] == "offer" and q["visible"]}


def evaluate(client: str, **changes) -> dict:
    answers = accepted_defaults(client) | {k: {"value": v, "by": "client"} for k, v in changes.items()}
    return engine.evaluate("EV-01", client, answers, today=TODAY)


def steps(result: dict) -> dict[str, str]:
    return {i["node"]: "".join(s["text"] for s in i["segments"]) for b in result["preview"] if b["kind"] == "steps"
            for i in b["items"]}


def test_the_qp_and_the_contract_giver_appear_only_where_they_apply():
    kingsley, bluefield = evaluate("ferrowmoor"), evaluate("halcyra")   # contract manufacturer with a QP; sponsor
    lanes = lambda r: {lane["id"] for lane in r["procedure"]["lanes"]}
    assert "qp" in lanes(kingsley) and "qp" not in lanes(bluefield)
    assert "dev.contract" in steps(kingsley) and "dev.contract" not in steps(bluefield)
    assert "EU-GMP-ANX16" in kingsley["rules"]["cite"] and "EU-GMP-ANX16" not in bluefield["rules"]["cite"]
    edges = {(e["from"], e["to"]) for e in bluefield["procedure"]["edges"]}
    assert ("dev.impact", "dev.release") in edges and ("dev.release", "dev.capa_needed") in edges   # bypassed, not broken


def test_the_class_table_decides_the_route():
    result = evaluate("halcyra")
    routes = {e["to"]: e["label"] for e in result["procedure"]["edges"] if e["from"] == "dev.classify"}
    assert routes == {"dev.assess": "Minor", "dev.appoint": "Major or Critical"}
    classes = accepted_defaults("halcyra")["deviation_classes"]["value"]
    every_one_investigated = evaluate("halcyra", deviation_classes=[r | {"handling": "investigation"} for r in classes])
    assert "dev.assess" not in steps(every_one_investigated)


def test_the_client_decides_whether_a_batch_with_an_open_deviation_may_be_released():
    closed = steps(evaluate("ferrowmoor", release_rule="closed"))["dev.release"]
    assessed = steps(evaluate("ferrowmoor"))["dev.release"]
    assert closed.startswith("Keep affected batches on hold until the deviation is closed")
    assert assessed.startswith("Decide whether affected batches are released before the deviation is closed")


def test_planned_deviations_follow_the_clients_policy():
    text = lambda r: json.dumps(r["preview"])
    assert "it goes through change control" in text(evaluate("halcyra", planned_deviations="not_allowed"))
    assert "approved by QA before it takes place" in text(evaluate("halcyra"))


def test_a_us_only_client_gets_no_eu_text_and_no_eu_requirement():
    result = evaluate("halcyra", markets=["US"])
    assert not {"EU-GMP-CH1", "EU-GMP-CH5", "EU-GMP-ANX16"} & set(result["rules"]["cite"])
    applying = {c["id"] for c in result["coverage"] if c["applies"]}
    assert applying and not any(r.startswith(("EU-", "ANX")) for r in applying)
    assert {"CFR-211.100b", "CFR-211.192-extend", "CFR-211.192-record"} <= applying
