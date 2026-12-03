"""The knowledge pack library: versions, feedback, reference templates and SME decisions per region
(docs/knowledge-pack-library.md). Every test runs in a transaction that is rolled back.

    RUN_DB_TESTS=1 uv run pytest -q tests/test_library_db.py
"""

import copy
import os

import psycopg
import pytest

from app import library
from app.db import connect
from app.review import SignatureRefused, hash_password
from app.sop import engine

pytestmark = pytest.mark.skipif(not os.environ.get("RUN_DB_TESTS"), reason="set RUN_DB_TESTS=1 to run")

SME, OTHER, AUDITOR = "test-consultant-halcyra", "test-consultant-ferrowmoor", "pqp-auditor"
PASSWORD = "a-test-password-123"
QRM, SOW = "sop.QS-03", "tpl.audit-sow"
DOCX = b"PK\x03\x04" + b"0" * 64


@pytest.fixture
def conn():
    with connect() as c:
        try:
            c.execute("UPDATE users SET signing_password_hash = %s WHERE id = %s", (hash_password(PASSWORD), SME))
            yield c
        finally:
            c.rollback()


def test_the_library_lists_every_pack_with_its_regions_and_status(conn):
    packs = {p["id"]: p for p in library.library(conn, OTHER)}
    assert packs[QRM]["regions"] == ["EU", "GB", "US"] and packs[SOW]["regions"] == ["ALL"]
    assert set(packs[QRM]["status"].values()) <= {"in_review", "approved", "changes_requested"}
    assert "quality risk management" in packs[QRM]["search"]
    detail = library.pack_detail(conn, AUDITOR, QRM)     # auditors read the library
    assert not detail["can_act"] and detail["requirements"] and detail["questions"]
    annex1 = next(r for r in detail["requirements"] if r["source"] == "EU-GMP-ANX1")
    assert annex1["regions"] == ["EU", "GB"]               # PACK-06: region of each item
    assert next(i for i in detail["items"] if i["kind"] == "source" and i["id"] == "US-CFR-211")["regions"] == ["US"]


def test_feedback_is_tied_to_an_item_and_its_text_never_changes(conn):
    out = library.add_feedback(conn, SME, QRM, "question", "risk_levels", "Use the client's own words for the levels.",
                               "Low, medium and high risk")
    with pytest.raises(library.LibraryRefused):
        library.add_feedback(conn, SME, QRM, "question", "no_such_question", "x y", None)
    with pytest.raises(library.LibraryRefused):
        library.add_feedback(conn, AUDITOR, QRM, "pack", "whole", "Read-only people do not review", None)
    with pytest.raises(library.LibraryRefused):
        library.set_feedback_status(conn, OTHER, out["id"], "not_accepted", None, None)   # a reason is needed
    library.set_feedback_status(conn, OTHER, out["id"], "accepted", None, None)
    item = next(f for f in library.feedback(conn, QRM) if f["id"] == out["id"])
    assert item["status"] == "accepted" and item["item_label"].startswith("Which risk levels")
    with pytest.raises(psycopg.errors.RaiseException):
        conn.execute("UPDATE pack_feedback SET body = 'changed' WHERE id = %s", (out["id"],))


def test_a_reference_template_is_kept_until_deleted_with_a_reason(conn):
    with pytest.raises(library.LibraryRefused):   # only Word or PDF, and the content must match the type
        library.upload_reference(conn, SME, QRM, "notes.txt", "text/plain", b"hello", None)
    with pytest.raises(library.LibraryRefused):
        library.upload_reference(conn, SME, QRM, "fake.pdf", "application/pdf", DOCX, None)
    ref = library.upload_reference(conn, SME, QRM, "Model QRM SOP.docx",
                                   "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                                   DOCX, "Take its review section")
    name, _, content = library.open_reference(conn, OTHER, ref["id"])
    assert name == "Model QRM SOP.docx" and content == DOCX
    opened = conn.execute("SELECT count(*) FROM audit_log WHERE event_type = 'pack_reference_opened' "
                          "AND (payload ->> 'reference')::bigint = %s", (ref["id"],)).fetchone()[0]
    assert opened == 1
    with pytest.raises(library.LibraryRefused):
        library.delete_reference(conn, SME, ref["id"], "")
    library.delete_reference(conn, SME, ref["id"], "Improvement made in version 2")
    kept = next(r for r in library.references(conn, QRM) if r["id"] == ref["id"])
    assert kept["deleted_at"] and kept["sha256"] == ref["sha256"] and kept["delete_reason"]
    with pytest.raises(library.LibraryRefused):
        library.open_reference(conn, OTHER, ref["id"])
    with pytest.raises(psycopg.errors.RaiseException):
        conn.execute("DELETE FROM pack_references WHERE id = %s", (ref["id"],))


def test_an_sme_signs_per_region_and_drafts_lose_the_notice_only_when_every_region_is_approved(conn):
    version = library.ensure_version(conn, QRM)["version_no"]
    with pytest.raises(SignatureRefused):
        library.decide(conn, SME, QRM, version, ["GB"], "approved", "wrong-password", None)
    refused = conn.execute("SELECT count(*) FROM audit_log WHERE event_type = 'signature_refused' "
                           "AND payload ->> 'pack' = %s", (QRM,)).fetchone()[0]
    assert refused >= 1
    with pytest.raises(SignatureRefused):   # no signing password set
        library.decide(conn, OTHER, QRM, version, ["GB"], "approved", PASSWORD, None)
    signed = library.decide(conn, SME, QRM, version, ["GB", "EU"], "approved", PASSWORD, None)
    assert "Great Britain" in signed["signature"] and signed["regions"] == ["EU", "GB"]
    status = library.pack_detail(conn, SME, QRM)["status"]
    assert status["GB"] == "approved" and status["US"] == "in_review"
    approvals = library.approvals(conn, QRM, library._load(QRM)[1]["sha256"])
    gb_only = {"markets": {"value": ["GB"], "by": "client"}}
    gb_us = {"markets": {"value": ["GB", "US"], "by": "client"}}
    assert not any(b["kind"] == "notice" for b in engine.evaluate("QS-03", "halcyra", gb_only, approvals=approvals)["preview"])
    assert any(b["kind"] == "notice" for b in engine.evaluate("QS-03", "halcyra", gb_us, approvals=approvals)["preview"])


library_load = library._load


def _baseline(conn, monkeypatch) -> dict:
    """A version of QS-03 registered in this test's transaction from the current pack files, so the
    test does not depend on the versions the shared database already holds."""
    kind, pack = library_load(QRM)
    base = copy.deepcopy(pack) | {"sha256": library.hashlib.sha256(b"test baseline").hexdigest()}
    monkeypatch.setattr(library, "_load", lambda pid: (kind, base) if pid == QRM else library_load(pid))
    return library.ensure_version(conn, QRM)


def test_a_new_version_reopens_only_the_regions_whose_content_changed(conn, monkeypatch):
    v1 = _baseline(conn, monkeypatch)
    library.decide(conn, SME, QRM, v1["version_no"], ["GB", "EU", "US"], "approved", PASSWORD, None)
    kind, pack = library._load(QRM)
    us_change = copy.deepcopy(pack)
    us_change["sources"]["US-CFR-211"]["version"] = "eCFR, revised"   # content that applies to the US only
    us_change["sha256"] = "a" * 64
    monkeypatch.setattr(library, "_load", lambda pid: (kind, us_change) if pid == QRM else (kind, pack))
    v2 = library.ensure_version(conn, QRM)
    assert v2["version_no"] == v1["version_no"] + 1 and "United States" in v2["summary"]
    status = library.pack_detail(conn, SME, QRM)["status"]
    assert status == {"EU": "approved", "GB": "approved", "US": "in_review"}   # APP-04
    carried = library.pack_detail(conn, SME, QRM)["decisions"]["GB"]
    assert carried["carried_from"] == v1["version_no"]
    shared = copy.deepcopy(us_change)
    shared["sop"]["sections"][0]["blocks"][0]["p"] += " Shared wording changed."
    shared["sha256"] = "b" * 64
    monkeypatch.setattr(library, "_load", lambda pid: (kind, shared) if pid == QRM else (kind, pack))
    library.ensure_version(conn, QRM)
    assert set(library.pack_detail(conn, SME, QRM)["status"].values()) == {"in_review"}   # shared: every region
    with pytest.raises(SignatureRefused):   # only the current version can be decided
        library.decide(conn, SME, QRM, v1["version_no"], ["GB"], "approved", PASSWORD, None)


def test_the_worked_examples_use_the_fictional_client_in_each_region(conn):
    for region in ("GB", "US"):
        example = library.worked_example(conn, SME, QRM, region, None)
        assert example["kind"] == "sop" and "fictional" in example["note"]
        assert example["_result"]["approval"]["regions"] == [region]
    sow = library.worked_example(conn, SME, SOW, "ALL", None)
    assert sow["ready"], [f["name"] for f in sow["_result"]["fields"] if f.get("issue")]


# --- stage 2: comparing versions, documents to update, feedback against later changes -------------

def _new_version(monkeypatch, change) -> None:
    kind, pack = library._load(QRM)
    changed = copy.deepcopy(pack)
    change(changed)
    changed["sha256"] = library.hashlib.sha256(repr(sorted(changed["files"].items())).encode() + b"changed").hexdigest()
    monkeypatch.setattr(library, "_load", lambda pid: (kind, changed) if pid == QRM else library_load(pid))



def test_two_versions_compare_item_by_item_with_word_differences(conn, monkeypatch):
    v1 = library.ensure_version(conn, QRM)["version_no"]

    def change(p):
        block = next(b for s in p["sop"]["sections"] for b in s.get("blocks", []) if "Annex 1" in (b.get("p") or ""))
        block["p"] = block["p"].replace("contamination control strategy", "contamination control strategy (CCS)")
        p["questions"].append({"id": "new_question", "layer": "L6", "group": "Methods", "text": "A new question?",
                               "type": "bool", "required": False})
    _new_version(monkeypatch, change)
    v2 = library.ensure_version(conn, QRM)["version_no"]
    out = library.compare(conn, SME, QRM, v1, v2)
    by = {(c["kind"], c["change"]): c for c in out["changes"]}
    wording = by[("wording", "changed")]
    assert wording["regions"] == ["EU", "GB"] and wording["group"] == "Wording and sections"
    diff = wording["fields"][0]["diff"]
    assert {"op": "added", "text": "(CCS)"} in diff or any(d["op"] == "added" and "(CCS)" in d["text"] for d in diff)
    assert by[("question", "added")]["label"] == "A new question?"
    assert out["regions_changed"] == ["EU", "GB", "US"]   # the new question applies everywhere
    with pytest.raises(library.LibraryRefused):
        library.compare(conn, SME, QRM, v1, v1)


def test_a_document_needs_an_update_only_for_changes_approved_for_its_clients_regions(conn, monkeypatch):
    v1 = _baseline(conn, monkeypatch)
    library.decide(conn, SME, QRM, v1["version_no"], ["EU", "GB", "US"], "approved", PASSWORD, None)
    _new_version(monkeypatch, lambda p: p["sources"]["US-CFR-211"].update(version="eCFR, revised"))
    v2 = library.ensure_version(conn, QRM)
    gb_draft = {"kind": "sop", "template": {"id": "QS-03", "sha256": v1["sha256"]}, "approval": {"regions": ["GB"]}}
    us_draft = {"kind": "sop", "template": {"id": "QS-03", "sha256": v1["sha256"]}, "approval": {"regions": ["US"]}}
    assert library.update_for(conn, us_draft) is None          # v2 is not yet approved for the US
    library.decide(conn, SME, QRM, v2["version_no"], ["US"], "approved", PASSWORD, None)
    us = library.update_for(conn, us_draft, with_changes=True)
    assert us["from_version"] == v1["version_no"] and us["to_version"] == v2["version_no"]
    assert [c["id"] for c in us["changes"]] == ["US-CFR-211"]
    assert library.update_for(conn, gb_draft) is None          # nothing that applies to GB changed
    old = {"kind": "sop", "template": {"id": "QS-03", "sha256": "0" * 64}, "approval": {"regions": ["US"]}}
    assert "older than the library" in library.update_for(conn, old)["note"]


def test_feedback_shows_the_version_in_which_its_item_changed(conn, monkeypatch):
    v1 = library.ensure_version(conn, QRM)["version_no"]
    fb = library.add_feedback(conn, SME, QRM, "source", "US-CFR-211", "Cite the current eCFR date.", None)
    other = library.add_feedback(conn, SME, QRM, "question", "markets", "Fine as it is.", None)
    _new_version(monkeypatch, lambda p: p["sources"]["US-CFR-211"].update(version="eCFR, revised"))
    v2 = library.ensure_version(conn, QRM)["version_no"]
    changed = library.item_changes_since(conn, QRM, library.feedback(conn, QRM))
    assert changed[fb["id"]] == v2 and other["id"] not in changed and v2 == v1 + 1


# --- the audit pack and the core training topics (app/library_kinds.py) -----------------------------------

AUD, GX1 = "aud.audit", "trn.GX-01"


def test_the_audit_pack_and_training_topics_are_reviewed_like_any_pack(conn):
    from app.audits import scope
    packs = {p["id"]: p for p in library.library(conn, OTHER)}
    assert packs[AUD]["regions"] == ["ALL"] and packs[GX1]["doc_type"] == "Training topic"
    detail = library.pack_detail(conn, OTHER, AUD)
    targets = {(b["target"]["kind"], b["target"]["id"]) for b in detail["template"]["body"] if b["target"]}
    assert {("grade", "critical"), ("wording", "letter.capa_request"), ("site", "distributor")} <= targets
    assert [r["id"] for r in detail["requirements"]] == scope.config()["programme"]["basis"]
    out = library.add_feedback(conn, SME, AUD, "grade", "major", "Say what a combination of minors means.", None)
    assert next(f for f in library.feedback(conn, AUD) if f["id"] == out["id"])["item_label"] == "Major"
    name, data = library.example_docx(conn, OTHER, AUD, "ALL", None)
    assert name.endswith(".zip") and data[:2] == b"PK"
    example = library.worked_example(conn, OTHER, GX1, "ALL", None)
    assert example["preview"][0]["segments"][0]["text"] == "GMP and GDP awareness"
    assert library.example_docx(conn, OTHER, GX1, "ALL", None)[0].endswith(".pptx")


def _text_of_sheet(data: bytes, sheet: str) -> str:
    from app.audits import checklist
    return " ".join(str(v) for v in checklist._sheet_cells(data, sheet).values())


def _pptx_text(data: bytes) -> str:
    import io
    from pptx import Presentation
    return " ".join(sh.text_frame.text for s in Presentation(io.BytesIO(data)).slides for sh in s.shapes if sh.has_text_frame)


def test_approving_the_audit_pack_and_a_topic_removes_their_draft_notices(conn):
    from app.audits import scope
    from app.audits import service as audits
    from app.training import service as training
    draft = scope.notice()
    choice = dict(site_type="distributor", markets=["GB"], areas=[], qp_certification=False, client="", auditee="Example",
                  site="", reference="EX-1")
    assert audits.options(conn, SME)["notice"] == draft
    assert draft in _text_of_sheet(audits.checklist_file(conn, SME, **choice)[1], "Audit")
    assert "DRAFT · PENDING REVIEW" in _pptx_text(training.topic_file(conn, SME, "GX-01")[1])

    library.decide(conn, SME, AUD, library.ensure_version(conn, AUD)["version_no"], ["ALL"], "approved", PASSWORD, None)
    library.decide(conn, SME, GX1, library.ensure_version(conn, GX1)["version_no"], ["ALL"], "approved", PASSWORD, None)
    opts = audits.options(conn, SME)
    assert opts["status"] == "approved" and opts["notice"] == ""
    sheet = _text_of_sheet(audits.checklist_file(conn, SME, **choice)[1], "Checklist")
    audit_sheet = _text_of_sheet(audits.checklist_file(conn, SME, **choice)[1], "Audit")
    assert draft not in audit_sheet
    # a topic quoting a pack that is not approved for GB stays marked, and the notice says so
    held = library.current_approvals(conn, [f"sop.{t}" for t in ("QS-01", "DS-01")])
    for t in ("QS-01", "DS-01"):
        if not library.approved_for(held[f"sop.{t}"], ["GB"]):
            assert f"({t})  ·  pack not SME-approved" in sheet and "not yet approved by an SME" in audit_sheet
    deck = _pptx_text(training.topic_file(conn, SME, "GX-01")[1])
    assert "DRAFT · PENDING REVIEW" not in deck
    assert next(t for t in training.catalogue(conn, SME) if t["id"] == "GX-01")["status"] == "approved"
