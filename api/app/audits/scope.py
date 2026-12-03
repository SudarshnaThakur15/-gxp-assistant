"""Which requirements apply to the site being audited, by audit area."""

import hashlib
import json
from functools import cache, lru_cache
from pathlib import Path

import yaml

from app.sop import engine
from app.sop import pack as packs

CONFIG = Path(__file__).resolve().parents[3] / "drafting" / "audit" / "audit.yaml"
MARKETS = ("GB", "EU", "US")


class ScopeError(ValueError):
    pass


@cache
def config() -> dict:
    raw = CONFIG.read_bytes()
    data = yaml.safe_load(raw)
    data["_sha"] = hashlib.sha256(raw).hexdigest()
    return data


def notice(*, approved: bool = False, unapproved_packs: bool = False) -> str:
    """The notice on every audit document: the draft notice until an SME approves the audit pack (aud.audit) in
    the knowledge pack library, and a note when some of the SOP packs quoted are not yet approved."""
    parts = [] if approved else [" ".join(config()["notice"].split())]
    if unapproved_packs:
        parts.append(" ".join(config()["pack_notice"].split()))
    return " ".join(parts)


def fill(text: str, **values: str) -> str:
    """Authored wording with its {{name}} fill-ins replaced."""
    out = " ".join(text.split())
    for k, v in values.items():
        out = out.replace("{{" + k + "}}", v)
    return out


def site_types() -> dict[str, dict]:
    return {s["id"]: s for s in config()["site_types"]}


def areas() -> dict[str, dict]:
    return {a["id"]: a for a in config()["areas"]}


def grades() -> dict[str, dict]:
    return {g["id"]: g for g in config()["grades"]}


def profile(site_type: str, markets: list[str], *, computerised: bool = True, qp_certification: bool = False) -> dict:
    st = site_types().get(site_type)
    if st is None:
        raise ScopeError(f"No site type called {site_type!r}.")
    bad = [m for m in markets if m not in MARKETS]
    if bad or not markets:
        raise ScopeError("Choose at least one market: GB, EU or US.")
    return {**st["profile"], "markets": [m for m in MARKETS if m in markets], "computerised_systems": computerised,
            "qp_certification": qp_certification and any(m in ("EU", "GB") for m in markets)}


@lru_cache(maxsize=512)
def _pack_requirements(type_id: str, profile_json: str) -> dict:
    """One pack evaluated for the site, with every offered default accepted (as for a typical site)."""
    prof = json.loads(profile_json)
    client = {"short_name": "the site", "legal_name": "the site"}
    first = engine.evaluate(type_id, "audit", {}, client=client, profile=prof, approvals={})
    answers = {q["id"]: {"value": q["default"]["value"], "by": "client"}
               for q in first["questions"] if q.get("default") and q["default"]["mode"] == "offer" and q["visible"]}
    result = engine.evaluate(type_id, "audit", answers, client=client, profile=prof, approvals={})
    records: list[str] = []
    for n in result["_instance"]["nodes"]:
        for r in n.get("records") or []:
            if r not in records:
                records.append(r)
    reqs = [{"key": f"{type_id}:{c['id']}", "id": c["id"], "quote": c["quote"], "source": c["source"],
             "source_title": c["source_title"], "locator": c["locator"]}
            for c in result["coverage"] if c["applies"]]
    return {"type": type_id, "title": result["procedure"]["title"], "sha256": result["pack"]["sha256"],
            "records": records, "requirements": reqs}


def build(site_type: str, markets: list[str], area_ids: list[str] | None = None, *, computerised: bool = True,
          qp_certification: bool = False) -> dict:
    """The checklist content: areas, each with its topics (one per SOP pack) and their requirements.
    A requirement already listed under an earlier topic is not repeated."""
    prof = profile(site_type, markets, computerised=computerised, qp_certification=qp_certification)
    all_areas = areas()
    chosen = area_ids or site_types()[site_type]["areas"]
    unknown = [a for a in chosen if a not in all_areas]
    if unknown:
        raise ScopeError(f"Unknown audit area: {', '.join(unknown)}.")
    key = json.dumps(prof, sort_keys=True)
    excluded = site_types()[site_type].get("exclude_sources") or []

    def wanted(source: str) -> bool:
        return not any(source.startswith(x[:-1]) if x.endswith("*") else source == x for x in excluded)

    seen: set[str] = set()
    out_areas, pack_shas = [], {}
    for aid in [a["id"] for a in config()["areas"] if a["id"] in chosen]:   # always in the catalogue's order
        area = all_areas[aid]
        topics = []
        for type_id in area["packs"]:
            got = _pack_requirements(type_id, key)
            pack_shas[type_id] = got["sha256"]
            reqs = []
            for r in got["requirements"]:
                if not wanted(r["source"]):
                    continue
                norm = " ".join(r["quote"].lower().split())
                if norm in seen:
                    continue
                seen.add(norm)
                reqs.append(r)
            if reqs:   # `approved`: the caller sets it from the library (mark_approvals)
                topics.append({"type": type_id, "title": got["title"], "records": got["records"], "requirements": reqs,
                               "approved": None})
        out_areas.append({"id": aid, "title": area["title"], "topics": topics})
    n = 0
    for a in out_areas:
        k = 0
        for t in a["topics"]:
            for r in t["requirements"]:
                k += 1
                n += 1
                r["ref"] = f"{a['id']}-{k:03d}"
    return {"site_type": site_type, "site_type_title": site_types()[site_type]["title"], "markets": prof["markets"],
            "profile": prof, "areas": out_areas, "count": n, "packs": pack_shas, "notice": notice(),
            "config": {"version": config()["version"], "sha256": config()["_sha"], "status": config()["status"]}}


def mark_approvals(content: dict, *, audit_approved: bool, approved_packs: set[str]) -> dict:
    """Mark each topic whose SOP pack is SME-approved for the site's markets, and set the notice to match."""
    for a in content["areas"]:
        for t in a["topics"]:
            t["approved"] = t["type"] in approved_packs
    some_not = any(t["approved"] is False for a in content["areas"] for t in a["topics"])
    content["notice"] = notice(approved=audit_approved, unapproved_packs=some_not)
    content["config"]["status"] = "approved" if audit_approved else content["config"]["status"]
    return content


def requirement(key: str) -> dict | None:
    """A checklist row's requirement, from the current pack (for the report)."""
    type_id, _, req_id = key.partition(":")
    try:
        p = packs.load_pack(type_id)
    except packs.PackError:
        return None
    r = p["requirements"].get(req_id)
    if r is None:
        return None
    src = p["sources"].get(r["source"], {})
    return {"key": key, "id": req_id, "quote": " ".join(r["quote"].split()), "source": r["source"],
            "source_title": src.get("title", r["source"]), "version": src.get("version", ""), "locator": r["locator"],
            "topic": p["sop"]["title"]}
