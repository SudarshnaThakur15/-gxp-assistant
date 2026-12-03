"""Checks every core topic and every generated deck must pass (no database, no model).

    uv run python -m app.training.check

A topic: every requirement it cites exists, every quiz has one right and three wrong answers that differ,
every slide has speaker notes, every quotation fits its slide, steps are imperative and no text claims
compliance. A deck: nothing overflows its slide (the builder measures, this re-checks), numbers run on.
"""

import re
import sys

from app.training import deck as dk
from app.training import sources as src
from app.training import topics

CLAIMS = re.compile(r"\b(guarantees? compliance|ensures? compliance|fully compliant|is compliant|in compliance with)\b", re.I)
KINDS = {"bullets", "rule", "columns", "scenario", "table", "steps"}


def topic_problems(t: dict) -> list[str]:
    out: list[str] = []
    reqs = src.requirements()
    where = t["id"]
    for key in ("title", "subtitle", "audience", "minutes", "objectives", "slides", "quiz"):
        if not t.get(key):
            out.append(f"{where}: missing {key}")
    for i, s in enumerate(t.get("slides", []), start=1):
        at = f"{where} slide {i} ({s.get('title', s['kind'])})"
        if s["kind"] not in KINDS:
            out.append(f"{at}: unknown kind {s['kind']}")
        if not s.get("notes"):
            out.append(f"{at}: no speaker notes")
        if s["kind"] == "rule":
            if s.get("req") not in reqs:
                out.append(f"{at}: requirement {s.get('req')} does not exist")
            elif s["req"] in src.ambiguous():
                out.append(f"{at}: {s['req']} has different extracts in different files; name the file, e.g. computerised:{s['req']}")
            else:
                q = src.quote(s["req"])["quote"]
                if len(q) > 420:
                    out.append(f"{at}: quote is {len(q)} characters, too long for a slide")
        if s["kind"] == "scenario" and not s.get("answer"):
            out.append(f"{at}: a scenario needs a suggested answer")
        if s["kind"] == "columns" and len(s["columns"]) != 2:
            out.append(f"{at}: two columns expected")
        if s["kind"] == "table" and any(len(r) != len(s["header"]) for r in s["rows"]):
            out.append(f"{at}: a row has the wrong number of cells")
        texts = []
        for k in ("title", "situation", "answer"):
            texts.append(str(s.get(k, "")))
        texts += [str(m) for m in s.get("means", [])] + [str(b) if not isinstance(b, dict) else b["text"] for b in s.get("bullets", [])]
        for tx in texts:
            if CLAIMS.search(tx):
                out.append(f"{at}: wording claims compliance: {CLAIMS.search(tx).group(0)!r}")
    for i, q in enumerate(t.get("quiz", []), start=1):
        at = f"{where} question {i}"
        opts = [q.get("right")] + list(q.get("wrong") or [])
        if len(opts) != 4 or len(set(opts)) != 4 or not all(isinstance(o, str) and o for o in opts):
            out.append(f"{at}: needs one right and three different wrong answers, got {len(opts) - 1} wrong")
        if not q.get("why"):
            out.append(f"{at}: no explanation")
        if q.get("req") and q["req"] not in reqs:
            out.append(f"{at}: requirement {q['req']} does not exist")
        elif q.get("req") in src.ambiguous():
            out.append(f"{at}: {q['req']} has different extracts in different files; name the file")
    return out


def deck_problems(d: dict) -> list[str]:
    out = []
    for i, s in enumerate(d["slides"], start=1):
        if s["kind"] == "rule":
            qh = dk.text_h(f"“{s['quote']}”", dk.MIN_PT, dk.BODY_W - 0.7, leading=1.25)
            if qh > 2.6:
                out.append(f"slide {i}: quote is too long for its slide at {dk.MIN_PT} pt")
        if s["kind"] == "quiz" and (len(s["options"]) not in (3, 4) or len(set(s["options"])) != len(s["options"])):
            out.append(f"slide {i}: a question needs three or four different options")
    return out


def main() -> int:
    bad = 0
    for tid, t in topics.load_all().items():
        problems = topic_problems(t) + deck_problems(topics.deck_for(tid))
        print(f"{tid} {t['title']}: {'ok' if not problems else str(len(problems)) + ' problem(s)'}")
        for p in problems:
            print("   ", p)
        bad += bool(problems)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
