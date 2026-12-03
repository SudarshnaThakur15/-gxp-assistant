"""Checks every SOP knowledge pack must pass, run over all packs in drafting/sop/types, and the
fingerprint rule that lets many SOP types share one catalogue. No database, no AI.

    uv run pytest -q tests/test_sop_packs.py

Behaviour specific to one SOP type is tested in its own file (test_sop.py for QS-03,
test_sop_deviation.py for EV-01, and so on).
"""

import json
import shutil
import subprocess
from datetime import date

import pytest

from app.corpus import REPO_ROOT
from app.sop import diagram, engine, pack_check, word
from app.sop import pack as packs

TODAY = date(2026, 11, 27)
NODE = shutil.which("node")
needs_node = pytest.mark.skipif(NODE is None, reason="Node is needed for the ELK layout")
TYPES = packs.type_ids()
CLIENTS = ("ferrowmoor", "halcyra")   # a UK sterile contract manufacturer with a QP; a US virtual sponsor


def accepted(type_id: str, client: str) -> dict:
    """The draft once the client has accepted every offered default (what a consultant records after a workshop)."""
    first = engine.evaluate(type_id, client, {}, today=TODAY)
    answers = {q["id"]: {"value": q["default"]["value"], "by": "client"}
               for q in first["questions"] if q.get("default") and q["default"]["mode"] == "offer" and q["visible"]}
    return engine.evaluate(type_id, client, answers, today=TODAY) | {"_answers": answers}


@pytest.mark.parametrize("type_id", TYPES)
def test_the_pack_passes_its_checks(type_id):
    problems, _ = pack_check.check(type_id)
    assert problems == []


@pytest.mark.parametrize("type_id", TYPES)
@pytest.mark.parametrize("client", CLIENTS)
def test_the_draft_is_complete_once_policies_are_accepted(type_id, client):
    result = accepted(type_id, client)
    assert [i["code"] for i in result["issues"]] == ["D-01"]   # only the layout, computed by the web tier
    assert all(c["met_by"] for c in result["coverage"] if c["applies"])
    assert not [w for w in result["warnings"] if w["code"] == "T-03"]   # steps are instructions (EU GMP 4.4)


@pytest.mark.parametrize("type_id", TYPES)
def test_every_numbered_step_in_the_text_is_a_box_in_the_diagram(type_id):
    result = accepted(type_id, "ferrowmoor")
    text_steps = {(i["step"], i["role"]) for b in result["preview"] if b["kind"] == "steps" for i in b["items"]}
    lanes = {lane["id"]: lane["label"] for lane in result["procedure"]["lanes"]}
    boxes = {(n["step"], lanes[n["lane"]]) for n in result["procedure"]["nodes"] if n["step"]}
    assert text_steps == boxes and boxes


@needs_node
@pytest.mark.parametrize("type_id", TYPES)
def test_the_flowchart_is_laid_out_and_prints_on_one_landscape_page(type_id):
    first = accepted(type_id, "ferrowmoor")
    out = subprocess.run([NODE, "--disable-warning=MODULE_TYPELESS_PACKAGE_JSON", "web/scripts/sop-layout.mjs"],
                         input=json.dumps(first["procedure"]), capture_output=True, text=True, cwd=REPO_ROOT, check=True)
    layout = json.loads(out.stdout)
    result = engine.evaluate(type_id, "ferrowmoor", first["_answers"], layout, today=TODAY)
    assert result["ready"], result["issues"]
    drawing = diagram.draw(result["_instance"], layout, "test")
    assert diagram.print_plan(drawing, layout, word.FIG_W_MM, word.FIG_H_MM) >= (diagram.MIN_LABEL_PT, 1)


# --- one catalogue, many SOP types ---------------------------------------------------------------

def test_adding_another_types_role_source_or_term_leaves_a_pack_unchanged(tmp_path, monkeypatch):
    before = packs.load_pack("QS-03")["sha256"]
    copy = tmp_path / "sop"
    shutil.copytree(packs.PACKS, copy)
    with (copy / "catalogue/roles.yaml").open("a") as f:
        f.write("  R-OTHER:\n    name: Another role\n    description: Only another SOP type uses it.\n    basis: [P]\n")
    with (copy / "requirements/sources.yaml").open("a") as f:
        f.write("  OTHER-SRC:\n    title: Another source\n    version: '1'\n    jurisdictions: [GB]\n"
                "    strength: guidance\n    corpus: null\n")
    with (copy / "catalogue/glossary.yaml").open("a") as f:
        f.write("  - term: Another term\n    definition: Not used by QS-03.\n    source: OTHER-SRC\n    locator: '1'\n")
    monkeypatch.setattr(packs, "PACKS", copy)
    packs.load_pack.cache_clear()
    try:
        assert packs.load_pack("QS-03")["sha256"] == before
        roles = copy / "catalogue/roles.yaml"
        roles.write_text(roles.read_text().replace("name: QRM lead", "name: Risk lead"))   # a role QS-03 uses
        packs.load_pack.cache_clear()
        assert packs.load_pack("QS-03")["sha256"] != before
    finally:
        packs.load_pack.cache_clear()
