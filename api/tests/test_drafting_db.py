"""Drafting against the database: client walls, numbering, recording, signature. Every test runs in a
transaction that is rolled back, so nothing is left behind (no drafts, files, users or audit entries).

    RUN_DB_TESTS=1 uv run pytest -q tests/test_drafting_db.py
"""

import io
import os
from datetime import date

import pytest
from docx import Document

from app import drafting
from app.db import connect
from app.review import SignatureRefused, hash_password

pytestmark = pytest.mark.skipif(not os.environ.get("RUN_DB_TESTS"), reason="set RUN_DB_TESTS=1 to run")

TODAY = date(2026, 11, 22)
AUTHOR = "test-consultant-halcyra"
SIGNER, PASSWORD = "tmp-draft-signer", "a-test-password-123"
TEMPLATE = drafting.load_template("audit-sow")
INPUTS = {
    "client_ref": {"value": "BLF-AUD-0142"},
    "site": {"value": "Ashford Biomanufacturing, Inc."},
    "audit_start": {"value": "2027-03-02"},
    "audit_end": {"value": "2027-03-03"},
    "audit_mode": {"value": "Onsite"},
    "audit_scope": {"value": "Requalification of fill and finish for BLF-201"},
    "sign_by": {"value": "2027-02-01"},
}


@pytest.fixture
def conn():
    with connect() as c:
        try:
            yield c
        finally:
            c.rollback()


def _signer(conn):
    conn.execute("""INSERT INTO users (id, name, title, role, tenant_id, client_ids, can_sign, teams, is_test,
                                       signing_password_hash)
                    VALUES (%s, 'Temporary Signer', 'Test signer', 'qa_manager', 'pqp', '{halcyra}', true, '{}',
                            true, %s)""", (SIGNER, hash_password(PASSWORD)))


def test_the_library_proposes_the_previous_audit_at_the_site(conn):
    result = drafting.evaluate_for(conn, AUTHOR, "audit-sow", "halcyra", INPUTS, TODAY)
    f = {x["name"]: x for x in result["fields"]}
    assert f["previous_audit"]["value"].startswith("AUD-2026-004")
    assert f["previous_audit"]["citation"]["doc"] == "AUD-2026-004"
    assert result["ready"], result["issues"]


def test_auditors_may_not_draft(conn):
    with pytest.raises(drafting.DraftRefused) as e:
        drafting.evaluate_for(conn, "pqp-auditor", "audit-sow", "halcyra", INPUTS, TODAY)
    assert e.value.code == "not_allowed"


def test_anyone_at_pqp_who_drafts_may_draft_for_any_client_in_the_library(conn):
    result = drafting.evaluate_for(conn, "test-consultant-ferrowmoor", "audit-sow", "halcyra", INPUTS, TODAY)
    assert {f["name"]: f["value"] for f in result["fields"]}["client_name"] == "Bluefield Therapeutics, Inc."


def test_a_client_added_in_the_app_gets_a_statement_of_work_with_its_details_asked(conn):
    from app.sop import workspace
    added = workspace.create_client(conn, AUTHOR, "Northwind Biologics Ltd", "Northwind")
    assert any(c["id"] == added["id"] for c in drafting.draftable_clients(conn, drafting.persona(conn, AUTHOR)))
    inputs = {"project_title": {"value": "Remediation"}, "project_objective": {"value": "Close the gaps."},
              "pricing": {"value": "fixed"}, "project_start": {"value": "2027-02-15"}, "sign_by": {"value": "2027-02-01"},
              "agreement": {"value": "standalone"}, "client_contact_name": {"value": "Ada Brook"},
              "client_contact_title": {"value": "Head of Quality"}, "client_contact_email": {"value": "ada@northwind.example"},
              "invoice_email": {"value": "ap@northwind.example"}, "ap_contact": {"value": "Accounts payable"},
              "client_signatory_name": {"value": "Ada Brook"}, "client_signatory_title": {"value": "Head of Quality"}}
    fields = {f["name"]: f for f in drafting.evaluate_for(conn, AUTHOR, "project-sow", added["id"], {}, TODAY)["fields"]}
    assert fields["client_name"]["value"] == "Northwind Biologics Ltd"
    assert fields["client_contact_email"]["issue"] == "Missing."   # not in the library: asked in the draft
    made = drafting.generate(conn, AUTHOR, "project-sow", added["id"], inputs, TODAY)
    assert "_Northwind_DRAFT" in made["filename"]
    detail = drafting.draft_detail(conn, "test-consultant-ferrowmoor", made["seq"])
    assert detail is not None and detail["client_name"] == "Northwind"


def test_an_unfinished_draft_is_refused_and_records_nothing(conn):
    before = conn.execute("SELECT max(seq) FROM audit_log").fetchone()[0]
    with pytest.raises(drafting.DraftRefused) as e:
        drafting.generate(conn, AUTHOR, "audit-sow", "halcyra", {}, TODAY)
    assert e.value.code == "not_ready" and e.value.issues
    assert conn.execute("SELECT max(seq) FROM audit_log").fetchone()[0] == before


def test_generate_numbers_records_and_stores_the_word_file(conn):
    first = drafting.generate(conn, AUTHOR, "audit-sow", "halcyra", INPUTS, TODAY)
    second = drafting.generate(conn, AUTHOR, "audit-sow", "halcyra", INPUTS, TODAY)
    n1, n2 = (int(x["number"].rsplit("-", 1)[1]) for x in (first, second))
    assert first["number"].startswith("SOW-2026-") and n1 >= 8 and n2 == n1 + 1  # SOW-2026-007 is in the library
    payload = conn.execute("SELECT payload FROM audit_log WHERE seq = %s", (first["seq"],)).fetchone()[0]
    assert payload["file_sha256"] == first["file_sha256"]
    assert payload["template"]["sha256"] == TEMPLATE["sha256"]
    sources = {f["name"]: f["source"] for f in payload["fields"]}
    assert sources["client_name"] == "register" and sources["total_fee"] == "calculated"
    name, content = drafting.draft_file(conn, AUTHOR, first["seq"], "draft")
    assert name == first["filename"]
    text = "\n".join(p.text for p in Document(io.BytesIO(content)).paragraphs)
    assert f"PQP reference {first['number']} · Client reference BLF-AUD-0142" in text
    assert drafting.draft_detail(conn, "test-consultant-ferrowmoor", first["seq"]) is not None  # anyone at PQP sees it
    assert drafting.draft_detail(conn, "pqp-auditor", first["seq"]) is not None              # and auditors read it


def test_signing_a_draft(conn):
    _signer(conn)
    seq = drafting.generate(conn, AUTHOR, "audit-sow", "halcyra", INPUTS, TODAY)["seq"]
    with pytest.raises(SignatureRefused) as e:
        drafting.review_draft(conn, SIGNER, seq, "approve", "wrong-password-1", None)
    assert e.value.code == "wrong_password"
    refused = conn.execute("SELECT payload FROM audit_log WHERE event_type = 'signature_refused' "
                           "ORDER BY seq DESC LIMIT 1").fetchone()[0]
    assert refused["draft_seq"] == seq
    with pytest.raises(ValueError):
        drafting.review_draft(conn, SIGNER, seq, "reject", PASSWORD, "")  # a rejection needs a reason

    out = drafting.review_draft(conn, SIGNER, seq, "approve", PASSWORD, None)
    assert out["outcome"] == "approved" and "Temporary Signer" in out["signature"]
    detail = drafting.draft_detail(conn, AUTHOR, seq)
    assert detail["status"] == "approved"
    name, content = drafting.draft_file(conn, AUTHOR, seq, "approved")
    assert name.endswith("_APPROVED.docx")
    header = Document(io.BytesIO(content)).sections[0].header.paragraphs
    assert header[0].text.endswith("\tAPPROVED") and "Temporary Signer" in header[1].text
    with pytest.raises(SignatureRefused) as e:
        drafting.review_draft(conn, SIGNER, seq, "approve", PASSWORD, None)
    assert e.value.code == "already_decided"


def test_nobody_signs_their_own_draft(conn):
    _signer(conn)
    conn.execute("UPDATE users SET client_ids = '{halcyra}' WHERE id = %s", (SIGNER,))
    seq = drafting.generate(conn, SIGNER, "audit-sow", "halcyra", INPUTS, TODAY)["seq"]
    with pytest.raises(SignatureRefused) as e:
        drafting.review_draft(conn, SIGNER, seq, "approve", PASSWORD, None)
    assert e.value.code == "own_question"


def test_rejection_can_be_revised_once_and_approved_as_a_new_version(conn):
    _signer(conn)
    original = drafting.generate(conn, AUTHOR, "audit-sow", "halcyra", INPUTS, TODAY)
    original_seq = original["seq"]
    with pytest.raises(drafting.DraftRefused, match="Only a rejected draft"):
        drafting.generate(conn, AUTHOR, "audit-sow", "halcyra", INPUTS, TODAY, revises=original_seq)

    drafting.review_draft(conn, SIGNER, original_seq, "reject", PASSWORD, "Correct the audit scope.")
    rejected = drafting.draft_detail(conn, AUTHOR, original_seq)
    assert rejected["can_revise"] and rejected["review"]["reason"] == "Correct the audit scope."
    assert not drafting.draft_detail(conn, SIGNER, original_seq)["can_revise"]
    with pytest.raises(drafting.DraftRefused) as denied:
        drafting.generate(conn, "test-consultant-ferrowmoor", "audit-sow", "halcyra",
                          INPUTS, TODAY, revises=original_seq)
    assert denied.value.code == "not_allowed"   # only the author revises, even though everyone at PQP sees it

    inputs = INPUTS | {"audit_scope": {"value": "Requalification of the manufacturing site"}}
    revision = drafting.generate(conn, AUTHOR, "audit-sow", "halcyra", inputs, TODAY, revises=original_seq)
    new_seq = revision["seq"]
    assert revision["number"] == original["number"]
    assert revision["filename"].endswith("_v2_DRAFT.docx")
    after = drafting.draft_detail(conn, AUTHOR, original_seq)
    assert after["status"] == "rejected" and after["file_sha256"] == original["file_sha256"]
    assert after["revised_by"] == new_seq and not after["can_revise"]
    detail = drafting.draft_detail(conn, AUTHOR, new_seq)
    assert detail["version"] == 2 and detail["revises"] == original_seq
    with pytest.raises(drafting.DraftRefused, match="A revision already exists"):
        drafting.generate(conn, AUTHOR, "audit-sow", "halcyra", inputs, TODAY, revises=original_seq)

    drafting.review_draft(conn, SIGNER, new_seq, "approve", PASSWORD, None)
    name, content = drafting.draft_file(conn, AUTHOR, new_seq, "approved")
    assert name.endswith("_v2_APPROVED.docx")
    assert "Document version 2" in Document(io.BytesIO(content)).sections[0].footer.paragraphs[0].text
