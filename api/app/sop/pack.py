"""Knowledge packs: load one SOP type with everything it uses, and fingerprint it.

A pack is the SOP type's own files (drafting/sop/types/<id>/sop.yaml and procedure.json) plus the
shared files it names: question files, rule files, requirement files, sources, roles and glossary.
The fingerprint covers every one of those files and the engine version, so a draft records exactly
which content produced it, and a draft made from content that has since changed can be detected.
"""

import hashlib
import json
import re
from functools import cache
from pathlib import Path

import yaml

from app.corpus import REPO_ROOT

ENGINE_VERSION = "sop-engine/0.2"
PACKS = REPO_ROOT / "drafting" / "sop"
PROFILES = REPO_ROOT / "drafting" / "registers" / "sop-profiles.yaml"
TYPE_ID = re.compile(r"^[A-Z]{2}-\d{2}$")


class PackError(Exception):
    """The pack cannot be loaded (missing file, unknown id)."""


def _read(path: Path) -> tuple[object, str]:
    raw = path.read_bytes()
    data = json.loads(raw) if path.suffix == ".json" else yaml.safe_load(raw)
    return data, hashlib.sha256(raw).hexdigest()


def type_ids() -> list[str]:
    return sorted(p.name for p in (PACKS / "types").iterdir() if (p / "sop.yaml").is_file())


def _used_terms(sop: dict) -> set[str]:
    return {t["term"] if isinstance(t, dict) else t for s in sop["sections"] for t in s.get("terms", [])}


def used_sources(sop: dict, requirements: dict, tables: list, glossary: dict) -> set[str]:
    used = {r["source"] for r in requirements.values()}
    used |= {glossary[t]["source"] for t in _used_terms(sop) if t in glossary}
    used |= {c for t in tables for r in t["rules"] for c in (r.get("then") or {}).get("cite", [])}
    return used


# Client facts the engine itself reads, whatever the pack says: the document control block (number,
# owner, sites, periodic review, what it supersedes) and the client's titles for the roles.
CONTROL_FIELDS = {"sites", "owner_department", "sop_number", "supersedes", "review_interval", "roles"}
_REFS = re.compile(r"answers\.(\w+)|\{\{(\w+)")


def _refs(obj) -> set[str]:
    """Question ids read by conditions (answers.x) or placeholders ({{x}}) anywhere in obj."""
    return {a or b for a, b in _REFS.findall(json.dumps(obj))}


def used_profile_questions(profile: list[dict], content: list) -> set[str]:
    """The client-profile questions a pack can be changed by: those its own content reads, those the
    engine reads, and those that decide whether or how one of these is asked. A profile question no
    answer of which could change this SOP is not asked in it; the client's profile keeps its value."""
    ids = {q["id"] for q in profile}
    used = (_refs(content) | CONTROL_FIELDS) & ids
    while True:
        more = _refs([q for q in profile if q["id"] in used]) & ids - used
        if not more:
            return used
        used |= more


def _used_roles(sop: dict, procedure: dict, own: dict[str, str]) -> set[str]:
    used = {lane["role"] for lane in procedure["lanes"]}
    for rel in own:   # {{role:qa}} placeholders and role ids named in questions
        used |= set(re.findall(r"role:([\w-]+)", (PACKS / rel).read_text()))
    return used


@cache
def load_pack(type_id: str) -> dict:
    if not TYPE_ID.match(type_id or "") or not (PACKS / "types" / type_id / "sop.yaml").is_file():
        raise PackError(f"No SOP type called {type_id!r}.")
    files: dict[str, str] = {}

    def read(rel: str):
        data, sha = _read(PACKS / rel)
        files[rel] = sha
        return data

    sop = read(f"types/{type_id}/sop.yaml")
    procedure = read(f"types/{type_id}/{sop['procedure']}")
    questions = [q for name in sop["questions"] if name != "profile" for q in read(f"questions/{name}.yaml")["questions"]]
    tables = [t for name in sop["rules"] for t in read(f"rules/{name}.yaml")["tables"]]
    requirements = {r["id"]: r for name in sop["requirements"] for r in read(f"requirements/{name}.yaml")["requirements"]}
    own = dict(files)
    if "profile" in sop["questions"]:   # the profile comes first, holding only the questions this pack uses
        profile = yaml.safe_load((PACKS / "questions/profile.yaml").read_bytes())["questions"]
        used = used_profile_questions(profile, [sop, procedure, tables, requirements, questions])
        profile = [q for q in profile if q["id"] in used]
        files["questions/profile.yaml"] = hashlib.sha256(json.dumps(profile, sort_keys=True).encode()).hexdigest()
        questions = profile + questions
    sources = yaml.safe_load((PACKS / "requirements/sources.yaml").read_bytes())["sources"]
    roles = yaml.safe_load((PACKS / "catalogue/roles.yaml").read_bytes())["roles"]
    glossary = {t["term"]: t for t in yaml.safe_load((PACKS / "catalogue/glossary.yaml").read_bytes())["terms"]}
    # The shared catalogues grow with every SOP type, so a pack holds, and is fingerprinted by, only
    # the entries it uses (the profile questions too, above): adding another type's source, role or term leaves it unchanged, and its
    # regions and version comparisons are not affected by content it does not use. An entry the pack
    # names but the catalogue lacks stays missing, so pack_check still reports it.
    sources = {k: v for k, v in sources.items() if k in used_sources(sop, requirements, tables, glossary)}
    roles = {k: v for k, v in roles.items() if k in _used_roles(sop, procedure, own)}
    glossary = {k: v for k, v in glossary.items() if k in _used_terms(sop)}
    for rel, used in (("requirements/sources.yaml", sources), ("catalogue/roles.yaml", roles),
                      ("catalogue/glossary.yaml", glossary)):
        files[rel] = hashlib.sha256(json.dumps(used, sort_keys=True, default=str).encode()).hexdigest()
    digest = hashlib.sha256(ENGINE_VERSION.encode())
    for rel in sorted(files):
        digest.update(f"\n{rel}:{files[rel]}".encode())
    return {"id": type_id, "sop": sop, "procedure": procedure, "questions": questions, "tables": tables,
            "requirements": requirements, "sources": sources, "roles": roles, "glossary": glossary,
            "files": files, "sha256": digest.hexdigest(), "engine": ENGINE_VERSION}


@cache
def load_profiles() -> dict:
    return yaml.safe_load(PROFILES.read_text())


def client_profile(client_id: str) -> dict:
    return load_profiles()["profiles"].get(client_id, {})


def summary(pack: dict) -> dict:
    sop = pack["sop"]
    return {"id": pack["id"], "title": sop["title"], "version": sop["version"], "status": sop["status"],
            "archetype": sop["archetype"], "summary": " ".join(sop["summary"].split()),
            "notice": " ".join(sop["notice"].split()), "sha256": pack["sha256"]}


def summaries() -> list[dict]:
    return [summary(load_pack(t)) for t in type_ids()]
