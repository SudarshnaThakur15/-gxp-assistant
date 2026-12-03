"""Changes to an SOP's roles and steps made on the flowchart (app/sop/edits.py): a role added for the client,
a step given to another role, a step in the client's own words. No database, no AI.

    uv run pytest -q tests/test_sop_edits.py
"""

import json
import shutil
import subprocess

import pytest

from app.corpus import REPO_ROOT
from app.sop import edits, engine
from tests.test_sop_packs import TODAY, accepted

NODE = shutil.which("node")
needs_node = pytest.mark.skipif(NODE is None, reason="Node is needed for the ELK layout")

SPLIT = {"roles": [{"id": "c-qa2", "title": "QA2 (verification)"}],
         "assign": {"si.verify": "c-qa2"},
         "steps": [{"id": "x-review", "after": "si.report", "role": "c-qa2", "label": "Review the report",
                    "text": "Review the report for completeness before it is issued to the area."}]}


def run(type_id: str, client: str, changes, *, profile: dict | None = None, layout=None):
    base = accepted(type_id, client)["_answers"]
    answers = base if changes is None else base | {edits.KEY: {"value": changes, "by": "consultant"}}
    if profile is None:
        return engine.evaluate(type_id, client, answers, layout, today=TODAY), answers
    return engine.evaluate(type_id, client, answers, layout, today=TODAY, profile=profile), answers


def layout_for(procedure: dict) -> dict:
    out = subprocess.run([NODE, "--disable-warning=MODULE_TYPELESS_PACKAGE_JSON", "web/scripts/sop-layout.mjs"],
                         input=json.dumps(procedure), capture_output=True, text=True, cwd=REPO_ROOT, check=True)
    return json.loads(out.stdout)


def steps_of(result: dict) -> dict[str, tuple[str, str]]:
    return {i["step"]: (i["role"], "".join(s["text"] for s in i["segments"]))
            for b in result["preview"] if b["kind"] == "steps" for i in b["items"]}


def test_a_role_added_for_the_client_takes_a_step_and_gets_a_step_of_its_own():
    result, _ = run("AU-01", "ferrowmoor", SPLIT)
    lanes = [l["id"] for l in result["procedure"]["lanes"]]
    assert lanes == ["qa", "auditor", "c-qa2", "area"]            # next to the role its first step came from
    nodes = {n["id"]: n for n in result["procedure"]["nodes"]}
    assert nodes["si.verify"]["lane"] == "c-qa2" and nodes["si.verify"]["pack_lane"] == "qa"
    assert nodes["x-review"]["step"] == "5.2.4" and nodes["x-review"]["client"]
    steps = steps_of(result)
    assert steps["5.2.4"] == ("QA2 (verification)", "Review the report for completeness before it is issued to the area.")
    assert steps["5.3.3"][0] == "QA2 (verification)"
    assert steps["5.3.3"][1].startswith("Verify that the actions are completed")   # approved wording unchanged
    roles = {i["title"]: i["steps"] for b in result["preview"] if b["kind"] == "roles" for i in b["items"]}
    assert roles["QA2 (verification)"] == ["5.2.4", "5.3.3"] and "5.3.3" not in roles["Quality Assurance"]
    codes = [w["code"] for w in result["warnings"]]
    assert "E-01" in codes and "E-02" in codes                    # the reviewer sees both kinds of change
    assert [i["code"] for i in result["issues"]] == ["D-01"]      # only the layout, computed by the web tier


def test_the_changes_are_recorded_and_rebuild_the_same_procedure():
    result, _ = run("AU-01", "ferrowmoor", SPLIT)
    recorded = engine._recorded_answers(result)
    assert recorded[edits.KEY]["value"] == edits.normalise(SPLIT) and recorded[edits.KEY]["source"] == "answer"
    again = engine.evaluate("AU-01", "ferrowmoor", {k: {"value": v["value"], "by": v["by"]} for k, v in recorded.items()},
                            today=TODAY)
    assert again["procedure"]["model_sha"] == result["procedure"]["model_sha"]


@needs_node
def test_the_changed_procedure_lays_out_and_is_ready():
    first, answers = run("AU-01", "ferrowmoor", SPLIT)
    layout = layout_for(first["procedure"])
    result = engine.evaluate("AU-01", "ferrowmoor", answers, layout, today=TODAY)
    assert result["ready"], result["issues"]


def test_a_qualified_persons_step_stays_with_the_qualified_person():
    changes = {"roles": [{"id": "c-head", "title": "Head of Quality"}], "assign": {"rl.certify": "c-head"}, "steps": []}
    result, _ = run("RL-02", "ferrowmoor", changes)
    nodes = {n["id"]: n for n in result["procedure"]["nodes"]}
    assert nodes["rl.certify"]["lane"] == "qp"
    assert "c-head" not in [l["id"] for l in result["procedure"]["lanes"]]      # a role with no steps is not drawn
    assert any(w["code"] == "E-03" and "Qualified Person" in w["message"] for w in result["warnings"])
    assert [l["locked"] for l in result["procedure"]["lanes"] if l["id"] == "qp"] == [True]


def test_a_step_cannot_be_added_after_a_decision():
    changes = {"roles": [], "assign": {},
               "steps": [{"id": "x-after", "after": "si.accept", "role": "qa", "label": "Log it", "text": "Log the decision."}]}
    result, _ = run("AU-01", "ferrowmoor", changes)
    assert "x-after" not in {n["id"] for n in result["procedure"]["nodes"]}
    assert any(w["code"] == "E-03" for w in result["warnings"])


def test_the_client_profile_brings_back_the_last_changes_and_an_empty_answer_clears_them():
    profile = engine.packs.client_profile("ferrowmoor") | {edits.KEY: {"AU-01": SPLIT}}
    kept, _ = run("AU-01", "ferrowmoor", None, profile=profile)
    item = next(q for q in kept["questions"] if q["id"] == edits.KEY)
    assert item["source"] == "register" and "c-qa2" in [l["id"] for l in kept["procedure"]["lanes"]]
    cleared, _ = run("AU-01", "ferrowmoor", {"roles": [], "assign": {}, "steps": []}, profile=profile)
    assert "c-qa2" not in [l["id"] for l in cleared["procedure"]["lanes"]]
    other, _ = run("EV-01", "ferrowmoor", None, profile=profile)    # changes belong to one SOP type
    assert all(not l["client"] for l in other["procedure"]["lanes"])


@pytest.mark.parametrize("bad", [
    {"roles": [{"id": "QA2", "title": "QA2"}]},                                   # not a client role id
    {"roles": [{"id": "c-x", "title": ""}]},                                      # no title
    {"steps": [{"id": "x-a", "after": "si.report", "role": "qa", "label": "A", "text": ""}]},
    {"assign": {"si.verify": ["qa"]}},
    {"other": 1},
    "move 5.3.3 to QA2",
])
def test_malformed_changes_are_refused(bad):
    assert edits.problem(bad)


def test_a_placeholder_is_refused_in_the_clients_words():
    bad = {"steps": [{"id": "x-a", "after": "si.report", "role": "qa", "label": "TBD", "text": "TBD"}]}
    assert "placeholder" in edits.problem(bad)


def test_the_reviewer_reads_the_changes_in_words():
    text = edits.summary(edits.normalise(SPLIT), {"qa": "Quality Assurance"}, {"si.verify": "Verify completion"})
    assert text == ('Role added: QA2 (verification); "Verify completion" given to QA2 (verification); '
                    'Step added: "Review the report" (QA2 (verification))')
