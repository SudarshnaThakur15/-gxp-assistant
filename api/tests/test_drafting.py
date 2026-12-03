"""Document drafting engine (app/drafting.py). No database, no AI.

    uv run pytest -q tests/test_drafting.py
"""

import io
from datetime import date

import pytest
from docx import Document

from app.drafting import (
    OTHER_SITE,
    Context,
    brief_supports,
    build_docx,
    evaluate,
    load_register,
    load_template,
    plain_text,
    read_brief,
    template_ids,
    template_problems,
)

TODAY = date(2026, 11, 22)
SOW = load_template("audit-sow")
REGISTER = load_register()
ASHFORD = "Ashford Biomanufacturing, Inc."
ENTERED = {
    "client_ref": {"value": "BLF-AUD-0142"},
    "site": {"value": ASHFORD},
    "audit_start": {"value": "2027-03-02"},
    "audit_end": {"value": "2027-03-03"},
    "audit_mode": {"value": "Onsite"},
    "audit_scope": {"value": "Requalification of fill and finish for BLF-201"},
    "sign_by": {"value": "2027-02-01"},
}


def run(inputs=None, client="halcyra", number=None, library=None):
    ctx = Context(client, TODAY, number, library or {})
    return evaluate(SOW, REGISTER, ctx, inputs or {})


def fields(result):
    return {f["name"]: f for f in result["fields"]}


def test_every_template_is_usable():
    assert template_ids()
    for tid in template_ids():
        assert template_problems(load_template(tid)) == [], tid


def test_register_values_are_prefilled_without_a_confirmation_step():
    f = fields(run())
    assert f["client_name"]["value"] == "Bluefield Therapeutics, Inc."
    assert f["client_name"]["source"] == "register"
    assert "issue" not in f["client_name"]
    assert f["agreement"]["value"] == "msa"


def test_invalid_brief_date_must_be_corrected_before_generation():
    result = run(ENTERED | {"audit_start": {"value": "2026-11-01", "source": "brief"}})
    field = fields(result)["audit_start"]
    assert field["source"] == "brief"
    assert field["issue"] == "The audit must start after today."


def test_draft_is_ready_when_required_fields_are_filled():
    assert not run()["ready"]
    result = run(ENTERED)
    assert result["ready"], result["issues"]


def test_fee_and_invoices_come_from_the_work_breakdown():
    result = run(ENTERED)
    f, est = fields(result), result["estimate"]
    assert f["audit_days"]["value"] == 2
    assert f["total_fee"]["value"] == est["totals"]["price"] > 0
    assert sum(p["amount"] for p in est["payments"]["rows"]) == f["total_fee"]["value"]
    assert f["draft_report_due"]["value"] == "2027-03-23"  # 14 working days after 3 March 2027
    assert f["final_report_due"]["value"] == "2027-04-02"


def test_the_fee_cannot_be_typed_over_only_the_work_breakdown_changes_it():
    result = run(ENTERED | {"total_fee": {"value": "20,000"}})
    assert result["ready"], result["issues"]
    f = fields(result)
    assert f["total_fee"]["source"] == "calculated" and f["total_fee"]["value"] == result["estimate"]["totals"]["price"]
    moved = fields(run(ENTERED | {"final_report_due": {"value": "2027-04-09"}}))["final_report_due"]
    assert moved["source"] == "override" and moved["calculated_value"] == "2027-04-02"


def test_the_browser_cannot_set_a_calculated_value_without_it_showing():
    f = fields(run(ENTERED | {"sow_number": {"value": "SOW-2026-001"}}, number="SOW-2026-008"))
    assert f["sow_number"]["value"] == "SOW-2026-008"


def test_a_replaced_register_value_is_the_persons_own_entry():
    f = fields(run(ENTERED | {"client_signatory_name": {"value": "Ana Torres"}}))
    assert f["client_signatory_name"]["source"] == "entered"
    assert f["client_signatory_name"]["register_value"] == "Dana Whitfield"
    assert "issue" not in f["client_signatory_name"]


@pytest.mark.parametrize("change, field, issue", [
    ({"audit_start": {"value": "2026-11-01"}}, "audit_start", "The audit must start after today."),
    ({"audit_end": {"value": "2027-03-01"}}, "audit_end", "The last day is before the first day."),
    ({"sign_by": {"value": "2027-03-05"}}, "sign_by", "The client must sign before the audit starts."),
    ({"client_ref": {"value": "AUD-000XXX"}}, "client_ref", "This looks like a placeholder. Replace it with the real value."),
    ({"audit_scope": {"value": "TBC"}}, "audit_scope", "This looks like a placeholder. Replace it with the real value."),
    ({"audit_start": {"value": "next week"}}, "audit_start", "Use a date like 2027-03-04."),
    ({"client_contact_email": {"value": "dana at halcyra"}}, "client_contact_email", "This is not an email address."),
    ({"site_address": {"value": ""}}, "site_address", "Missing."),
    ({"final_report_due": {"value": ""}}, "final_report_due", "Missing."),
    ({"site": {"value": "Somewhere"}}, "site", "Choose a site from the list."),
])
def test_checks_stop_a_wrong_or_unfinished_value(change, field, issue):
    result = run(ENTERED | change)
    assert not result["ready"]
    assert fields(result)[field]["issue"] == issue


def test_another_site_must_be_typed_in():
    result = run(ENTERED | {"site": {"value": OTHER_SITE}})
    f = fields(result)
    assert f["site_name"]["issue"] == "Missing." and f["site_address"]["issue"] == "Missing."
    typed = {"site_name": {"value": "Orrin Labs Ltd"}, "site_address": {"value": "Orrin House, Leeds, United Kingdom"}}
    assert run(ENTERED | {"site": {"value": OTHER_SITE}} | typed)["ready"]


def test_a_standalone_client_gets_the_standalone_clause_only():
    result = run(ENTERED | {"site": {"value": "Waldberg Glass GmbH"}}, client="ferrowmoor")
    text = " ".join(plain_text(result["preview"]))
    assert result["ready"], result["issues"]
    assert "stands on its own" in text and "Master" not in text
    assert "msa_reference" not in {i["field"] for i in result["issues"]}


def test_library_value_is_prefilled_and_can_be_edited_or_cleared():
    proposal = {"previous_audit": {"value": "AUD-2026-004, GMP audit of Ashford Biomanufacturing",
                                   "citation": {"doc": "AUD-2026-004", "version": "1.0", "section": None}}}
    result = run(ENTERED, library=proposal)
    assert result["ready"]
    assert fields(result)["previous_audit"]["citation"]["doc"] == "AUD-2026-004"
    assert "Previous PQP audit at this site: AUD-2026-004" in " ".join(plain_text(result["preview"]))
    for omission in ({"value": ""}, {"dismissed": True}):
        result = run(ENTERED | {"previous_audit": omission}, library=proposal)
        assert result["ready"] and "Previous PQP audit" not in " ".join(plain_text(result["preview"]))
        assert fields(result)["previous_audit"]["dismissed"]
    result = run(ENTERED | {"previous_audit": {"value": "Client reported a 2025 audit."}}, library=proposal)
    edited = fields(result)["previous_audit"]
    assert edited["source"] == "entered" and "citation" not in edited
    assert "Client reported a 2025 audit." in " ".join(plain_text(result["preview"]))


def test_a_ready_draft_has_no_unfilled_gap_and_the_word_file_says_exactly_the_preview():
    result = run(ENTERED, number="SOW-2026-008")
    gaps = [s for b in result["preview"] for s in _segments(b) if s.get("field") and not s.get("filled")]
    assert gaps == []
    content = build_docx(result["preview"], stamp="DRAFT · PENDING REVIEW", footer="f", title="t", author="a")
    doc = Document(io.BytesIO(content))
    words = "\n".join([p.text for p in doc.paragraphs]
                      + [c.text for t in doc.tables for row in t.rows for c in row.cells])
    for line in plain_text(result["preview"]):
        assert line in words, line
    assert doc.sections[0].header.paragraphs[0].text.endswith("\tDRAFT · PENDING REVIEW")


def test_fixed_wording_is_never_changed_by_field_values():
    a = plain_text(run(ENTERED)["preview"])
    b = plain_text(run(ENTERED | {"audit_scope": {"value": "Audit of cold chain storage"}})["preview"])
    changed = [(x, y) for x, y in zip(a, b) if x != y]
    # the scope appears in the summary and the audit table, and nowhere else changes
    assert len(a) == len(b) and len(changed) == 2 and all("cold chain" in y for _, y in changed)


def _segments(block):
    if block["kind"] == "table":
        return [s for row in [block["header"], *block["rows"]] for c in row for s in c]
    if block["kind"] == "bullets":
        return [s for i in block["items"] for s in i]
    if block["kind"] == "signatures":
        return [s for p in block["parties"] for v in p.values() for s in v]
    if block["kind"] == "grid":   # built from the work breakdown, not from field gaps
        return []
    return block["segments"]


# --- quick mode: the AI may only copy what the brief says ------------------------------

BRIEF = "Bluefield wants Ashford audited onsite on 2 and 3 March, ref BLF-AUD-0142, requalification of fill and finish."


def test_brief_values_are_checked_against_the_brief():
    by = SOW["by_name"]
    sites = [s["name"] for s in REGISTER["clients"]["halcyra"]["sites"]]
    assert brief_supports(by["client_ref"], "BLF-AUD-0142", BRIEF, sites)
    assert not brief_supports(by["client_ref"], "BLF-AUD-0143", BRIEF, sites)
    assert brief_supports(by["audit_start"], "2027-03-02", BRIEF, sites)
    assert not brief_supports(by["audit_start"], "2027-04-02", BRIEF, sites)
    assert brief_supports(by["audit_mode"], "Onsite", BRIEF, sites)
    assert not brief_supports(by["audit_mode"], "Virtual", BRIEF, sites)
    assert brief_supports(by["site"], ASHFORD, BRIEF, sites)
    assert not brief_supports(by["site"], "Riverside Cold Chain Ltd", BRIEF, sites)


def test_read_brief_prefills_only_supported_values():
    def fake_llm(system, user, schema, name, max_output_tokens):
        assert "2026-11-22" in user and BRIEF in user
        return ({"client_ref": "BLF-AUD-0142", "site": ASHFORD, "audit_start": "2027-03-02",
                 "audit_end": "2027-03-03", "audit_mode": "Onsite", "audit_scope": "Requalification of fill and finish",
                 "sign_by": "2027-02-15"},  # invented: the brief gives no sign-by date
                {"model": "fake"})

    out = read_brief(SOW, REGISTER, "halcyra", BRIEF, TODAY, fake_llm)
    assert set(out["read"]) == {"client_ref", "site", "audit_start", "audit_end", "audit_mode", "audit_scope"}
    assert [d["field"] for d in out["dropped"]] == ["sign_by"]
    f = fields(run(out["inputs"]))
    assert f["client_ref"]["source"] == "brief"
    assert "issue" not in f["client_ref"]


def test_a_short_site_name_from_the_brief_means_the_register_site():
    def fake_llm(system, user, schema, name, max_output_tokens):
        return ({"client_ref": "", "site": "Ashford", "audit_start": "", "audit_end": "", "audit_mode": "",
                 "audit_scope": "requalification of fill and finish.", "sign_by": ""}, {})

    out = read_brief(SOW, REGISTER, "halcyra", BRIEF, TODAY, fake_llm)
    assert out["inputs"]["site"] == {"value": ASHFORD, "source": "brief"}
    assert "site_name" not in out["inputs"]  # name and address then come from the register
    assert out["inputs"]["audit_scope"]["value"] == "requalification of fill and finish"
