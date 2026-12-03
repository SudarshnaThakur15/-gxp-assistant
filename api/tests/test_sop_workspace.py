"""SOPs for any client: the client library, SOPs in progress, invitations, and the rules that keep one
client's answers out of another client's SOP. Every test runs in a transaction that is rolled back.

    RUN_DB_TESTS=1 uv run pytest -q tests/test_sop_workspace.py
"""

import os
import shutil

import psycopg
import pytest

from app import drafting
from app.db import connect
from app.sop import workspace
from app.sop.pack import load_pack, load_profiles

pytestmark = pytest.mark.skipif(not os.environ.get("RUN_DB_TESTS"), reason="set RUN_DB_TESTS=1 to run")

CREATOR, COLLEAGUE, AUDITOR = "test-consultant-halcyra", "test-consultant-ferrowmoor", "pqp-auditor"


@pytest.fixture
def conn():
    with connect() as c:
        try:
            yield c
        finally:
            c.rollback()


def _new(conn, legal="Northwind Biologics Ltd", short="Northwind"):
    return workspace.create_client(conn, CREATOR, legal, short)


def _profile_answers(source: str = "halcyra") -> dict:
    """Answers to the profile questions, as a consultant would type them for a new client."""
    profile = load_profiles()["profiles"][source]
    out = {}
    for q in load_pack("QS-03")["questions"]:
        value = profile
        for part in (q.get("profile") or "").split("."):
            value = value.get(part) if isinstance(value, dict) else None
        if q.get("profile") and value is not None:
            out[q["id"]] = {"value": value, "by": "consultant"}
    return out


def _value(view: dict, qid: str):
    return next(q for q in view["questions"] if q["id"] == qid)["value"]


def test_one_person_adds_a_client_and_it_can_be_used_straight_away(conn):
    client = _new(conn)
    assert client["status"] == "confirmed" and client["source"] == "library"
    assert client["confirmed_by"] == CREATOR   # no second PQP person is needed (decision 11, revised)
    listed = {c["id"]: c for c in workspace.library(conn, drafting.persona(conn, COLLEAGUE))}
    assert client["id"] in listed and "halcyra" in listed   # the demo clients stay listed
    with pytest.raises(drafting.DraftRefused) as e:
        _new(conn, "NORTHWIND  biologics ltd", "NW")
    assert e.value.code == "exists"
    with pytest.raises(drafting.DraftRefused) as e:
        workspace.create_client(conn, AUDITOR, "Other Co", "Other")
    assert e.value.code == "not_allowed"


def test_anyone_at_pqp_may_prepare_an_sop_for_any_client(conn):
    # the Kingsley consultant prepares one for Bluefield, whose engagement they are not on
    sid = workspace.start_session(conn, COLLEAGUE, "QS-03", "halcyra")
    view = workspace.session_view(conn, COLLEAGUE, sid)
    assert view["client_record"]["short_name"] == "Bluefield" and view["session"]["can_edit"]


def test_an_answer_is_refused_unless_it_is_for_the_sessions_client(conn):
    a = workspace.start_session(conn, CREATOR, "QS-03", "halcyra")
    b = workspace.start_session(conn, CREATOR, "QS-03", "ferrowmoor")
    scale = [{"rating": 1, "label": "Low", "description": "Bluefield's own wording"}]
    with pytest.raises(drafting.DraftRefused) as e:   # the screen shows Kingsley, the session is Bluefield's
        workspace.save_answers(conn, CREATOR, a, "ferrowmoor", {"severity_scale": {"value": scale}})
    assert e.value.code == "wrong_client" and "Bluefield" in str(e.value)
    assert workspace.session_view(conn, CREATOR, a)["session"]["answers"] == {}
    workspace.save_answers(conn, CREATOR, a, "halcyra", {"review_interval": {"value": 5, "by": "client"}})
    assert _value(workspace.session_view(conn, CREATOR, a), "review_interval") == 5
    assert _value(workspace.session_view(conn, CREATOR, b), "review_interval") == 3   # Kingsley's own profile
    with pytest.raises(drafting.DraftRefused):
        workspace.save_answers(conn, CREATOR, a, "halcyra", {"not_a_question": {"value": 1}})


def test_a_session_never_changes_client(conn):
    sid = workspace.start_session(conn, CREATOR, "QS-03", "halcyra")
    with pytest.raises(psycopg.errors.RaiseException):
        conn.execute("UPDATE sop_sessions SET client_id = 'ferrowmoor' WHERE id = %s", (sid,))


def test_the_client_answers_only_what_was_sent_and_then_sees_that_pqp_prepares_the_sop(conn):
    client = _new(conn)
    sid = workspace.start_session(conn, CREATOR, "QS-03", client["id"])
    with pytest.raises(drafting.DraftRefused):
        workspace.invite(conn, CREATOR, sid, client["id"], ["no_such_question"])
    link = workspace.invite(conn, CREATOR, sid, client["id"], ["owner_department", "review_interval"])
    view = workspace.invitation_view(conn, link["token"])
    assert view["status"] == "open" and view["client"] == "Northwind"
    assert [q["id"] for q in view["questions"]] == ["owner_department", "review_interval"]
    with pytest.raises(drafting.DraftRefused):   # not sent: refused
        workspace.answer_invitation(conn, link["token"], {"sites": {"value": "Everywhere"}})
    workspace.answer_invitation(conn, link["token"], {"owner_department": {"value": "Quality", "by": "consultant"}})
    with pytest.raises(drafting.DraftRefused) as e:   # still a question to answer
        workspace.submit_invitation(conn, link["token"])
    assert e.value.code == "not_ready"
    workspace.answer_invitation(conn, link["token"], {"review_interval": {"value": 2}})
    assert workspace.submit_invitation(conn, link["token"]) == {"status": "submitted"}
    after = workspace.invitation_view(conn, link["token"])
    assert after["status"] == "submitted" and after["questions"] == []
    with pytest.raises(drafting.DraftRefused) as e:
        workspace.answer_invitation(conn, link["token"], {"review_interval": {"value": 9}})
    assert e.value.code == "closed"
    answers = workspace.session_view(conn, CREATOR, sid)["session"]["answers"]
    assert answers["owner_department"]["by"] == "client" and answers["owner_department"]["note"] == workspace.CLIENT_NOTE
    entry = conn.execute("SELECT payload FROM audit_log WHERE event_type = 'sop_client_answers' ORDER BY seq DESC LIMIT 1").fetchone()[0]
    assert entry["session"] == sid and entry["answers"]["review_interval"] == 2
    with pytest.raises(drafting.DraftRefused):
        workspace.invitation_view(conn, "x" * 43)


def test_a_link_stops_working_after_24_hours_and_a_new_link_replaces_the_old(conn):
    sid = workspace.start_session(conn, CREATOR, "QS-03", "halcyra")
    first = workspace.invite(conn, CREATOR, sid, "halcyra", ["sites"])
    second = workspace.invite(conn, CREATOR, sid, "halcyra", ["sites"])
    assert workspace.invitation_view(conn, first["token"])["status"] == "expired"
    conn.execute("UPDATE sop_invitations SET expires_at = now() - interval '1 minute' WHERE session_id = %s", (sid,))
    assert workspace.invitation_view(conn, second["token"])["status"] == "expired"
    with pytest.raises(drafting.DraftRefused) as e:
        workspace.answer_invitation(conn, second["token"], {"sites": {"value": "Head office"}})
    assert e.value.code == "closed"


@pytest.mark.skipif(shutil.which("node") is None, reason="Node is needed for the ELK layout")
def test_the_person_who_added_a_client_generates_its_sop_and_its_profile_is_kept(conn):
    from tests.test_sop import accepted_defaults, layout_for
    client = _new(conn)
    sid = workspace.start_session(conn, CREATOR, "QS-03", client["id"])
    answers = accepted_defaults("halcyra") | _profile_answers()
    workspace.save_answers(conn, CREATOR, sid, client["id"], answers)
    view = workspace.session_view(conn, CREATOR, sid)
    assert not any(i["code"] == "C-01" for i in view["issues"])
    layout = layout_for(view["procedure"])
    out = workspace.generate(conn, CREATOR, sid, client["id"], layout)
    assert out["seq"]
    saved = workspace.client_record(conn, client["id"])["profile"]
    assert saved["roles"]["R-DM"] == "Director of Quality Assurance" and saved["systems"]["qrm"]
    event = conn.execute("SELECT payload FROM audit_log WHERE event_type = 'sop_client_profile_saved' "
                         "ORDER BY seq DESC LIMIT 1").fetchone()[0]
    assert event["client"] == client["id"] and event["draft"] == out["seq"]
    # the next SOP for this client, whoever prepares it, starts from that profile
    later = workspace.session_view(conn, COLLEAGUE, workspace.start_session(conn, COLLEAGUE, "QS-03", client["id"]))
    owner = next(q for q in later["questions"] if q["id"] == "owner_department")
    assert owner["value"] == "Quality Assurance" and owner["source"] == "register"



@pytest.mark.skipif(shutil.which("node") is None, reason="Node is needed for the ELK layout")
def test_changes_to_roles_and_steps_are_recorded_and_kept_in_the_clients_profile(conn):
    from app.sop import edits
    from tests.test_sop import accepted_defaults, layout_for
    client = _new(conn)
    sid = workspace.start_session(conn, CREATOR, "QS-03", client["id"])
    changes = {"roles": [{"id": "c-risk-analyst", "title": "Risk analyst"}], "assign": {"qrm.background": "c-risk-analyst"},
               "steps": [{"id": "x-log", "after": "qrm.request", "role": "init", "label": "Log the request",
                          "text": "Log the request in the risk register."}]}
    workspace.save_answers(conn, CREATOR, sid, client["id"], accepted_defaults("halcyra") | _profile_answers()
                           | {edits.KEY: {"value": changes, "by": "consultant"}})
    view = workspace.session_view(conn, CREATOR, sid)
    assert view["procedure"]["edits"] == edits.normalise(changes)
    assert edits.KEY not in {q["id"] for q in view["questions"]}       # edited on the flowchart, not asked
    out = workspace.generate(conn, CREATOR, sid, client["id"], layout_for(view["procedure"]))
    draft = conn.execute("SELECT payload FROM audit_log WHERE seq = %s", (out["seq"],)).fetchone()[0]
    assert draft["answers"][edits.KEY]["value"] == edits.normalise(changes)
    assert {w["code"] for w in draft["warnings"]} >= {"E-01", "E-02"}
    profile = workspace.client_record(conn, client["id"])["profile"]
    assert profile[edits.KEY]["QS-03"] == edits.normalise(changes)
    assert profile["client_roles"] == {"c-risk-analyst": {"title": "Risk analyst"}}
    later = workspace.session_view(conn, COLLEAGUE, workspace.start_session(conn, COLLEAGUE, "QS-03", client["id"]))
    assert later["procedure"]["edits"] == edits.normalise(changes)   # back from the profile, applied once its steps exist
    assert later["procedure"]["client_roles"] == [{"id": "c-risk-analyst", "title": "Risk analyst"}]


def test_a_client_link_cannot_change_roles_and_steps(conn):
    from app.sop import edits
    sid = workspace.start_session(conn, CREATOR, "QS-03", "halcyra")
    link = workspace.invite(conn, CREATOR, sid, "halcyra", ["sites"])
    with pytest.raises(drafting.DraftRefused):
        workspace.answer_invitation(conn, link["token"], {edits.KEY: {"value": {"roles": [], "assign": {}, "steps": []}}})
