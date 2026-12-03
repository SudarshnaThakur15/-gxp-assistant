"""Training decks: the core topic catalogue and decks built from SOP drafts. No database, no model.

    uv run pytest -q tests/test_training.py
"""

import io

import pytest
from pptx import Presentation

from app.training import check, deck, from_sop, topics
from app.training import sources as src
from tests.test_sop_packs import accepted

TOPIC_IDS = list(topics.load_all())
SOP_CASES = [("EV-01", "ferrowmoor"), ("AU-01", "halcyra"), ("DC-04", "ferrowmoor"), ("RL-03", "halcyra")]


def _open(data: bytes):
    return Presentation(io.BytesIO(data))


@pytest.mark.parametrize("topic_id", TOPIC_IDS)
def test_every_topic_passes_its_checks(topic_id):
    t = topics.load_all()[topic_id]
    assert check.topic_problems(t) == []
    assert check.deck_problems(topics.deck_for(topic_id)) == []


@pytest.mark.parametrize("topic_id", TOPIC_IDS)
def test_a_topic_deck_opens_and_every_slide_has_a_title_and_notes(topic_id):
    d = topics.deck_for(topic_id)
    prs = _open(deck.build(d))
    assert len(prs.slides) == len(d["slides"])
    for s in prs.slides:
        assert s.shapes.title is not None and s.shapes.title.text_frame.text.strip()
        assert s.has_notes_slide and s.notes_slide.notes_text_frame.text.strip()
    hidden = [s for s in prs.slides if s._element.get("show") == "0"]
    assert [h.shapes.title.text_frame.text for h in hidden] == ["Answers (trainer only)"]


@pytest.mark.parametrize("topic_id", TOPIC_IDS)
def test_quotations_are_the_verified_requirement_wording(topic_id):
    for s in topics.deck_for(topic_id)["slides"]:
        if s["kind"] == "rule":
            assert s["quote"] == " ".join(src.requirements()[s["req"]]["quote"].split())


def test_the_same_topic_gives_the_same_quiz():
    assert topics.deck_for("GX-02")["quiz"] == topics.deck_for("GX-02")["quiz"]


def test_an_unknown_topic_is_refused():
    with pytest.raises(KeyError):
        topics.deck_for("GX-99")


@pytest.mark.parametrize("type_id,client", SOP_CASES)
def test_a_deck_from_an_sop_draft_follows_the_draft(type_id, client):
    result = accepted(type_id, client)
    d = from_sop.deck_for(result)
    prs = _open(deck.build(d))
    assert len(prs.slides) >= len([s for s in d["slides"] if s["kind"] != "part"])
    steps_in_draft = [i["step"] for b in result["preview"] if b["kind"] == "steps" for i in b["items"]]
    steps_in_deck = [i["n"] for s in d["slides"] if s["kind"] == "steps" for i in s["steps"]]
    assert steps_in_deck == steps_in_draft
    for s in d["slides"]:
        if s["kind"] == "rule":
            assert s["quote"] in {c["quote"] for c in result["coverage"] if c["applies"] and c["met_by"]}
    for q in d["quiz"]:
        assert len(q["options"]) in (3, 4) and len(set(q["options"])) == len(q["options"])
        assert "[" not in q["q"] and "{{" not in q["q"]


def test_the_quiz_from_a_draft_is_repeatable():
    result = accepted("EV-01", "ferrowmoor")
    assert from_sop.deck_for(result)["quiz"] == from_sop.deck_for(result)["quiz"]


def test_a_draft_from_an_unapproved_pack_is_marked_as_a_draft():
    d = from_sop.deck_for(accepted("EV-01", "ferrowmoor"))
    assert d["slides"][0]["stamp"] and "Draft" in d["footer"]


def test_long_lists_are_split_rather_than_overflow():
    items = [f"Point {i}: " + "words " * 25 for i in range(20)]
    d = {"title": "T", "footer": "F", "slides": [{"kind": "bullets", "title": "Many points", "bullets": items, "notes": "n"}]}
    prs = _open(deck.build(d))
    titles = [s.shapes.title.text_frame.text for s in prs.slides]
    assert len(titles) > 1 and titles[0].startswith("Many points (1 of")
