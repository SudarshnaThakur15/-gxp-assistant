"""Document control pack (DC-01): the behaviour specific to it. The checks every pack passes are in
test_sop_packs.py. No database, no AI.

    uv run pytest -q tests/test_sop_documents.py
"""

import json
from datetime import date

from app.sop import engine

TODAY = date(2026, 11, 27)


def evaluate(client: str, **changes) -> dict:
    first = engine.evaluate("DC-01", client, {}, today=TODAY)
    answers = {q["id"]: {"value": q["default"]["value"], "by": "client"}
               for q in first["questions"] if q.get("default") and q["default"]["mode"] == "offer" and q["visible"]}
    answers |= {k: {"value": v, "by": "client"} for k, v in changes.items()}
    return engine.evaluate("DC-01", client, answers, today=TODAY)


def test_electronic_signatures_are_described_only_where_computerised_systems_are_used():
    text = lambda r: json.dumps(r["preview"])
    assert "signed electronically" in text(evaluate("ferrowmoor"))
    assert "signed electronically" not in text(evaluate("ferrowmoor", computerised_systems=False))
    applying = {c["id"] for c in evaluate("ferrowmoor", computerised_systems=False)["coverage"] if c["applies"]}
    assert "ANX11-14" not in applying


def test_us_clients_state_that_qa_approves_every_procedure_affecting_the_product():
    phrase = "QA approves or rejects every procedure and specification"
    assert phrase in json.dumps(evaluate("halcyra")["preview"])                       # US and GB
    assert phrase not in json.dumps(evaluate("halcyra", markets=["GB"])["preview"])
    assert "EU-CH4-4.32-inventory" not in {c["id"] for c in evaluate("halcyra", markets=["US"])["coverage"] if c["applies"]}


def test_the_periodic_review_confirms_revises_or_withdraws():
    result = evaluate("ferrowmoor")
    outs = {(e["to"], e["kind"]) for e in result["procedure"]["edges"] if e["from"] == "doc.periodic"}
    assert outs == {("doc.confirm", "outcome"), ("doc.change", "rework"), ("doc.withdraw", "outcome")}
    assert ("It ends when the document is current and its next review is scheduled, "
            "or when the document is withdrawn and archived.") in json.dumps(result["preview"])
