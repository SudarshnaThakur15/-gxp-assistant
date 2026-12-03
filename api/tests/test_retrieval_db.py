"""Retrieval permission tests against the real database. Every change is rolled back.

    RUN_DB_TESTS=1 uv run pytest -q tests/test_retrieval_db.py

Skipped by default: they need the database and load the embedding model.
"""

import os

import pytest

from app.db import connect
from app.retrieval import retrieve

pytestmark = pytest.mark.skipif(not os.environ.get("RUN_DB_TESTS"), reason="set RUN_DB_TESTS=1 to run")

QUESTION = "What did the FDA observe about environmental monitoring investigations on line FF-1?"


def test_another_clients_superseded_document_is_never_named():
    with connect() as conn:
        try:
            # Kingsley's inspection observations become superseded (the trigger syncs its chunks).
            conn.execute("UPDATE documents SET status = 'superseded' WHERE code = 'INS-2026-002'")
            superseded_and_hidden = conn.execute(
                "SELECT count(*) FROM chunks WHERE status = 'superseded' AND client_id = 'ferrowmoor'").fetchone()[0]
            assert superseded_and_hidden > 0

            result = retrieve(conn, "consultant-halcyra", QUESTION)  # Bluefield only
            named = [x["document"] for x in result.excluded if x["document"]]
            hidden = [x["reason"] for x in result.excluded if x["document"] is None]
            assert not any("INS-2026-002" in d for d in named), named
            assert hidden and "not authorised" in hidden[0]
            assert all(h.code != "INS-2026-002" for h in result.hits)
        finally:
            conn.rollback()


def test_own_superseded_version_is_named():
    with connect() as conn:
        result = retrieve(conn, "consultant-halcyra",
                          "How quickly must the QP be told about a deviation that affects a batch awaiting certification?")
        conn.rollback()
    assert {"document": "SOP-QA-110 v1.0", "reason": "superseded"} in result.excluded


def test_two_named_documents_both_reach_the_answer_step():
    with connect() as conn:
        result = retrieve(conn, "consultant-halcyra", "Compare SOP-QA-110 and SOP-QA-120 on notification timelines.")
        conn.rollback()
    assert {"SOP-QA-110", "SOP-QA-120"} <= {h.code for h in result.hits}


def test_a_late_section_of_a_long_named_document_is_not_cut_off():
    with connect() as conn:  # US-CFR-211 has 60 sections; complaint files (211.198) is one of the last
        result = retrieve(conn, "consultant-ferrowmoor", "What does US-CFR-211 say about complaint files?")
        conn.rollback()
    assert any(h.section.startswith("211.198") for h in result.hits if h.code == "US-CFR-211")
