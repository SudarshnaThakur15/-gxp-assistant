"""What the API serves: the core topic catalogue and decks, and the training deck of a recorded SOP draft.

Records nothing and calls no model. A draft's deck is built from the draft exactly as recorded (its answers,
client record and flowchart layout), so it matches the recorded Word file; if the knowledge pack has changed
since, the draft cannot be rebuilt and no deck is offered.
"""

import re

import psycopg

from app import drafting, library
from app.drafting import DraftRefused
from app.sop import engine as sop_engine
from app.training import deck, from_sop, topics

PPTX = "application/vnd.openxmlformats-officedocument.presentationml.presentation"


def _staff(conn: psycopg.Connection, persona_id: str) -> drafting.Persona:
    p = drafting.persona(conn, persona_id)
    if p.tenant_id != "pqp":
        raise DraftRefused("not_allowed", "Training material is available to PQP staff only.")
    return p


def _approved_topics(conn: psycopg.Connection, ids: list[str]) -> set[str]:
    """The topics whose current version is SME-approved in the knowledge pack library (trn.<id>)."""
    held = library.current_approvals(conn, [f"trn.{t}" for t in ids])
    return {pid.split(".", 1)[1] for pid, regions in held.items() if library.approved_for(regions, [])}


def catalogue(conn: psycopg.Connection, persona_id: str) -> list[dict]:
    _staff(conn, persona_id)
    return topics.catalogue(_approved_topics(conn, list(topics.load_all())))


def topic_file(conn: psycopg.Connection, persona_id: str, topic_id: str) -> tuple[str, bytes]:
    _staff(conn, persona_id)
    if topic_id not in topics.load_all():
        raise DraftRefused("unknown", f"No training topic called {topic_id!r}.")
    t = topics.load_all()[topic_id]
    approved = topic_id in _approved_topics(conn, [topic_id])
    return f"{topic_id} {t['title']}.pptx", deck.build(topics.deck_for(topic_id, approved=approved))


def draft_file(conn: psycopg.Connection, persona_id: str, seq: int) -> tuple[str, bytes]:
    viewer = _staff(conn, persona_id)
    row = drafting._draft_row(conn, seq)
    if row is None or not drafting._visible(viewer, row[5]):
        raise DraftRefused("not_found", "No such draft visible to you.")
    payload = row[5]
    if payload.get("kind") != "sop":
        raise DraftRefused("invalid", "Training decks are made from SOP drafts only.")
    result = sop_engine._rebuild(payload)
    if result is None:
        raise DraftRefused("conflict", "The knowledge pack has changed since this draft was made, so its training "
                                       "deck cannot be rebuilt. Make a new draft from the current pack.")
    built = deck.build(from_sop.deck_for(result, layout=payload.get("layout")))
    name = re.sub(r"[^\w .()-]+", "", f"{payload['number']} training {result['pack']['title']}")[:120]
    return f"{name}.pptx", built
