"""The training decks the API serves, against the database, in a transaction that is rolled back.

    RUN_DB_TESTS=1 uv run pytest -q tests/test_training_db.py
"""

import io
import json
import os
import shutil
import subprocess

import pytest
from pptx import Presentation

from app.corpus import REPO_ROOT
from app.db import connect
from app.drafting import DraftRefused
from app.sop import engine
from app.training import service
from tests.test_sop_packs import accepted

pytestmark = [pytest.mark.skipif(not os.environ.get("RUN_DB_TESTS"), reason="set RUN_DB_TESTS=1 to run"),
              pytest.mark.skipif(shutil.which("node") is None, reason="Node is needed for the ELK layout")]
CONSULTANT = "consultant-ferrowmoor"


@pytest.fixture
def conn():
    with connect() as c:
        try:
            yield c
        finally:
            c.rollback()


def _draft(conn) -> dict:
    first = accepted("EV-01", "ferrowmoor")
    out = subprocess.run([shutil.which("node"), "--disable-warning=MODULE_TYPELESS_PACKAGE_JSON", "web/scripts/sop-layout.mjs"],
                         input=json.dumps(first["procedure"]), capture_output=True, text=True, cwd=REPO_ROOT, check=True)
    return engine.generate(conn, CONSULTANT, "EV-01", "ferrowmoor", first["_answers"], json.loads(out.stdout))


def test_a_recorded_sop_draft_gives_its_training_deck(conn):
    rec = _draft(conn)
    name, data = service.draft_file(conn, CONSULTANT, rec["seq"])
    assert name.startswith(rec["number"]) and name.endswith(".pptx")
    titles = [s.shapes.title.text_frame.text for s in Presentation(io.BytesIO(data)).slides]
    assert "The procedure at a glance" in titles   # the recorded layout gives the flowchart slide


def test_only_sop_drafts_and_known_people_get_a_deck(conn):
    rec = _draft(conn)
    with pytest.raises(DraftRefused) as e:
        service.draft_file(conn, "nobody", rec["seq"])
    assert e.value.code == "not_allowed"
    with pytest.raises(DraftRefused) as e:
        service.draft_file(conn, CONSULTANT, 10**9)
    assert e.value.code == "not_found"


def test_the_topic_catalogue_and_a_topic_file(conn):
    assert [t["id"] for t in service.catalogue(conn, CONSULTANT)][:2] == ["GX-01", "GX-02"]
    name, data = service.topic_file(conn, CONSULTANT, "GX-02")
    assert name == "GX-02 Data integrity.pptx" and len(Presentation(io.BytesIO(data)).slides) > 10
    with pytest.raises(DraftRefused):
        service.topic_file(conn, CONSULTANT, "GX-99")
