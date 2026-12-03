"""The SOP drafting flow end to end, the way the web drives it: a consultant adds a client and starts an
SOP, sends two questions to the client, the client answers through its link, the consultant checks the
client's answers and generates the draft, a QP reviewer rejects it, the author revises it and the
reviewer approves it. Then the ways the steps could leak into each other: a client link or a stale tab
changing a generated SOP, and a consultant passing their own answer off as the client's.

Every test runs in a transaction that is rolled back, so nothing is left behind.

    RUN_DB_TESTS=1 uv run pytest -q tests/test_draft_flow_db.py
"""

import io
import os
import shutil
from datetime import date

import pytest
from docx import Document

from app import drafting
from app.db import connect
from app.review import hash_password
from app.sop import engine, workspace
from app.sop.pack import load_pack, load_profiles

pytestmark = [pytest.mark.skipif(not os.environ.get("RUN_DB_TESTS"), reason="set RUN_DB_TESTS=1 to run"),
              pytest.mark.skipif(shutil.which("node") is None, reason="Node is needed for the ELK layout")]

TODAY = date(2026, 11, 27)
CONSULTANT = "test-consultant-halcyra"
SIGNER, PASSWORD = "tmp-flow-signer", "a-test-password-123"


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
                    VALUES (%s, 'Flow Signer', 'Test signer', 'qa_manager', 'pqp', '{}', true, '{}', true, %s)""",
                 (SIGNER, hash_password(PASSWORD)))


def _profile_answers() -> dict:
    """The company facts a consultant types for a new client (Bluefield's, from the demo register)."""
    profile, out = load_profiles()["profiles"]["halcyra"], {}
    for q in load_pack("QS-03")["questions"]:
        value = profile
        for part in (q.get("profile") or "").split("."):
            value = value.get(part) if isinstance(value, dict) else None
        if q.get("profile") and value is not None:
            out[q["id"]] = {"value": value, "by": "consultant"}
    return out


def _payload(conn, seq: int) -> dict:
    return conn.execute("SELECT payload FROM audit_log WHERE seq = %s", (seq,)).fetchone()[0]


def _field(detail: dict, name: str) -> dict:
    return next(f for f in detail["fields"] if f["name"] == name)


def _ready_session(conn, client_id: str = "halcyra") -> str:
    from tests.test_sop import accepted_defaults
    sid = workspace.start_session(conn, CONSULTANT, "QS-03", client_id)
    workspace.save_answers(conn, CONSULTANT, sid, client_id, accepted_defaults("halcyra"))
    return sid


def _layout(conn, sid: str) -> dict:
    from tests.test_sop import layout_for
    view = workspace.session_view(conn, CONSULTANT, sid)
    assert not [i for i in view["issues"] if i["code"] != "D-01"], view["issues"]   # only the layout is missing
    return layout_for(view["procedure"])


def test_an_sop_goes_from_its_first_question_to_an_approved_draft(conn):
    from tests.test_sop import accepted_defaults
    _signer(conn)
    client = workspace.create_client(conn, CONSULTANT, "Flowtest Biologics Ltd", "Flowtest")
    sid = workspace.start_session(conn, CONSULTANT, "QS-03", client["id"])
    assert not workspace.session_view(conn, CONSULTANT, sid)["ready"]

    # the consultant gives everything except two company facts, which go to the client
    sent = ["owner_department", "review_interval"]
    given = {k: v for k, v in (_profile_answers() | accepted_defaults("halcyra")).items() if k not in sent}
    workspace.save_answers(conn, CONSULTANT, sid, client["id"], given)
    link = workspace.invite(conn, CONSULTANT, sid, client["id"], sent)

    # the client sees its name, the SOP's title and the two questions: nothing else of the SOP
    page = workspace.invitation_view(conn, link["token"])
    assert set(page) == {"client", "legal_name", "sop", "expires_at", "status", "questions"}
    assert [q["id"] for q in page["questions"]] == sent and page["client"] == "Flowtest"
    workspace.answer_invitation(conn, link["token"], {"owner_department": {"value": "Quality Unit", "by": "consultant"}})
    workspace.answer_invitation(conn, link["token"], {"review_interval": {"value": 2}})
    assert workspace.submit_invitation(conn, link["token"]) == {"status": "submitted"}
    view = workspace.session_view(conn, CONSULTANT, sid)
    assert view["invitation"]["status"] == "answered"
    owner = view["session"]["answers"]["owner_department"]
    assert owner == {"value": "Quality Unit", "by": "client", "note": workspace.CLIENT_NOTE}   # never "consultant"

    # the consultant checks the client's answers: they stay the client's, and say who checked them
    workspace.save_answers(conn, CONSULTANT, sid, client["id"], {
        q: {"value": view["session"]["answers"][q]["value"], "by": "client", "note": None, "checked": True} for q in sent})
    answers = workspace.session_view(conn, CONSULTANT, sid)["session"]["answers"]
    assert answers["owner_department"]["checked"] and answers["owner_department"]["by"] == "client"
    assert answers["owner_department"]["note"].startswith(workspace.CLIENT_NOTE) and "checked by" in answers["owner_department"]["note"]

    layout = _layout(conn, sid)
    first = workspace.generate(conn, CONSULTANT, sid, client["id"], layout, today=TODAY)
    assert sid not in {s["id"] for s in workspace.list_sessions(conn, CONSULTANT)}   # no longer in progress

    # the QP reviewer sees it waiting, with the signature's meaning exactly as it will be recorded
    detail = drafting.draft_detail(conn, SIGNER, first["seq"])
    assert detail["can_review"] and detail["status"] == "pending_review" and detail["client_name"] == "Flowtest"
    assert detail["kind"] == "sop" and detail["meanings"] == engine.MEANINGS and detail["template"]["unchanged"]
    assert _field(detail, "owner_department")["by"] == "client"
    roles = _field(detail, "roles")["display"]
    assert "R-" not in roles and "Decision maker" in roles   # role names, never their internal codes
    assert all(_field(detail, f["name"])["display"] in ("Yes", "No") for f in detail["fields"] if f["type"] == "bool")

    # rejected: only its author may revise it, from the answers that were given (not re-derived values)
    drafting.review_draft(conn, SIGNER, first["seq"], "reject", PASSWORD, "Confirm the severity wording with the client.")
    assert drafting.draft_detail(conn, CONSULTANT, first["seq"])["can_revise"]
    assert not drafting.draft_detail(conn, "test-consultant-ferrowmoor", first["seq"])["can_revise"]
    carried = {f["name"]: {"value": f["value"], "by": f["by"], "note": f["note"]}
               for f in drafting.draft_detail(conn, CONSULTANT, first["seq"])["fields"] if f["source"] == "answer"}
    second = engine.generate(conn, CONSULTANT, "QS-03", client["id"], carried, layout, revises=first["seq"], today=TODAY)
    assert second["number"] == first["number"] and _payload(conn, second["seq"])["version"] == 2
    provenance = lambda p: {k: (a["value"], a["source"], a["by"]) for k, a in p["answers"].items()}   # noqa: E731
    assert provenance(_payload(conn, second["seq"])) == provenance(_payload(conn, first["seq"]))
    assert drafting.draft_detail(conn, CONSULTANT, first["seq"])["revised_by"] == second["seq"]

    # approved: the file issued to the client is still a draft SOP, never an approved one
    out = drafting.review_draft(conn, SIGNER, second["seq"], "approve", PASSWORD, None)
    assert out["outcome"] == "approved"
    _, content = drafting.draft_file(conn, CONSULTANT, second["seq"], "approved")
    header = "\n".join(p.text for p in Document(io.BytesIO(content)).sections[0].header.paragraphs)
    assert engine.ISSUE_STAMP in header and "Not a compliance-ready document" in header


def test_a_revision_of_a_register_clients_sop_keeps_where_each_value_came_from(conn):
    # Bluefield's facts come from the register: a revision re-derives them, it does not turn them into
    # answers "given by the client"
    _signer(conn)
    sid = _ready_session(conn)
    first = workspace.generate(conn, CONSULTANT, sid, "halcyra", _layout(conn, sid), today=TODAY)
    recorded = _payload(conn, first["seq"])["answers"]
    assert {a["source"] for a in recorded.values()} >= {"answer", "register"}
    drafting.review_draft(conn, SIGNER, first["seq"], "reject", PASSWORD, "Recheck.")
    carried = {f["name"]: {"value": f["value"], "by": f["by"], "note": f["note"]}
               for f in drafting.draft_detail(conn, CONSULTANT, first["seq"])["fields"] if f["source"] == "answer"}
    second = engine.generate(conn, CONSULTANT, "QS-03", "halcyra", carried, _payload(conn, first["seq"])["layout"],
                             revises=first["seq"], today=TODAY)
    again = _payload(conn, second["seq"])["answers"]
    assert {k: (a["source"], a["by"]) for k, a in again.items()} == {k: (a["source"], a["by"]) for k, a in recorded.items()}


def test_once_generated_nothing_can_change_the_sops_answers(conn):
    sid = _ready_session(conn)
    link = workspace.invite(conn, CONSULTANT, sid, "halcyra", ["review_interval"])   # still open when generated
    out = workspace.generate(conn, CONSULTANT, sid, "halcyra", _layout(conn, sid), today=TODAY)
    before = workspace.session_view(conn, CONSULTANT, sid)["session"]["answers"]

    with pytest.raises(drafting.DraftRefused) as e:       # the client's link closed with the generation
        workspace.answer_invitation(conn, link["token"], {"review_interval": {"value": 9}})
    assert e.value.code == "closed"
    with pytest.raises(drafting.DraftRefused):
        workspace.submit_invitation(conn, link["token"])
    assert workspace.invitation_view(conn, link["token"])["status"] == "closed"
    assert workspace.session_view(conn, CONSULTANT, sid)["invitation"]["status"] == "expired"

    with pytest.raises(drafting.DraftRefused) as e:       # a stale tab, or a direct API call
        workspace.save_answers(conn, CONSULTANT, sid, "halcyra", {"review_interval": {"value": 9}})
    assert e.value.code == "conflict"
    with pytest.raises(drafting.DraftRefused):
        workspace.invite(conn, CONSULTANT, sid, "halcyra", ["review_interval"])
    with pytest.raises(drafting.DraftRefused) as e:
        workspace.generate(conn, CONSULTANT, sid, "halcyra", None, today=TODAY)
    assert e.value.code == "conflict"

    assert workspace.session_view(conn, CONSULTANT, sid)["session"]["answers"] == before
    view = workspace.session_view(conn, CONSULTANT, sid)
    assert view["session"]["draft_seq"] == out["seq"] and not view["session"]["can_edit"]


def test_a_consultant_cannot_pass_their_own_answer_off_as_the_clients_checked_answer(conn):
    sid = workspace.start_session(conn, CONSULTANT, "QS-03", "halcyra")
    # never sent to the client: "checked" is ignored, and nothing claims the client's link
    workspace.save_answers(conn, CONSULTANT, sid, "halcyra",
                           {"owner_department": {"value": "QA", "by": "client", "checked": True}})
    stored = workspace.session_view(conn, CONSULTANT, sid)["session"]["answers"]["owner_department"]
    assert "checked" not in stored and stored["note"] is None

    # sent and answered by the client, then changed while "checking": it is no longer the client's checked answer
    link = workspace.invite(conn, CONSULTANT, sid, "halcyra", ["owner_department"])
    workspace.answer_invitation(conn, link["token"], {"owner_department": {"value": "Quality Unit"}})
    workspace.save_answers(conn, CONSULTANT, sid, "halcyra",
                           {"owner_department": {"value": "Quality", "by": "client", "checked": True}})
    stored = workspace.session_view(conn, CONSULTANT, sid)["session"]["answers"]["owner_department"]
    assert "checked" not in stored and not (stored["note"] or "").startswith(workspace.CLIENT_NOTE)

    # nor can a consultant's change carry the note that only the client's link writes
    workspace.save_answers(conn, CONSULTANT, sid, "halcyra",
                           {"owner_department": {"value": "Quality", "by": "consultant", "note": workspace.CLIENT_NOTE}})
    assert workspace.session_view(conn, CONSULTANT, sid)["session"]["answers"]["owner_department"]["note"] is None


def test_the_sop_catalogue_endpoint_lists_every_type_and_the_client_library():
    # regression: the endpoint read a field the client library no longer returns, and the drafts page
    # silently offered no SOP at all
    from fastapi.testclient import TestClient

    from app.main import app
    with TestClient(app) as http:
        res = http.get("/sop/types", params={"persona": CONSULTANT})
        assert res.status_code == 200, res.text
        body = res.json()
        assert {t["id"] for t in body["types"]} >= {"QS-03", "EV-01"}
        assert {"halcyra", "ferrowmoor"} <= {c["id"] for c in body["clients"]}
        assert http.get("/sop/types", params={"persona": "pqp-auditor"}).json()["clients"] == []
