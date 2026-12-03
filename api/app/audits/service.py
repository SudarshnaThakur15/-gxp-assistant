"""What the API serves for audits. Records nothing and calls no model; only PQP staff who draft documents.

Approval comes from the knowledge pack library: the audit pack (aud.audit) for the method and wording, and each
SOP pack (sop.<type>) for the requirements a checklist quotes, for the site's markets. Until they are approved,
the documents say so (scope.notice) and the checklist marks each topic whose pack is not approved."""

import base64
import binascii
import re

import psycopg

from app import drafting, library
from datetime import date

from app.audits import checklist, plan, programme, report, scope
from app.drafting import DraftRefused
from app.sow_workbook import WorkbookRefused

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _drafter(conn: psycopg.Connection, persona_id: str) -> drafting.Persona:
    p = drafting.persona(conn, persona_id)
    if not drafting.may_draft(p):
        raise DraftRefused("not_allowed", "Audit documents are drafted by PQP consultants and QA staff.")
    return p


AUDIT_PACK = "aud.audit"


def _audit_approved(conn: psycopg.Connection) -> bool:
    return library.approved_for(library.current_approvals(conn, [AUDIT_PACK])[AUDIT_PACK], [])


def _with_approvals(conn: psycopg.Connection, content: dict) -> dict:
    """The checklist content with each topic marked approved or not, and the notice to match."""
    sop = [f"sop.{t}" for t in content["packs"]]
    held = library.current_approvals(conn, sop + [AUDIT_PACK])
    approved = {pid.split(".", 1)[1] for pid in sop if library.approved_for(held[pid], content["markets"])}
    return scope.mark_approvals(content, audit_approved=library.approved_for(held[AUDIT_PACK], []), approved_packs=approved)


def options(conn: psycopg.Connection, persona_id: str) -> dict:
    _drafter(conn, persona_id)
    cfg = scope.config()
    approved = _audit_approved(conn)
    clients = [{"id": cid, "name": c["legal_name"], "sites": c.get("sites") or []}
               for cid, c in drafting.load_register()["clients"].items()]
    return {"site_types": [{"id": s["id"], "title": s["title"], "areas": s["areas"]} for s in cfg["site_types"]],
            "areas": [{"id": a["id"], "title": a["title"]} for a in cfg["areas"]],
            "markets": list(scope.MARKETS), "grades": [{"id": g["id"], "label": g["label"]} for g in cfg["grades"]],
            "clients": clients, "status": "approved" if approved else cfg["status"], "notice": scope.notice(approved=approved)}


def checklist_file(conn: psycopg.Connection, persona_id: str, *, site_type: str, markets: list[str], areas: list[str],
                   qp_certification: bool, client: str, auditee: str, site: str, reference: str,
                   fields: dict | None = None) -> tuple[str, bytes]:
    """`fields` are the audit details typed on the page (dates, mode, team), copied onto the Audit sheet."""
    _drafter(conn, persona_id)
    try:
        content = scope.build(site_type, markets, areas or None, qp_certification=qp_certification)
    except scope.ScopeError as e:
        raise DraftRefused("invalid", str(e)) from e
    data = checklist.build(_with_approvals(conn, content), client=client, auditee=auditee, site=site, reference=reference,
                           fields={k: v for k, v in (fields or {}).items() if v})
    stem = re.sub(r"[^\w .()-]+", "", reference or auditee or content["site_type_title"]).strip()[:60] or "audit"
    return f"{stem} audit checklist.xlsx", data


def report_file(conn: psycopg.Connection, persona_id: str, content_base64: str) -> tuple[str, bytes, dict]:
    _drafter(conn, persona_id)
    try:
        data = base64.b64decode(content_base64, validate=True)
    except (binascii.Error, ValueError) as e:
        raise DraftRefused("invalid", "The file could not be read.") from e
    try:
        filled = checklist.read(data)
        assembled = report.assemble(filled)
    except WorkbookRefused as e:
        raise DraftRefused("invalid", str(e)) from e
    except report.ReportRefused as e:
        raise DraftRefused("not_ready", "The checklist is not ready for a report.", e.problems) from e
    types = sorted({o["key"].split(":", 1)[0] for o in assembled["observations"]})
    held = library.current_approvals(conn, [f"sop.{t}" for t in types] + [AUDIT_PACK])
    markets = filled["meta"].get("markets") or []
    assembled["notice"] = scope.notice(approved=library.approved_for(held[AUDIT_PACK], []),
                                       unapproved_packs=any(not library.approved_for(held[f"sop.{t}"], markets) for t in types))
    name, z = report.bundle(assembled)
    summary = {"observations": len(assembled["observations"]), "worst": assembled["worst"]}
    return name, z, summary


DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def programme_template(conn: psycopg.Connection, persona_id: str, *, client_id: str, start: str, site_type: str) -> tuple[str, bytes]:
    _drafter(conn, persona_id)
    try:
        first = date.fromisoformat(start) if start else None
    except ValueError as e:
        raise DraftRefused("invalid", "The start date is not a date.") from e
    name, sites = programme.register_sites(client_id) if client_id else ("", [])
    data = programme.template(client=name, start=first, sites=sites, site_type=site_type or None,
                              notice=scope.notice(approved=_audit_approved(conn)))
    stem = re.sub(r"[^\w .-]+", "", name or "Audit").strip()[:50]
    return f"{stem} audit programme inputs.xlsx", data


def programme_file(conn: psycopg.Connection, persona_id: str, content_base64: str) -> tuple[str, bytes, dict]:
    _drafter(conn, persona_id)
    try:
        data = base64.b64decode(content_base64, validate=True)
    except (binascii.Error, ValueError) as e:
        raise DraftRefused("invalid", "The file could not be read.") from e
    try:
        p = programme.schedule(programme.read(data))
    except WorkbookRefused as e:
        raise DraftRefused("invalid", str(e)) from e
    except programme.ProgrammeRefused as e:
        raise DraftRefused("not_ready", "The programme inputs are not complete.", e.problems) from e
    p["notice"] = scope.notice(approved=_audit_approved(conn))
    name, z = programme.bundle(p)
    return name, z, {"audits": p["in_year"], "days": p["days"], "overdue": p["overdue"]}


def plan_file(conn: psycopg.Connection, persona_id: str, *, site_type: str, markets: list[str], areas: list[str],
              qp_certification: bool, client: str, auditee: str, site: str, reference: str, start: str, end: str, mode: str,
              lead: str, auditors: str, contact: str) -> tuple[str, bytes]:
    _drafter(conn, persona_id)
    try:
        first, last = date.fromisoformat(start), date.fromisoformat(end or start)
    except ValueError as e:
        raise DraftRefused("invalid", "Give the first and last audit days.") from e
    if last < first or (last - first).days > 9:
        raise DraftRefused("invalid", "The last audit day must be on or after the first, and within ten days of it.")
    try:
        content = scope.build(site_type, markets, areas or None, qp_certification=qp_certification)
    except scope.ScopeError as e:
        raise DraftRefused("invalid", str(e)) from e
    data = plan.plan_docx(_with_approvals(conn, content), auditee=auditee, site=site, client=client, reference=reference, start=first, end=last,
                          mode=mode or "Onsite", lead=lead, auditors=auditors, contact=contact)
    stem = re.sub(r"[^\w .()-]+", "", reference or auditee or content["site_type_title"]).strip()[:60] or "audit"
    return f"{stem} audit plan.docx", data
