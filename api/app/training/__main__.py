"""Build training decks from the command line.

    uv run python -m app.training topics                      list the core topics
    uv run python -m app.training topic GX-02 -o out.pptx      a core topic deck
    uv run python -m app.training topic all -o out_dir         every core topic
    uv run python -m app.training sop EV-01 kingsley -o out.pptx   training on a client's SOP draft (answers: accepted defaults)
"""

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

from app.training import deck, topics


def main() -> int:
    ap = argparse.ArgumentParser(prog="python -m app.training")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("topics")
    t = sub.add_parser("topic")
    t.add_argument("id")
    t.add_argument("-o", "--out", required=True)
    s = sub.add_parser("sop")
    s.add_argument("type_id")
    s.add_argument("client_id")
    s.add_argument("-o", "--out", required=True)
    a = ap.parse_args()
    if a.cmd == "topics":
        for c in topics.catalogue():
            print(f"{c['id']}  {c['title']}  ({c['slides']} slides, {c['questions']} questions, {c['minutes']} min)  {c['status']}")
        return 0
    if a.cmd == "topic":
        ids = list(topics.load_all()) if a.id == "all" else [a.id]
        for i in ids:
            data = deck.build(topics.deck_for(i))
            path = Path(a.out) / f"{i}.pptx" if a.id == "all" else Path(a.out)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            print(path)
        return 0
    from datetime import date

    from app.corpus import REPO_ROOT
    from app.sop import engine
    from app.training import from_sop
    first = engine.evaluate(a.type_id, a.client_id, {}, today=date.today())
    answers = {q["id"]: {"value": q["default"]["value"], "by": "client"}
               for q in first["questions"] if q.get("default") and q["default"]["mode"] == "offer" and q["visible"]}
    first = engine.evaluate(a.type_id, a.client_id, answers, today=date.today())
    layout = None
    node = shutil.which("node")
    if node:
        run = subprocess.run([node, "--disable-warning=MODULE_TYPELESS_PACKAGE_JSON", "web/scripts/sop-layout.mjs"],
                             input=json.dumps(first["procedure"]), capture_output=True, text=True, cwd=REPO_ROOT)
        layout = json.loads(run.stdout) if run.returncode == 0 else None
    result = engine.evaluate(a.type_id, a.client_id, answers, layout, today=date.today())
    Path(a.out).write_bytes(deck.build(from_sop.deck_for(result, layout=layout)))
    print(a.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
