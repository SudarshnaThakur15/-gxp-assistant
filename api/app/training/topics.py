"""The catalogue of core GxP training topics (drafting/training/topics/*.yaml) as decks.

A topic file holds the explanations (authored, reviewed in the knowledge pack library as trn.<id>) and points at requirements by id for every
quotation, so the words on a quotation slide are the ones pack_check verified against the corpus.
The deck is the same for every client; the quiz order and the position of the right answer are fixed by a seed
from the topic id and its content, so a re-run gives the same deck.
"""

import hashlib
import json
import random
from functools import cache
from pathlib import Path

import yaml

from app.training import sources as src

TOPICS = Path(__file__).resolve().parents[3] / "drafting" / "training" / "topics"
NOTICE = ("Draft training material: authored by the consultancy from public texts and not yet approved by a subject "
          "matter expert. Not a compliance-ready document.")


@cache
def load_all() -> dict[str, dict]:
    out = {}
    for f in sorted(TOPICS.glob("*.yaml")):
        t = yaml.safe_load(f.read_bytes())
        t["_sha"] = hashlib.sha256(f.read_bytes()).hexdigest()
        out[t["id"]] = t
    return out


def catalogue(approved: set[str] | None = None) -> list[dict]:
    """`approved`: the topics whose current version is SME-approved in the knowledge pack library."""
    approved = approved or set()
    return [{"id": t["id"], "title": t["title"], "subtitle": t["subtitle"], "audience": t["audience"], "minutes": t["minutes"],
             "status": "approved" if t["id"] in approved else t["status"], "slides": len(t["slides"]),
             "questions": len(t["quiz"])} for t in load_all().values()]


def _expand(slide: dict) -> dict:
    """A `rule` slide names a requirement; the quote and where to find it come from the packs."""
    if slide["kind"] == "rule":
        q = src.quote(slide["req"])
        return {**slide, "quote": q["quote"], "cite": f"{q['title']}, {q['locator']}"}
    return slide


def deck_for(topic_id: str, *, presenter: str = "PQP", client: str | None = None, approved: bool = False) -> dict:
    """`approved`: the topic's current version is SME-approved in the knowledge pack library (trn.<id>); until
    then the deck carries the draft stamp and notice."""
    t = load_all().get(topic_id)
    if t is None:
        raise KeyError(f"No training topic called {topic_id!r}.")
    rng = random.Random(f"{t['id']}|{t['_sha']}")
    label = client or presenter
    slides: list[dict] = [
        {"kind": "title", "title": t["title"], "subtitle": t["subtitle"],
         "meta": [f"Audience: {t['audience']}", f"About {t['minutes']} minutes", f"Core GxP training, {t['id']}"],
         "stamp": None if approved else "DRAFT · PENDING REVIEW",
         "notes": f"Welcome the group. Say who the session is for ({t['audience']}), how long it takes, and that there is a short quiz at the end."},
        {"kind": "bullets", "title": "What you will be able to do", "bullets": [{"text": o} for o in t["objectives"]],
         "notes": "Read the objectives and check they match what the group needs. Return to them at the end."},
    ]
    slides += [_expand(s) for s in t["slides"]]
    quiz = []
    for q in t["quiz"]:
        opts = [q["right"]] + list(q["wrong"])
        rng.shuffle(opts)
        quiz.append({"q": q["q"], "options": opts, "answer": opts.index(q["right"]), "why": q["why"], "req": q.get("req")})
    slides.append({"kind": "bullets", "title": "Before the quiz", "bullets": [{"text": x} for x in
                   ["One answer is right in each question", "Answer on your own, then we go through them together",
                    f"{len(quiz)} questions"]], "notes": "Say whether the quiz is scored. If it is, state the pass mark."})
    for i, q in enumerate(quiz, start=1):
        slides.append({"kind": "quiz", "n": i, "of": len(quiz), "q": q["q"], "options": q["options"],
                       "notes": f"Answer: {'ABCD'[q['answer']]}. {q['why']}"})
    slides.append({"kind": "answers", "rows": [{"n": i, "letter": "ABCD"[q["answer"]],
                                                "why": q["why"] + (f" ({src.quote(q['req'])['cite']})" if q.get("req") else "")}
                                               for i, q in enumerate(quiz, start=1)],
                   "notes": "Go through each answer and explain why the other options are wrong."})
    slides.append({"kind": "record", "title": "Training record", "rows": 10,
                   "lines": [["Course", f"{t['id']} {t['title']}"], ["Trainer", ""], ["Date", ""],
                             ["Assessment", f"Pass mark: ____ of {len(quiz)} questions"]],
                   "notes": "Every attendee signs. File the signed record in the training system."})
    used = sorted({src.requirements()[s["req"]]["source"] for s in t["slides"] if s["kind"] == "rule"}
                  | {src.requirements()[q["req"]]["source"] for q in t["quiz"] if q.get("req")})
    slides.append({"kind": "sources", "rows": [(src.sources()[sid]["title"], src.sources()[sid].get("version", "")) for sid in used],
                   "note": "Quotations are copied word for word from these documents. " + ("" if approved else NOTICE),
                   "notes": "Point people to the sources for the full text."})
    return {"title": t["title"], "subtitle": t["subtitle"], "presenter": presenter, "notice": "" if approved else NOTICE,
            "footer": f"{label}  ·  {t['title']}" + ("" if approved else "  ·  Draft, pending review"),
            "slides": slides, "quiz": quiz}
