"""SOP drafting engine (app/sop): packs, rules, procedure model, diagram, Word. No database, no AI.

    uv run pytest -q tests/test_sop.py

The flowchart layout is computed by the web tier's ELK module; these tests run the same code through
`node web/scripts/sop-layout.mjs` (skipped when Node is not installed).
"""

import copy
import io
import itertools
import json
import shutil
import subprocess
from datetime import date

import pytest
from docx import Document

from app.corpus import REPO_ROOT
from app.sop import conditions, diagram, engine, pack_check, word
from app.sop.pack import load_pack
from app.sop.text import plain

TODAY = date(2026, 11, 26)
NODE = shutil.which("node")
needs_node = pytest.mark.skipif(NODE is None, reason="Node is needed for the ELK layout")


def accepted_defaults(client: str) -> dict:
    """The client accepts every offered default (what a consultant records after a workshop)."""
    first = engine.evaluate("QS-03", client, {}, today=TODAY)
    return {q["id"]: {"value": q["default"]["value"], "by": "client", "note": "workshop"}
            for q in first["questions"] if q.get("default") and q["default"]["mode"] == "offer" and q["visible"]}


def layout_for(procedure: dict) -> dict:
    out = subprocess.run([NODE, "--disable-warning=MODULE_TYPELESS_PACKAGE_JSON", "web/scripts/sop-layout.mjs"],
                         input=json.dumps(procedure), capture_output=True, text=True, cwd=REPO_ROOT, check=True)
    return json.loads(out.stdout)


def ready(client: str, answers: dict | None = None) -> tuple[dict, dict, dict]:
    answers = answers or accepted_defaults(client)
    model = engine.evaluate("QS-03", client, answers, today=TODAY)["procedure"]
    layout = layout_for(model)
    return engine.evaluate("QS-03", client, answers, layout, today=TODAY), answers, layout


# --- conditions -------------------------------------------------------------------------------

def test_conditions_are_false_for_unknown_facts_and_never_raise():
    scope = {"answers": {"markets": ["GB", "US"], "levels": [{"route": "embedded"}], "n": 3}, "rules": {}}
    assert conditions.holds({}, scope) and conditions.holds(None, scope)
    assert conditions.holds({"includes_any": ["answers.markets", ["EU", "GB"]]}, scope)
    assert not conditions.holds({"includes": ["answers.markets", "EU"]}, scope)
    assert conditions.holds({"includes_row": ["answers.levels", "route", "embedded"]}, scope)
    assert conditions.holds({"all": [{"gte": ["answers.n", 3]}, {"not": {"eq": ["answers.n", 4]}}]}, scope)
    assert not conditions.holds({"eq": ["answers.missing", None]}, scope)   # unknown is never equal
    assert not conditions.holds({"ne": ["answers.missing", "x"]}, scope)    # nor different
    assert not conditions.holds({"exists": "rules.flag"}, scope)
    assert conditions.problems({"eq": ["markets", "GB"]})                    # a path needs its root
    assert conditions.problems({"maybe": ["answers.x", 1]})


# --- the pack ---------------------------------------------------------------------------------

def test_the_pack_passes_its_checks_quotes_included():
    problems, notes = pack_check.check("QS-03")
    assert problems == []
    assert any("FDA-Q9R1" in n for n in notes)  # no corpus copy: reported, not hidden
    assert not any("EU-GMP-CH1" in n for n in notes)  # in the corpus: its quotes are machine-checked


def test_a_misquoted_requirement_is_caught(monkeypatch):
    pack = copy.deepcopy(load_pack("QS-03"))
    pack["requirements"]["Q9R1-4.6-frequency"]["quote"] = "The frequency of any review should be fixed at one year."
    monkeypatch.setattr(pack_check, "load_pack", lambda _: pack)
    monkeypatch.setattr(pack_check.engine, "evaluate", lambda *a, **k: {"issues": [], "questions": []})
    problems, _ = pack_check.check("QS-03")
    assert any("Q9R1-4.6-frequency" in p and "not found word for word" in p for p in problems)


def test_the_claim_that_part_211_has_no_risk_provision_is_checked(monkeypatch):
    pack = copy.deepcopy(load_pack("QS-03"))
    pack["sources"]["US-CFR-211"]["absent"] = ["complaint"]  # Part 211 does mention complaints
    monkeypatch.setattr(pack_check, "load_pack", lambda _: pack)
    monkeypatch.setattr(pack_check.engine, "evaluate", lambda *a, **k: {"issues": [], "questions": []})
    problems, _ = pack_check.check("QS-03")
    assert any("claimed absent" in p for p in problems)


# --- the questionnaire and rules ----------------------------------------------------------------

def test_policy_defaults_are_offered_never_applied():
    result = engine.evaluate("QS-03", "halcyra", {}, today=TODAY)
    q = {x["id"]: x for x in result["questions"]}
    assert q["severity_scale"]["value"] is None and q["severity_scale"]["default"]["mode"] == "offer"
    assert q["severity_scale"]["issue"].startswith("Accept the suggested answer")
    assert q["markets"]["source"] == "register" and q["markets"]["by"] == "client"
    assert q["include_availability"]["source"] == "rule" and q["include_availability"]["value"] is False
    assert not result["ready"]


def test_a_policy_decision_given_by_a_consultant_is_flagged_for_the_client():
    answers = accepted_defaults("halcyra")
    answers["tools"] = {"value": ["fmea"], "by": "consultant"}
    result = engine.evaluate("QS-03", "halcyra", answers, today=TODAY)
    flagged = [w for w in result["warnings"] if w["where"] == "tools"]
    assert flagged and "confirm with the client" in flagged[0]["message"]


def test_rules_follow_the_client_profile():
    bluefield = engine.evaluate("QS-03", "halcyra", accepted_defaults("halcyra"), today=TODAY)["rules"]
    kingsley = engine.evaluate("QS-03", "ferrowmoor", accepted_defaults("ferrowmoor"), today=TODAY)["rules"]
    assert "EU-GMP-ANX1" not in bluefield["cite"] and "EU-GMP-ANX1" in kingsley["cite"]      # sterile manufacture
    assert "EU-GMP-ANX16" not in bluefield["cite"] and "EU-GMP-ANX16" in kingsley["cite"]    # QP at the site
    assert kingsley["flags"]["availability_default"] and not bluefield["flags"]["availability_default"]


def test_a_us_only_client_gets_no_eu_text_and_no_eu_requirement():
    answers = accepted_defaults("halcyra") | {"markets": {"value": ["US"], "by": "client"}}
    result = engine.evaluate("QS-03", "halcyra", answers, today=TODAY)
    assert "EU-GMP-CH1" not in result["rules"]["cite"] and "EU-GMP-ANX11" not in result["rules"]["cite"]
    applying = {c["id"] for c in result["coverage"] if c["applies"]}
    assert not any(r.startswith(("EU-", "ANX")) for r in applying)
    text = json.dumps(result["preview"])
    assert "21 CFR Part 211" in text and "no provision on quality risk management" in text


# --- the procedure: text and diagram from one model ----------------------------------------------

def test_the_procedure_is_complete_once_policies_are_accepted():
    result = engine.evaluate("QS-03", "ferrowmoor", accepted_defaults("ferrowmoor"), today=TODAY)
    assert [i["code"] for i in result["issues"]] == ["D-01"]  # only the layout is missing
    assert all(c["met_by"] for c in result["coverage"] if c["applies"])


def test_every_numbered_step_in_the_text_is_a_box_in_the_diagram_and_back():
    result = engine.evaluate("QS-03", "ferrowmoor", accepted_defaults("ferrowmoor"), today=TODAY)
    text_steps = {(i["step"], i["role"]) for b in result["preview"] if b["kind"] == "steps" for i in b["items"]}
    lanes = {l["id"]: l["label"] for l in result["procedure"]["lanes"]}
    boxes = {(n["step"], lanes[n["lane"]]) for n in result["procedure"]["nodes"] if n["step"]}
    assert text_steps == boxes and len(boxes) == 19


def test_every_jump_in_the_diagram_is_written_in_the_text():
    result = engine.evaluate("QS-03", "halcyra", accepted_defaults("halcyra"), today=TODAY)
    steps = {i["step"]: " ".join(i["then"]) for b in result["preview"] if b["kind"] == "steps" for i in b["items"]}
    assert "If Level 1: go to 5.2.6" in steps["5.1.3"] and "If Level 2: go to 5.2.1" in steps["5.1.3"]
    assert steps["5.3.3"] == "Then go back to 5.2.4."              # the re-assessment loop
    assert "If not accepted: go back to 5.3.1" in steps["5.3.4"]
    assert steps["5.2.6"] == "Then go to 5.3.4."                    # embedded route joins acceptance
    assert "the procedure ends" in steps["5.6.2"]


def test_an_unused_route_removes_its_step_and_renumbers():
    answers = accepted_defaults("halcyra")
    answers["formality_levels"]["value"] = [r | {"route": "standalone"} for r in answers["formality_levels"]["value"]]
    result = engine.evaluate("QS-03", "halcyra", answers, today=TODAY)
    ids = {n["id"] for n in result["procedure"]["nodes"]}
    assert "qrm.embedded" not in ids
    assert "Level 1 or Level 2" in json.dumps(result["procedure"]["edges"])
    assert any(i["code"] == "M-03" for i in result["issues"])  # one way out: not a decision any more


def test_turning_qa_approval_off_removes_the_qa_step_and_lane():
    answers = accepted_defaults("halcyra") | {"qa_approval": {"value": "none", "by": "client"}}
    result = engine.evaluate("QS-03", "halcyra", answers, today=TODAY)
    assert "qa" not in {l["id"] for l in result["procedure"]["lanes"]}
    edges = {(e["from"], e["to"]) for e in result["procedure"]["edges"]}
    assert ("qrm.document", "qrm.communicate") in edges          # bypassed, not broken
    assert [i["code"] for i in result["issues"]] == ["D-01"]


def test_a_role_without_a_client_title_blocks_the_draft(monkeypatch):
    profile = copy.deepcopy(engine.packs.client_profile("halcyra"))
    del profile["roles"]["R-DM"]
    monkeypatch.setattr(engine.packs, "client_profile", lambda _: profile)
    result = engine.evaluate("QS-03", "halcyra", accepted_defaults("halcyra"), today=TODAY)
    r01 = [i for i in result["issues"] if i["code"] == "R-01"]
    assert r01 and "Decision maker" in r01[0]["message"]
    roles = next(q for q in result["questions"] if q["id"] == "roles")["roles"]
    assert {r["role"]: r["title"] for r in roles}["R-DM"] is None


# --- the diagram ------------------------------------------------------------------------------

@needs_node
def test_the_layout_is_accepted_and_the_draft_is_ready():
    result, _, layout = ready("ferrowmoor")
    assert result["ready"], result["issues"]
    diagram_block = next(b for b in result["preview"] if b["kind"] == "diagram")
    assert diagram_block["status"] == "ready" and diagram_block["svg"].startswith("<svg")
    assert diagram_block["print_pt"] >= diagram.MIN_LABEL_PT
    assert layout["engine"]["name"] == "elkjs"


@needs_node
def test_lanes_run_across_the_page_and_the_procedure_reads_left_to_right():
    result, _, layout = ready("halcyra")
    lanes = layout["lanes"]
    assert layout["schema"] == "gxp.layout/v2" and [l["id"] for l in lanes] == ["init", "dm", "lead", "team", "qa"]
    assert all(a["y"] + a["h"] <= b["y"] + 0.5 for a, b in itertools.pairwise(lanes))     # rows, top to bottom
    boxes = layout["nodes"]
    for e in result["procedure"]["edges"]:
        if e["kind"] != "rework":   # the flow never goes back to the left, except in a loop
            assert boxes[e["to"]]["x"] + 0.5 >= boxes[e["from"]]["x"], e["id"]
    for r in layout["edges"].values():   # no label is written over a step
        lb = r.get("label")
        assert lb is None or not any(min(lb["x"] + lb["w"], b["x"] + b["w"]) - max(lb["x"], b["x"]) > 1
                                     and min(lb["y"] + lb["h"], b["y"] + b["h"]) - max(lb["y"], b["y"]) > 1
                                     for b in boxes.values())


@needs_node
def test_a_box_moved_into_another_lane_or_a_stale_layout_is_refused():
    _, answers, layout = ready("halcyra")
    moved = copy.deepcopy(layout)
    lanes = {l["id"]: l for l in moved["lanes"]}
    moved["nodes"]["qrm.appoint"]["y"] = lanes["team"]["y"] + 5
    check = engine.evaluate("QS-03", "halcyra", answers, moved, today=TODAY)
    assert any("outside its role's lane" in i["message"] for i in check["issues"])
    old = copy.deepcopy(layout) | {"schema": "gxp.layout/v1"}
    check = engine.evaluate("QS-03", "halcyra", answers, old, today=TODAY)
    assert any("earlier version of the engine" in i["message"] for i in check["issues"])
    changed = answers | {"use_detectability": {"value": True, "by": "client"},
                         "detectability_scale": answers["severity_scale"]}
    stale = engine.evaluate("QS-03", "halcyra", changed, layout, today=TODAY)
    assert any("different version of the procedure" in i["message"] for i in stale["issues"])


@needs_node
def test_a_connector_label_over_a_step_or_over_another_label_is_refused():
    _, answers, layout = ready("halcyra")
    labelled = [eid for eid, r in layout["edges"].items() if r.get("label")]
    assert len(labelled) >= 2
    over_step = copy.deepcopy(layout)
    step = next(iter(over_step["nodes"].values()))
    over_step["edges"][labelled[0]]["label"] |= {"x": step["x"] + 2, "y": step["y"] + 2}
    check = engine.evaluate("QS-03", "halcyra", answers, over_step, today=TODAY)
    assert any(f"The label of connector {labelled[0]} covers step" in i["message"] for i in check["issues"])
    stacked = copy.deepcopy(layout)
    first = stacked["edges"][labelled[0]]["label"]
    stacked["edges"][labelled[1]]["label"] |= {"x": first["x"], "y": first["y"]}
    check = engine.evaluate("QS-03", "halcyra", answers, stacked, today=TODAY)
    assert any("The labels of connectors" in i["message"] and "overlap" in i["message"] for i in check["issues"])


@needs_node
def test_the_same_input_draws_the_same_svg_and_layout():
    first, answers, layout = ready("halcyra")
    again = layout_for(engine.evaluate("QS-03", "halcyra", answers, today=TODAY)["procedure"])
    assert again == layout
    second = engine.evaluate("QS-03", "halcyra", answers, again, today=TODAY)
    svg = lambda r: next(b for b in r["preview"] if b["kind"] == "diagram")["svg"]
    assert svg(first) == svg(second)


@needs_node
def test_the_flowchart_prints_on_one_landscape_page_or_is_cut_between_columns():
    result, _, layout = ready("ferrowmoor")
    drawing = diagram.draw(result["_instance"], layout, "test")
    pages = diagram.print_pages(drawing, layout, page_w_mm=word.FIG_W_MM, page_h_mm=word.FIG_H_MM, dpi=96)
    assert len(pages) == 1 and pages[0][1] <= word.FIG_W_MM + 0.5 and pages[0][2] <= word.FIG_H_MM + 0.5
    assert diagram.print_plan(drawing, layout, word.FIG_W_MM, word.FIG_H_MM) >= (diagram.MIN_LABEL_PT, 1)
    # a page too narrow for it: several pages, each repeating the lane titles, no step cut in two
    m, whole = diagram.print_scale(drawing, 150, word.FIG_H_MM)
    _, cuts = diagram._cuts(drawing, layout, m, 150)
    narrow = diagram.print_pages(drawing, layout, page_w_mm=150, page_h_mm=word.FIG_H_MM, dpi=96)
    assert not whole and len(narrow) == len(cuts) + 1 >= 2 and all(w <= 150.5 for _, w, _ in narrow)
    assert all(not (b["x"] < c < b["x"] + b["w"]) for c in cuts for b in layout["nodes"].values())


# --- the Word file ------------------------------------------------------------------------------

@needs_node
def test_the_word_file_has_the_notice_the_steps_and_the_flowchart():
    result, _, layout = ready("ferrowmoor")
    content, _ = engine._files(result, layout, stamp=engine.DRAFT_STAMP, approved=False, footer="x", author="t")
    doc = Document(io.BytesIO(content))
    cells = [c.text for t in doc.tables for row in t.rows for c in row.cells]
    text = "\n".join([p.text for p in doc.paragraphs] + cells)
    assert "Not a compliance-ready document" in text
    steps = next(t for t in doc.tables if [c.text for c in t.rows[0].cells] == ["Responsible role", "Step", "Action"])
    first = [c.text for c in steps.rows[1].cells]
    assert first[:2] == ["Process owner", "5.1.1"] and first[2].startswith("Raise a QRM request")
    assert "KPS-QA-020 Change Control" in text and "[Corrective and preventive action (CAPA) SOP: not yet written]" in text
    assert len(doc.inline_shapes) >= 1
    header = "\n".join(p.text for p in doc.sections[0].header.paragraphs)
    assert engine.DRAFT_STAMP in header and "not yet SME-approved" in header


@needs_node
def test_the_word_file_is_laid_out_as_an_sop():
    result, _, layout = ready("halcyra")
    content, _ = engine._files(result, layout, stamp=engine.DRAFT_STAMP, approved=False, footer="x", author="t")
    doc = Document(io.BytesIO(content))
    # portrait, then the procedure opening on a landscape page with the flowchart, then portrait again
    shapes = [s.page_width > s.page_height for s in doc.sections]
    assert shapes == [False, True, False]
    flow = doc.sections[1]
    assert flow.page_width > flow.page_height
    procedure = next(p for p in doc.paragraphs if p.style.name == "Heading 1" and p.text.endswith("Procedure"))
    assert procedure.text == "5. Procedure" and not any(p.text.startswith("Appendix") for p in doc.paragraphs)
    body = doc.element.body.xml
    assert 'TOC \\o "1-2"' in body and "updateFields" in doc.settings.element.xml   # contents, page numbers by Word
    tables = {tuple(c.text for c in t.rows[0].cells): t for t in doc.tables}
    terms = tables[("Term", "Definition", "Source")]
    assert len(terms.rows) == 1 + 14 and terms.rows[1].cells[0].text == "Decision maker(s)"
    assert ("Role", "Responsibilities", "Steps") in tables and ("Record", "Made at step") in tables
    control = doc.tables[0]
    assert control.rows[0].cells[0].text == "Title" and control.rows[0].cells[1].text == "Quality risk management"
    # the flowchart picture fits the landscape page it is on
    shape = doc.inline_shapes[-1]
    assert shape.width.mm <= word.FIG_W_MM + 0.5 and shape.height.mm <= word.FIG_H_MM + 0.5


@needs_node
def test_a_recorded_draft_rebuilds_to_the_same_document():
    result, _, layout = ready("halcyra")
    payload = {"template": {"id": "QS-03", "sha256": result["pack"]["sha256"], "version": "0.1.0",
                            "status": "sme_review"},
               "client": "halcyra", "number": "SOPD-2026-001", "date": TODAY.isoformat(), "layout": layout,
               "answers": engine._recorded_answers(result), "notice": result["pack"]["notice"]}
    rebuilt = engine._rebuild(payload)
    lines = lambda r: [plain(i["segments"]) for b in r["preview"] if b["kind"] == "steps" for i in b["items"]]
    assert lines(rebuilt) == lines(result) and rebuilt["ready"]
