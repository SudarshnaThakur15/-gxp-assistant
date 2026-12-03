"""SOP drafts against the database: recording, the shared draft list and detail page, the Word file,
and the e-signature review. Every test runs in a transaction that is rolled back, so nothing is left
behind (no drafts, files, users or audit entries).

    RUN_DB_TESTS=1 uv run pytest -q tests/test_sop_db.py
"""

import io
import os
import shutil
from datetime import date

import pytest
from docx import Document

from app import drafting
from app.db import connect
from app.review import SignatureRefused, hash_password
from app.sop import engine

pytestmark = [pytest.mark.skipif(not os.environ.get("RUN_DB_TESTS"), reason="set RUN_DB_TESTS=1 to run"),
              pytest.mark.skipif(shutil.which("node") is None, reason="Node is needed for the ELK layout")]

TODAY = date(2026, 11, 26)
AUTHOR = "test-consultant-halcyra"
SIGNER, PASSWORD = "tmp-sop-signer", "a-test-password-123"


@pytest.fixture
def conn():
    with connect() as c:
        try:
            yield c
        finally:
            c.rollback()


def _ready_inputs():
    from tests.test_sop import accepted_defaults, layout_for
    answers = accepted_defaults("halcyra")
    layout = layout_for(engine.evaluate("QS-03", "halcyra", answers, today=TODAY)["procedure"])
    return answers, layout


def _signer(conn):
    conn.execute("""INSERT INTO users (id, name, title, role, tenant_id, client_ids, can_sign, teams, is_test,
                                       signing_password_hash)
                    VALUES (%s, 'Temporary Signer', 'Test signer', 'qa_manager', 'pqp', '{halcyra}', true, '{}',
                            true, %s)""", (SIGNER, hash_password(PASSWORD)))


def test_an_unfinished_sop_draft_is_refused_and_records_nothing(conn):
    before = conn.execute("SELECT max(seq) FROM audit_log").fetchone()[0]
    with pytest.raises(drafting.DraftRefused) as e:
        engine.generate(conn, AUTHOR, "QS-03", "halcyra", {}, None, today=TODAY)
    assert e.value.code == "not_ready" and e.value.issues
    assert conn.execute("SELECT max(seq) FROM audit_log").fetchone()[0] == before


def test_anyone_at_pqp_who_drafts_may_prepare_an_sop_for_any_client(conn):
    # the Kingsley consultant may prepare Bluefield's SOP; the read-only auditor may not
    assert engine.evaluate_for(conn, "test-consultant-ferrowmoor", "QS-03", "halcyra", {}, None)["client"] == "halcyra"
    with pytest.raises(drafting.DraftRefused) as e:
        engine.evaluate_for(conn, "pqp-auditor", "QS-03", "halcyra", {}, None)
    assert e.value.code == "not_allowed"


def test_generate_records_every_value_and_the_draft_joins_the_shared_list(conn):
    answers, layout = _ready_inputs()
    out = engine.generate(conn, AUTHOR, "QS-03", "halcyra", answers, layout, today=TODAY)
    assert out["number"].startswith("SOPD-2026-")
    payload = conn.execute("SELECT payload FROM audit_log WHERE seq = %s", (out["seq"],)).fetchone()[0]
    assert payload["kind"] == "sop" and payload["template"]["status"] == "sme_review"
    assert payload["answers"]["severity_scale"]["by"] == "client"
    assert payload["answers"]["markets"]["source"] == "register"
    assert payload["model_sha"] == layout["model_sha"] and payload["layout"] == layout
    listed = {d["seq"]: d for d in drafting.list_drafts(conn, AUTHOR)}
    assert listed[out["seq"]]["template"] == "QS-03" and listed[out["seq"]]["status"] == "pending_review"
    detail = drafting.draft_detail(conn, AUTHOR, out["seq"])
    assert detail["kind"] == "sop" and detail["template"]["unchanged"]
    kinds = {b["kind"] for b in detail["preview"]}
    assert {"notice", "steps", "diagram"} <= kinds
    assert drafting.draft_detail(conn, "test-consultant-ferrowmoor", out["seq"])["client_name"] == "Bluefield"  # all of PQP
    name, content = drafting.draft_file(conn, AUTHOR, out["seq"], "draft")
    doc = Document(io.BytesIO(content))
    header = "\n".join(p.text for p in doc.sections[0].header.paragraphs)
    assert engine.DRAFT_STAMP in header and "Not a compliance-ready document" in header
    assert name == out["filename"] and len(doc.inline_shapes) >= 1


def test_approval_issues_the_draft_without_making_it_an_approved_sop(conn):
    _signer(conn)
    answers, layout = _ready_inputs()
    seq = engine.generate(conn, AUTHOR, "QS-03", "halcyra", answers, layout, today=TODAY)["seq"]
    with pytest.raises(SignatureRefused):
        drafting.review_draft(conn, AUTHOR, seq, "approve", PASSWORD, None)  # nobody signs their own draft
    out = drafting.review_draft(conn, SIGNER, seq, "approve", PASSWORD, None)
    assert out["outcome"] == "approved" and "Temporary Signer" in out["signature"]
    review = conn.execute("SELECT payload FROM audit_log WHERE event_type = 'draft_review' AND "
                          "(payload ->> 'draft_seq')::bigint = %s", (seq,)).fetchone()[0]
    assert "as a draft SOP" in review["meaning"] and "Not a compliance-ready document" in review["meaning"]
    _, content = drafting.draft_file(conn, AUTHOR, seq, "approved")
    header = "\n".join(p.text for p in Document(io.BytesIO(content)).sections[0].header.paragraphs)
    assert engine.ISSUE_STAMP in header and "Not a compliance-ready document" in header
