"""Requirements and sources, as the knowledge packs hold them: the wording on a training slide is the
quote pack_check has already verified word for word against the corpus.

A requirement is named by its id, or by `file:id` (file = the requirements file's name without .yaml). A few ids
carry different extracts in different files (each pack loads only its own files, so packs are not affected);
`ambiguous()` lists them, and a topic must name the file for those.
"""

from functools import cache
from pathlib import Path

import yaml

PACKS = Path(__file__).resolve().parents[3] / "drafting" / "sop"


@cache
def requirements() -> dict[str, dict]:
    out: dict[str, dict] = {}
    for f in sorted((PACKS / "requirements").glob("*.yaml")):
        if f.name == "sources.yaml":
            continue
        for r in yaml.safe_load(f.read_bytes())["requirements"]:
            out.setdefault(r["id"], r)
            out[f"{f.stem}:{r['id']}"] = r
    return out


@cache
def ambiguous() -> set[str]:
    texts: dict[str, set[str]] = {}
    for key, r in requirements().items():
        if ":" in key:
            texts.setdefault(r["id"], set()).add(" ".join(r["quote"].split()))
    return {k for k, v in texts.items() if len(v) > 1}


@cache
def glossary() -> list[dict]:
    terms = yaml.safe_load((PACKS / "catalogue" / "glossary.yaml").read_bytes())["terms"]
    return [{**t, "definition": " ".join(t["definition"].split())} for t in terms]


@cache
def sources() -> dict[str, dict]:
    return yaml.safe_load((PACKS / "requirements" / "sources.yaml").read_bytes())["sources"]


def short_title(source_id: str) -> str:
    title = sources()[source_id]["title"]
    head = title.split(":")[0]
    return (head if len(head) >= 5 else title).replace("EudraLex Volume 4, Part I, ", "EU GMP ").replace("EudraLex Volume 4, ", "EU GMP ")


def cite(source_id: str, locator: str) -> str:
    return f"{short_title(source_id)}, {locator}"


def quote(req: str) -> dict:
    """{quote, cite, source_id, title, version, locator}: the verbatim quote and where to find it."""
    r = requirements()[req]
    src = sources()[r["source"]]
    return {"quote": " ".join(r["quote"].split()), "cite": cite(r["source"], r["locator"]), "source_id": r["source"],
            "title": src["title"], "version": src.get("version", ""), "locator": r["locator"]}
