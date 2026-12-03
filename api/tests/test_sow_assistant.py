"""The statement of work assistant (app/sow_assistant.py) and PQP's rates (app/rates.py), with a stand-in for
the model: what the model returns is never trusted as is. No database, no LLM.

    uv run pytest -q tests/test_sow_assistant.py
"""

import base64
import io
from datetime import date

import pytest
from docx import Document

from app import drafting, rates, sow_assistant
from app.estimate import rate_card

TODAY = date(2026, 12, 1)
CLIENT = drafting.client_for(None, "halcyra")
REQUEST = ("Call notes: Bluefield got an FDA 483 with 7 observations. They need the response letter and a CAPA plan, "
           "then about 9 SOPs updated. Work starts 7 January 2027. Fixed price please.")


def line(name, hours, qty=1, unit="", **extra):
    return {"name": name, "deliverable": f"{name} delivered", "dependency": "", "where": "remote", "qty": qty,
            "unit": unit, "optional": False, "hours_per_unit": [{"role": r, "hours": h} for r, h in hours.items()],
            "basis": "Rule of thumb", "follows": "", "where_follows": ""} | extra


def model(answer):
    """A stand-in for app.llm.complete_json that returns a fixed answer and records what it was sent."""
    sent = {}

    def complete(system, user, schema, name, **kwargs):
        sent.update(system=system, user=user, schema=schema, kwargs=kwargs)
        return answer, {"provider": "test"}
    complete.sent = sent
    return complete


PROPOSAL = {
    "template": "project-sow",
    "reply": "Drafted the response, CAPA plan and SOP updates.",
    "questions": ["How many documents should we review?"],
    "fields": [{"name": "project_start", "value": "2027-01-07"}, {"name": "pricing", "value": "fixed"},
               {"name": "project_title", "value": "FDA 483 response and SOP remediation"},
               {"name": "sign_by", "value": "2027-01-02"},            # not in the request: dropped
               {"name": "client_name", "value": "Somebody Else Ltd"}],  # the register holds it: ignored
    "buckets": [
        {"name": "Execution‑phase", "weeks": 4, "lines": [
            line("Kick‑off meeting", {"C4": 1.5, "PM2": 1.5}),
            line("Analysis of each finding", {"C3": 4, "C4": 1}, qty=7, unit="finding"),
            line("SOP updates", {"C2": 72, "W1": 36}, qty=9, unit="SOP"),      # totals sent as per-unit hours
            line("Close-out", {"C3": 3, "PM2": 1})]},
    ],
}


def propose(answer=PROPOSAL):
    return sow_assistant.propose(request=REQUEST, documents=[], client_id="halcyra", client=CLIENT, hint="project-sow",
                                 card=rate_card(), today=TODAY, complete=model(answer))


def test_the_model_never_sees_rates_or_prices():
    complete = model(PROPOSAL)
    sow_assistant.propose(request=REQUEST, documents=[], client_id="halcyra", client=CLIENT, hint="project-sow",
                          card=rate_card(), today=TODAY, complete=complete)
    for code, role in rate_card()["roles"].items():
        assert f"{role['rate']}" not in complete.sent["user"].split(code)[1][:60]
    assert "never state" in complete.sent["system"].lower() and "rate" in complete.sent["system"].lower()


def test_a_proposal_is_cleaned_placed_and_marked_for_confirmation():
    out = propose()
    buckets = out["estimate"]["buckets"]
    names = [b["name"] for b in buckets]
    assert names[0] == "Mobilisation" and names[-1] == "Close-out"          # spine lines go to their own buckets
    assert "Execution-phase" in names                                           # plain hyphens, not U+2011
    lines = {x["name"]: x for b in buckets for x in b["lines"]}
    assert lines["Kick-off meeting"] in buckets[0]["lines"]
    assert lines["SOP updates"]["effort"] == {"C2": 8, "W1": 4}               # per unit, not 9 × per unit
    assert all(x["suggested"] for x in lines.values())
    assert [b["start_week"] for b in buckets] == [0, 1, 5]


def test_fields_are_kept_only_when_the_request_supports_them():
    inputs = propose()["inputs"]
    assert inputs["project_start"] == {"value": "2027-01-07", "source": "brief"}
    assert inputs["pricing"]["value"] == "fixed"
    assert inputs["project_title"]["value"].startswith("FDA 483")              # a field the assistant may compose
    assert "sign_by" not in inputs and "client_name" not in inputs


def test_a_draft_cannot_be_generated_until_suggested_hours_are_confirmed():
    out = propose()
    result = drafting.evaluate(drafting.load_template("project-sow"), drafting.load_register(),
                               drafting.Context("halcyra", TODAY, estimate=out["estimate"]), out["inputs"])
    fee = next(f for f in result["fields"] if f["name"] == "total_fee")
    assert not result["ready"] and "suggested hours to confirm" in fee["issue"]
    confirmed, changes = sow_assistant.apply(out["estimate"], [
        {"op": "confirm_hours", "bucket_id": "", "line_id": "", "text": "", "number": 0, "line": None}], rate_card())
    assert changes == ["Confirmed the hours on 4 lines"]
    assert not any(x["suggested"] for b in confirmed["buckets"] for x in b["lines"])


def test_operations_change_the_breakdown_and_report_what_they_did():
    est = propose()["estimate"]
    sop = next(x for b in est["buckets"] for x in b["lines"] if x["name"] == "SOP updates")
    ops = [
        {"op": "remove_line", "bucket_id": "", "line_id": sop["id"], "text": "", "number": 0, "line": None},
        {"op": "add_bucket", "bucket_id": "", "line_id": "", "text": "Training", "number": 2, "line": None},
        {"op": "add_line", "bucket_id": "training", "line_id": "", "text": "", "number": 0,
         "line": line("Training sessions", {"T1": 6}, qty=2, unit="session")},
        {"op": "add_line", "bucket_id": "nowhere", "line_id": "", "text": "", "number": 0, "line": line("Lost", {"C3": 1})},
        {"op": "set_discount", "bucket_id": "", "line_id": "", "text": "", "number": 90, "line": None},
    ]
    new, changes = sow_assistant.apply(est, ops, rate_card())
    names = [x["name"] for b in new["buckets"] for x in b["lines"]]
    assert "SOP updates" not in names and "Training sessions" in names and "Lost" not in names
    assert any("no bucket called" in c for c in changes)
    assert new["discount"] == rate_card()["max_discount"]                    # capped, whatever was asked


def test_an_update_that_keeps_the_hours_keeps_their_confirmation():
    est = propose()["estimate"]
    est, _ = sow_assistant.apply(est, [{"op": "confirm_hours", "bucket_id": "", "line_id": "", "text": "", "number": 0,
                                        "line": None}], rate_card())
    target = next(x for b in est["buckets"] for x in b["lines"] if x["name"] == "Analysis of each finding")
    renamed = line("Analysis of each observation", {"C3": 4, "C4": 1}, qty=7, unit="observation")
    new, _ = sow_assistant.apply(est, [{"op": "update_line", "bucket_id": "", "line_id": target["id"], "text": "",
                                        "number": 0, "line": renamed}], rate_card())
    changed = next(x for b in new["buckets"] for x in b["lines"] if x["id"] == target["id"])
    assert changed["name"] == "Analysis of each observation" and not changed["suggested"]
    more = renamed | {"hours_per_unit": [{"role": "C3", "hours": 6}]}
    new, _ = sow_assistant.apply(est, [{"op": "update_line", "bucket_id": "", "line_id": target["id"], "text": "",
                                        "number": 0, "line": more}], rate_card())
    assert next(x for b in new["buckets"] for x in b["lines"] if x["id"] == target["id"])["suggested"]


def test_files_are_read_as_text():
    doc = Document()
    doc.add_paragraph("Request for quotation: supplier audit of the Leeds site.")
    buf = io.BytesIO()
    doc.save(buf)
    assert "Leeds site" in sow_assistant.extract_text("rfq.docx", buf.getvalue())
    assert sow_assistant.extract_text("notes.txt", b"Two audit days in March.") == "Two audit days in March."
    with pytest.raises(sow_assistant.AssistantRefused):
        sow_assistant.extract_text("photo.png", base64.b64decode("iVBORw0KGgo="))


def test_rates_are_checked_before_they_are_saved():
    good = rates.validate({"currency": "GBP", "label": "PQP rates 2027", "hours_per_day": 7.5, "minimum_margin": 0.3,
                           "max_discount": 0.1, "travel_per_onsite_day": 500,
                           "roles": {"A3": {"name": "Lead auditor", "cost": 95, "rate": 210}}})
    assert good["roles"]["A3"]["rate"] == 210 and "standard" in good["profiles"]
    with pytest.raises(rates.RatesRefused) as e:
        rates.validate({"currency": "XYZ", "hours_per_day": 30, "minimum_margin": 0.3, "max_discount": 0.1,
                        "travel_per_onsite_day": 500, "roles": {"bad code": {"name": "", "cost": -1, "rate": 1}}})
    assert len(e.value.problems) >= 3
