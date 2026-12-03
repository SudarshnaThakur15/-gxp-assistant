import base64
import csv
import hmac
import io
import json
import threading
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from dataclasses import asdict
from datetime import date
from urllib.parse import urlparse

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app import drafting, library, rates, sow_assistant, sow_workbook
from app.alignment import controls, platform_risk, q9
from app.assurance_info import catalogue, gate_stats, run_lab
from app.audit import verify_chain
from app.config import settings
from app.db import pool, read_pool
from app.documents import get_document, list_documents
from app.governance import proof, sources, trust
from app.llm import complete_json
from app.pipeline import ChatNotFound, ask, public_view
from app.retrieval import retrieve
from app.review import SignatureRefused, answer_status, decide, queue
from app.runs import audit_entries, chat_detail, list_runs, run_detail
from app.sop import engine as sop_engine
from app.sop import pack as sop_packs
from app.sop import workspace as sop_workspace
from app.training import service as training
from app.audits import service as audits
from app.team import (
    TEAMS,
    TeamInputRefused,
    answer_request,
    ask_team,
    requests,
    waiting_count,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    pool.open(wait=True, timeout=30)
    read_pool.open(wait=True, timeout=30)
    # read every knowledge pack once in the background, so the first library page does not wait for it
    threading.Thread(target=lambda: [library._load(p) for p in library.pack_ids()], daemon=True).start()
    yield
    read_pool.close()
    pool.close()


app = FastAPI(title="GxP Knowledge Assistant API", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def require_shared_key(request: Request, call_next):
    """Hosted demo: only the web app (which holds the key) may call the API."""
    key = settings.api_shared_key
    if key and request.url.path != "/health" and not hmac.compare_digest(request.headers.get("x-demo-key", ""), key):
        return JSONResponse({"detail": "Not allowed."}, status_code=401)
    return await call_next(request)


_asked: dict[str, deque] = defaultdict(deque)


def _within_limit(persona: str) -> bool:
    """Hourly limits on questions, overall and per person (in memory: one API instance)."""
    now = time.monotonic()
    for key in ("*", persona):
        while _asked[key] and now - _asked[key][0] > 3600:
            _asked[key].popleft()
    if (len(_asked["*"]) >= settings.ask_limit_per_hour
            or len(_asked[persona]) >= settings.ask_limit_per_persona_per_hour):
        return False
    _asked["*"].append(now)
    _asked[persona].append(now)
    return True


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/health/db")
def health_db() -> dict:
    """End-to-end database check: connect through the pooler, write and read
    inside a transaction, and exercise pgvector."""
    started = time.perf_counter()
    with read_pool.connection() as conn:
        server_version, database = conn.execute(
            "SELECT current_setting('server_version'), current_database()"
        ).fetchone()

        vector_ext = conn.execute(
            "SELECT extversion FROM pg_extension WHERE extname = 'vector'"
        ).fetchone()
        vector_distance = None
        if vector_ext:
            vector_distance = conn.execute(
                "SELECT '[1,2,3]'::vector <-> '[1,2,4]'::vector"
            ).fetchone()[0]

        # Write + read round trip without leaving anything behind.
        with conn.transaction():
            conn.execute("CREATE TEMP TABLE probe (note text) ON COMMIT DROP")
            conn.execute("INSERT INTO probe VALUES ('round-trip')")
            roundtrip = conn.execute("SELECT note FROM probe").fetchone()[0]

    return {
        "status": "ok",
        "database": database,
        "server_version": server_version,
        "pooled": "-pooler" in (urlparse(settings.database_url).hostname or ""),
        "pgvector": vector_ext[0] if vector_ext else None,
        "vector_distance_check": vector_distance,
        "write_read_roundtrip": roundtrip == "round-trip",
        "latency_ms": round((time.perf_counter() - started) * 1000, 1),
    }


_personas: tuple[float, list[dict]] | None = None
PERSONAS_TTL_S = 60  # users change only through migrations; every page needs the list


@app.get("/personas")
def personas() -> list[dict]:
    global _personas
    if _personas and time.monotonic() - _personas[0] < PERSONAS_TTL_S:
        return _personas[1]
    with read_pool.connection() as conn:
        rows = conn.execute(
            """
            SELECT u.id, u.name, u.title, u.role, u.can_sign, u.teams, t.name,
                   coalesce(array_agg(c.name ORDER BY c.name) FILTER (WHERE c.id IS NOT NULL), '{}')
              FROM users u
              JOIN tenants t ON t.id = u.tenant_id
              LEFT JOIN clients c ON c.id = ANY (u.client_ids)
             WHERE NOT u.is_test  -- test accounts are for the automated evaluation only
               AND t.active       -- retired tenants keep their history but leave the switcher
             GROUP BY u.id, t.name
             ORDER BY u.role, u.id
            """
        ).fetchall()
    result = [
        {"id": id_, "name": name, "title": title, "role": role, "can_sign": can_sign,
         "teams": [{"id": x, "name": TEAMS[x]} for x in teams], "organisation": org, "clients": clients}
        for id_, name, title, role, can_sign, teams, org, clients in rows
    ]
    _personas = (time.monotonic(), result)
    return result


def _require_auditor(conn, persona: str) -> None:
    row = conn.execute("SELECT role FROM users WHERE id = %s", (persona,)).fetchone()
    if row is None or row[0] != "auditor":
        raise HTTPException(status_code=403, detail="The audit trail is open to auditors; everyone can verify the chain.")


@app.get("/audit")
def audit_endpoint(persona: str, limit: int = 50, before: int | None = None) -> list[dict]:
    """Newest first, auditors only (it shows who asked what and when). /audit/verify is open to all."""
    with read_pool.connection() as conn:
        _require_auditor(conn, persona)
        return audit_entries(conn, persona, limit, before)


@app.get("/audit.csv")
def audit_csv(persona: str) -> Response:
    """The whole audit trail as CSV, with the same payload rule as /audit."""
    with read_pool.connection() as conn:
        _require_auditor(conn, persona)
        rows = audit_entries(conn, persona, limit=100_000)
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["seq", "recorded_at", "actor", "event_type", "payload", "prev_hash", "hash"])
    for r in reversed(rows):
        writer.writerow([r["seq"], r["recorded_at"].isoformat(), r["actor"], r["event_type"],
                         "" if r["payload"] is None else json.dumps(r["payload"], ensure_ascii=False),
                         r["prev_hash"], r["hash"]])
    return Response(out.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="audit-trail.csv"'})


@app.get("/assurance")
def assurance_endpoint() -> dict:
    """The rules in plain English, the rule-set fingerprint and live counts per gate."""
    with read_pool.connection() as conn:
        return catalogue() | {"stats": gate_stats(conn)}


@app.get("/assurance/lab")
def lab_endpoint() -> dict:
    """Deliberately bad drafts and prohibited questions run live through the rules (no AI)."""
    return run_lab()


@app.get("/trust")
def trust_endpoint(persona: str) -> dict:
    """Trust centre: data boundary, safeguards (some re-checked live) and recent AI calls."""
    with read_pool.connection() as conn:
        return trust(conn, persona)


@app.get("/proof")
def proof_endpoint() -> dict:
    """The latest saved evaluation over the golden question set."""
    return proof()


@app.get("/sources")
def sources_endpoint() -> dict:
    """Where the knowledge base comes from and what the last import did."""
    with read_pool.connection() as conn:
        return sources(conn)


@app.get("/documents")
def documents_endpoint(persona: str) -> list[dict]:
    """Controlled documents this persona may see, one row per document with its versions."""
    with read_pool.connection() as conn:
        return list_documents(conn, persona)


@app.get("/documents/{code}")
def document_endpoint(code: str, persona: str, version: str | None = None) -> dict:
    """One document version with its sections (default: the version in force)."""
    with read_pool.connection() as conn:
        doc = get_document(conn, persona, code, version)
    if doc is None:
        raise HTTPException(status_code=404, detail="No such document, or not visible to you.")
    return doc


@app.get("/runs")
def runs_endpoint(persona: str, filter: str | None = None) -> dict:
    """Question runs visible to this persona, with counts per outcome."""
    with read_pool.connection() as conn:
        return list_runs(conn, persona, filter)


@app.get("/runs/{seq}")
def run_endpoint(seq: int, persona: str) -> dict:
    """One run: answer, checks, gate trace, review and audit history, as this persona may see it."""
    with read_pool.connection() as conn:
        run = run_detail(conn, persona, seq)
    if run is None:
        raise HTTPException(status_code=404, detail="No run with this number is visible to you.")
    return run


CHAT_ID = r"^(?:[0-9a-f]{16}|r\d{1,12})$"


@app.get("/chats/{chat_id}")
def chat_endpoint(chat_id: str, persona: str) -> dict:
    """A whole chat, oldest message first: each message is its own run, as this persona may see it."""
    with read_pool.connection() as conn:
        chat = chat_detail(conn, persona, chat_id)
    if chat is None:
        raise HTTPException(status_code=404, detail="No chat with this id is visible to you.")
    return chat


class RetrieveRequest(BaseModel):
    persona: str
    question: str


@app.post("/retrieve")
def retrieve_endpoint(req: RetrieveRequest) -> dict:
    with pool.connection() as conn:
        return asdict(retrieve(conn, req.persona, req.question))


class AskRequest(BaseModel):
    # Demo only: the persona comes from the request. Production must take the user from SSO.
    persona: str = Field(max_length=64)
    question: str = Field(min_length=3, max_length=1000)
    chat_id: str | None = Field(default=None, pattern=CHAT_ID)  # a follow-up in this chat; none starts one


@app.post("/ask")
def ask_endpoint(req: AskRequest) -> dict:
    """All 7 gates; the audit record is committed before this returns anything."""
    if not _within_limit(req.persona):
        raise HTTPException(status_code=429, detail="The demo's hourly question limit has been reached.")
    try:
        with pool.connection() as conn:
            row = conn.execute("SELECT role FROM users WHERE id = %s", (req.persona,)).fetchone()
            if row is not None and row[0] == "auditor":  # segregation of duties: auditors are read-only
                raise HTTPException(status_code=403, detail="Auditors are read-only and cannot ask questions.")
            if row is not None and row[0] == "team_member":  # team members answer what they are asked
                raise HTTPException(status_code=403, detail="Team members answer team requests; they do not ask.")
            return public_view(ask(conn, req.persona, req.question, chat_id=req.chat_id))
    except HTTPException:
        raise
    except ChatNotFound as e:  # only the person who started a chat may continue it
        raise HTTPException(status_code=404, detail="No chat with this id that you can continue.") from e
    except Exception as e:  # e.g. the audit trail could not be written: release nothing
        raise HTTPException(status_code=503, detail=f"Not released: {type(e).__name__}") from e


@app.get("/answers/{ask_seq}")
def answer_endpoint(ask_seq: int, persona: str) -> dict:
    """A held answer as its requester sees it: still held, released after QA signature, or rejected."""
    with read_pool.connection() as conn:
        status = answer_status(conn, persona, ask_seq)
    if status is None:
        raise HTTPException(status_code=404, detail="No held answer with this number is visible to you.")
    return status


@app.get("/reviews/count")
def review_count(persona: str) -> dict:
    """How many held answers wait for this signer (the inbox badge), without loading the drafts."""
    with read_pool.connection() as conn:
        n = conn.execute(
            """
            SELECT count(*)
              FROM audit_log a
              JOIN users v ON v.id = %(signer)s AND v.can_sign
              JOIN users q ON q.id = a.payload ->> 'persona'
             WHERE a.event_type = 'ask' AND a.payload ->> 'decision' = 'held_for_review'
               AND NOT q.is_test AND q.id <> v.id
               AND q.tenant_id = v.tenant_id AND q.client_ids <@ v.client_ids
               AND NOT EXISTS (SELECT 1 FROM audit_log r WHERE r.event_type = 'review'
                                  AND (r.payload ->> 'ask_seq')::bigint = a.seq)
            """,
            {"signer": persona},
        ).fetchone()[0]
    return {"waiting": n}


@app.get("/reviews")
def review_queue(persona: str) -> list[dict]:
    """Held answers waiting for this signer's decision."""
    with read_pool.connection() as conn:
        try:
            return queue(conn, persona)
        except SignatureRefused as e:
            raise HTTPException(status_code=e.status, detail=str(e)) from e


class SignRequest(BaseModel):
    # Demo only: the signer comes from the request. Production must take the user from SSO.
    persona: str = Field(max_length=64)
    decision: str = Field(pattern="^(approve|reject)$")
    password: str = Field(min_length=1, max_length=200, repr=False)
    reason: str | None = Field(default=None, max_length=500)


@app.post("/reviews/{ask_seq}")
def sign_endpoint(ask_seq: int, req: SignRequest) -> dict:
    """Electronic signature: approve or reject a held answer. Refused attempts are recorded too."""
    with pool.connection() as conn:
        try:
            result = decide(conn, req.persona, ask_seq, req.decision, req.password, req.reason)
        except SignatureRefused as e:
            conn.commit()
            raise HTTPException(status_code=e.status, detail={"code": e.code, "message": str(e)}) from e
        except ValueError as e:
            raise HTTPException(status_code=422, detail=str(e)) from e
        conn.commit()
    return result


# --- document drafting -------------------------------------------------------------------

def _drafting_error(e: drafting.DraftRefused) -> HTTPException:
    return HTTPException(status_code=e.status, detail={"code": e.code, "message": str(e), "issues": e.issues})


@app.get("/drafting/templates")
def drafting_templates(persona: str) -> dict:
    """Templates, and the clients this person may draft for (none for auditors)."""
    with read_pool.connection() as conn:
        try:
            p = drafting.persona(conn, persona)
        except drafting.DraftRefused as e:
            raise _drafting_error(e) from e
        clients = drafting.draftable_clients(conn, p)
    return {"templates": drafting.template_summaries(), "clients": clients,
            "rate_label": drafting.sow_estimate.rate_card()["label"],
            "register_notice": drafting.load_register()["notice"]}


class DraftInputs(BaseModel):
    persona: str = Field(max_length=64)
    template: str = Field(max_length=40, pattern=r"^[a-z0-9-]+$")
    client: str = Field(max_length=40)
    inputs: dict = Field(default_factory=dict)
    revises: int | None = Field(default=None, gt=0)
    estimate: dict | None = None   # the work breakdown as edited; None uses the template's


@app.post("/drafting/evaluate")
def drafting_evaluate(req: DraftInputs) -> dict:
    """Resolve, check and preview a draft as the person fills it in. Records nothing."""
    with read_pool.connection() as conn:
        try:
            number = None
            if req.revises is not None:
                author = drafting.persona(conn, req.persona)
                number = drafting.revision_parent(conn, author, req.template, req.client, req.revises)["number"]
            return drafting.evaluate_for(conn, req.persona, req.template, req.client, req.inputs, number=number,
                                         estimate=req.estimate)
        except drafting.DraftRefused as e:
            raise _drafting_error(e) from e


XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@app.post("/drafting/workbook")
def drafting_workbook(req: DraftInputs) -> Response:
    """The internal estimate workbook for a draft in progress (cost and margin included). Records nothing."""
    with read_pool.connection() as conn:
        try:
            result = drafting.evaluate_for(conn, req.persona, req.template, req.client, req.inputs, estimate=req.estimate)
            author = drafting.persona(conn, req.persona).name
            reference = next((f["value"] for f in result["fields"] if f["name"] == "sow_number" and f["value"]), "SOW-DRAFT")
            filename, content = drafting.workbook_for(result, drafting.load_template(req.template),
                                                      drafting.client_for(conn, req.client)["short_name"], reference, author)
        except drafting.DraftRefused as e:
            raise _drafting_error(e) from e
    return Response(content, media_type=XLSX, headers={"content-disposition": f'attachment; filename="{filename}"'})


class BriefRequest(BaseModel):
    persona: str = Field(max_length=64)
    template: str = Field(max_length=40, pattern=r"^[a-z0-9-]+$")
    client: str = Field(max_length=40)
    brief: str = Field(min_length=10, max_length=2000)


@app.post("/drafting/brief")
def drafting_brief(req: BriefRequest) -> dict:
    """Quick mode: the AI reads the brief into fields; each value is checked against the brief's words
    and still has to be confirmed. Counts against the hourly limit like a question."""
    if not _within_limit(req.persona):
        raise HTTPException(status_code=429, detail="The demo's hourly limit has been reached.")
    with read_pool.connection() as conn:
        try:
            p = drafting.persona(conn, req.persona)
            if not drafting.may_draft(p, req.client):
                raise drafting.DraftRefused("not_allowed", "You cannot draft documents for this client.")
        except drafting.DraftRefused as e:
            raise _drafting_error(e) from e
    try:
        return drafting.read_brief(drafting.load_template(req.template), drafting.load_register(), req.client,
                                   req.brief, date.today(), complete_json)
    except drafting.DraftRefused as e:
        raise _drafting_error(e) from e
    except Exception as e:  # invariant 5: no fallback model; the person fills the form instead
        raise HTTPException(status_code=503, detail=f"The brief could not be read ({type(e).__name__}). "
                                                    "Fill in the fields instead.") from e


@app.post("/drafts")
def draft_create(req: DraftInputs) -> dict:
    """Check everything again, assign the number, write the Word draft and record it."""
    with pool.connection() as conn:
        try:
            result = drafting.generate(conn, req.persona, req.template, req.client, req.inputs, revises=req.revises,
                                       estimate=req.estimate)
        except drafting.DraftRefused as e:
            raise _drafting_error(e) from e
        conn.commit()
    return result


@app.get("/drafts")
def drafts_list(persona: str) -> list[dict]:
    with read_pool.connection() as conn:
        try:
            return drafting.list_drafts(conn, persona)
        except drafting.DraftRefused as e:
            raise _drafting_error(e) from e


@app.get("/drafts/count")
def drafts_waiting(persona: str) -> dict:
    with read_pool.connection() as conn:
        try:
            return {"waiting": drafting.waiting_count(conn, persona)}
        except drafting.DraftRefused as e:
            raise _drafting_error(e) from e


@app.get("/drafts/{seq}")
def draft_get(seq: int, persona: str) -> dict:
    with read_pool.connection() as conn:
        try:
            detail = drafting.draft_detail(conn, persona, seq)
        except drafting.DraftRefused as e:
            raise _drafting_error(e) from e
    if detail is None:
        raise HTTPException(status_code=404, detail="No draft with this number is visible to you.")
    return detail


# --- the statement of work assistant and PQP's rates ----------------------------------------------------

class FileIn(BaseModel):
    name: str = Field(max_length=200)
    content_base64: str = Field(max_length=12_000_000)


class FilesRequest(BaseModel):
    persona: str = Field(max_length=64)
    files: list[FileIn] = Field(max_length=5)


@app.post("/drafting/files")
def drafting_files(req: FilesRequest) -> list[dict]:
    """The text of files attached to a request (PDF, Word, plain text). Records nothing."""
    with read_pool.connection() as conn:
        try:
            if not drafting.may_draft(drafting.persona(conn, req.persona)):
                raise drafting.DraftRefused("not_allowed", "You cannot draft documents.")
        except drafting.DraftRefused as e:
            raise _drafting_error(e) from e
    out = []
    for f in req.files:
        try:
            text = sow_assistant.extract_text(f.name, base64.b64decode(f.content_base64, validate=True))
        except (sow_assistant.AssistantRefused, ValueError) as e:
            raise HTTPException(status_code=422, detail=str(e) or f"{f.name} could not be read.") from e
        out.append({"name": f.name, "chars": len(text), "text": text})
    return out


class DocIn(BaseModel):
    name: str = Field(max_length=200)
    text: str = Field(max_length=40_000)


class TurnIn(BaseModel):
    role: str = Field(pattern=r"^(consultant|assistant)$")
    text: str = Field(max_length=8000)


class AssistantRequest(BaseModel):
    persona: str = Field(max_length=64)
    template: str = Field(max_length=40, pattern=r"^[a-z0-9-]+$")
    client: str = Field(max_length=40)
    message: str = Field(default="", max_length=8000)
    documents: list[DocIn] = Field(default_factory=list, max_length=5)
    history: list[TurnIn] = Field(default_factory=list, max_length=40)
    inputs: dict = Field(default_factory=dict)
    estimate: dict | None = None    # None: propose the whole statement of work from the request


@app.post("/drafting/assistant")
def drafting_assistant(req: AssistantRequest) -> dict:
    """One turn of the conversation: the first proposes the whole statement of work, later ones change it.
    The model proposes; the engine checks and prices. Records nothing (generating the draft does)."""
    if not _within_limit(req.persona):
        raise HTTPException(status_code=429, detail="The demo's hourly limit has been reached.")
    docs = [d.model_dump() for d in req.documents]
    with read_pool.connection() as conn:
        try:
            p = drafting.persona(conn, req.persona)
            if not drafting.may_draft(p):
                raise drafting.DraftRefused("not_allowed", "You cannot draft documents.")
            client = drafting.client_for(conn, req.client)
            if client is None:
                raise drafting.DraftRefused("unknown", "No such client in the client library.")
            card = rates.current(conn)[0]
            try:
                if req.estimate is None:
                    out = sow_assistant.propose(request=req.message, documents=docs, client_id=req.client, client=client,
                                                hint=req.template, card=card, today=date.today(), complete=complete_json)
                else:
                    now = drafting.evaluate_for(conn, req.persona, req.template, req.client, req.inputs,
                                                estimate=req.estimate)
                    out = sow_assistant.revise(message=req.message, documents=docs,
                                               history=[h.model_dump() for h in req.history], template_id=req.template,
                                               client_id=req.client, client=client, inputs=req.inputs,
                                               estimate=req.estimate, evaluation=now, card=card, today=date.today(),
                                               complete=complete_json)
            except sow_assistant.AssistantRefused as e:
                raise HTTPException(status_code=422, detail=str(e)) from e
            except drafting.DraftRefused:
                raise
            except Exception as e:  # invariant 5: no fallback model; the person edits the breakdown instead
                raise HTTPException(status_code=503, detail=f"The assistant could not answer ({type(e).__name__}). "
                                                            "Try again, or edit the breakdown yourself.") from e
            evaluation = drafting.evaluate_for(conn, req.persona, out["template"], req.client, out["inputs"],
                                               estimate=out["estimate"])
        except drafting.DraftRefused as e:
            raise _drafting_error(e) from e
    return {"template": out["template"], "inputs": out["inputs"], "evaluation": evaluation, "reply": out["reply"],
            "changes": out["changes"], "dropped": out["dropped"],
            "questions": (out.get("asked", []) + sow_assistant.questions(evaluation))[:5]}


class WorkbookImport(BaseModel):
    persona: str = Field(max_length=64)
    template: str = Field(max_length=40, pattern=r"^[a-z0-9-]+$")
    client: str = Field(max_length=40)
    inputs: dict = Field(default_factory=dict)
    estimate: dict | None = None
    content_base64: str = Field(max_length=12_000_000)


@app.post("/drafting/workbook/import")
def drafting_workbook_import(req: WorkbookImport) -> dict:
    """An estimate workbook edited in Excel, read back: hours, quantities, lines and wording. The app prices it
    again from PQP's rate card; rates typed into the workbook are not used. Records nothing."""
    with read_pool.connection() as conn:
        try:
            now = drafting.evaluate_for(conn, req.persona, req.template, req.client, req.inputs, estimate=req.estimate)
            if not now.get("estimate"):
                raise drafting.DraftRefused("not_ready", "This document has no work breakdown.")
            card = rates.current(conn)[0]
        except drafting.DraftRefused as e:
            raise _drafting_error(e) from e
    try:
        estimate, changes = sow_workbook.read_back(base64.b64decode(req.content_base64, validate=True),
                                                   now["estimate"]["input"], now["estimate"], card)
    except (sow_workbook.WorkbookRefused, ValueError) as e:
        raise HTTPException(status_code=422, detail=str(e) or "The workbook could not be read.") from e
    return {"estimate": estimate, "changes": changes or ["Nothing changed in the workbook"]}


@app.get("/settings/rates")
def rates_get(persona: str) -> dict:
    with read_pool.connection() as conn:
        try:
            p = drafting.persona(conn, persona)
        except drafting.DraftRefused as e:
            raise _drafting_error(e) from e
        if p.tenant_id != "pqp":
            raise HTTPException(status_code=403, detail="Rates are PQP's own.")
        card, meta = rates.current(conn)
        if meta["saved_by"]:
            meta["saved_by_name"] = drafting.persona(conn, meta["saved_by"]).name
    return {"card": card, **meta, "can_edit": drafting.may_draft(p)}


class RatesIn(BaseModel):
    persona: str = Field(max_length=64)
    card: dict


@app.put("/settings/rates")
def rates_put(req: RatesIn) -> dict:
    """Save PQP's rates for every statement of work from now on. Each save is recorded in the audit log."""
    with pool.connection() as conn:
        try:
            p = drafting.persona(conn, req.persona)
            if not drafting.may_draft(p):
                raise HTTPException(status_code=403, detail="Only PQP people who draft documents can set rates.")
            saved = rates.save(conn, p.id, req.card)
        except drafting.DraftRefused as e:
            raise _drafting_error(e) from e
        except rates.RatesRefused as e:
            raise HTTPException(status_code=422, detail={"message": str(e), "problems": e.problems}) from e
        conn.commit()
    return saved


@app.get("/drafts/{seq}/workbook")
def draft_workbook(seq: int, persona: str) -> Response:
    """The recorded draft's estimate workbook: internal, for people who may see the draft."""
    with read_pool.connection() as conn:
        try:
            found = drafting.draft_workbook(conn, persona, seq)
        except drafting.DraftRefused as e:
            raise _drafting_error(e) from e
    if found is None:
        raise HTTPException(status_code=404, detail="No such workbook visible to you.")
    filename, content = found
    return Response(content, media_type=XLSX, headers={"content-disposition": f'attachment; filename="{filename}"'})


@app.get("/drafts/{seq}/training")
def draft_training(seq: int, persona: str) -> Response:
    """A training deck (PowerPoint) made from a recorded SOP draft. Records nothing; no AI is called."""
    with read_pool.connection() as conn:
        try:
            filename, content = training.draft_file(conn, persona, seq)
        except drafting.DraftRefused as e:
            raise _drafting_error(e) from e
    return Response(content, media_type=training.PPTX, headers={"content-disposition": f'attachment; filename="{filename}"'})


# --- audit documents: checklist for a site, then report, observation letter and CAPA form (app/audits) ----

@app.get("/audits/options")
def audits_options(persona: str) -> dict:
    with read_pool.connection() as conn:
        try:
            return audits.options(conn, persona)
        except drafting.DraftRefused as e:
            raise _drafting_error(e) from e


class AuditChecklist(BaseModel):
    persona: str = Field(max_length=64)
    site_type: str = Field(max_length=40)
    markets: list[str] = Field(max_length=3)
    areas: list[str] = Field(default_factory=list, max_length=30)
    qp_certification: bool = False
    client: str = Field(default="", max_length=200)
    auditee: str = Field(default="", max_length=200)
    site: str = Field(default="", max_length=300)
    reference: str = Field(default="", max_length=60)
    start: str = Field(default="", max_length=10)
    end: str = Field(default="", max_length=10)
    mode: str = Field(default="Onsite", max_length=20)
    lead: str = Field(default="", max_length=120)
    auditors: str = Field(default="", max_length=300)
    contact: str = Field(default="", max_length=200)


@app.post("/audits/checklist")
def audits_checklist(req: AuditChecklist) -> Response:
    """The audit checklist workbook for a kind of site: every requirement that applies, word for word."""
    with read_pool.connection() as conn:
        try:
            name, data = audits.checklist_file(conn, req.persona, site_type=req.site_type, markets=req.markets,
                                               areas=req.areas, qp_certification=req.qp_certification, client=req.client,
                                               auditee=req.auditee, site=req.site, reference=req.reference,
                                               fields={"start": req.start, "end": req.end, "mode": req.mode, "lead": req.lead,
                                                       "auditors": req.auditors, "contact": req.contact})
        except drafting.DraftRefused as e:
            raise _drafting_error(e) from e
    return Response(data, media_type=audits.XLSX, headers={"content-disposition": f'attachment; filename="{name}"'})


class AuditReport(BaseModel):
    persona: str = Field(max_length=64)
    content_base64: str = Field(max_length=12_000_000)


@app.post("/audits/report")
def audits_report(req: AuditReport) -> Response:
    """A filled checklist in; the draft report, observation letter and CAPA response form out, as one zip.
    Refused with every problem listed when the checklist is not ready. Records nothing."""
    with read_pool.connection() as conn:
        try:
            name, data, summary = audits.report_file(conn, req.persona, req.content_base64)
        except drafting.DraftRefused as e:
            raise _drafting_error(e) from e
    return Response(data, media_type="application/zip", headers={
        "content-disposition": f'attachment; filename="{name}"', "x-observations": str(summary["observations"]),
        "x-worst": summary["worst"]})


class AuditPlan(AuditChecklist):
    start: str = Field(max_length=10)   # the plan needs its first day


@app.post("/audits/plan")
def audits_plan(req: AuditPlan) -> Response:
    """The audit plan (Word): scope, standards, team, a timed agenda and the records to request in advance."""
    with read_pool.connection() as conn:
        try:
            name, data = audits.plan_file(conn, req.persona, site_type=req.site_type, markets=req.markets, areas=req.areas,
                                          qp_certification=req.qp_certification, client=req.client, auditee=req.auditee,
                                          site=req.site, reference=req.reference, start=req.start, end=req.end, mode=req.mode,
                                          lead=req.lead, auditors=req.auditors, contact=req.contact)
        except drafting.DraftRefused as e:
            raise _drafting_error(e) from e
    return Response(data, media_type=audits.DOCX, headers={"content-disposition": f'attachment; filename="{name}"'})


class AuditProgrammeTemplate(BaseModel):
    persona: str = Field(max_length=64)
    client: str = Field(default="", max_length=40)
    start: str = Field(default="", max_length=10)
    site_type: str = Field(default="", max_length=40)


@app.post("/audits/programme/template")
def audits_programme_template(req: AuditProgrammeTemplate) -> Response:
    """The programme inputs workbook: suppliers (pre-filled from the client register) and self-inspection areas."""
    with read_pool.connection() as conn:
        try:
            name, data = audits.programme_template(conn, req.persona, client_id=req.client, start=req.start, site_type=req.site_type)
        except drafting.DraftRefused as e:
            raise _drafting_error(e) from e
    return Response(data, media_type=audits.XLSX, headers={"content-disposition": f'attachment; filename="{name}"'})


@app.post("/audits/programme")
def audits_programme(req: AuditReport) -> Response:
    """Filled programme inputs in; the dated programme (workbook and Word document) out, as one zip."""
    with read_pool.connection() as conn:
        try:
            name, data, summary = audits.programme_file(conn, req.persona, req.content_base64)
        except drafting.DraftRefused as e:
            raise _drafting_error(e) from e
    return Response(data, media_type="application/zip", headers={
        "content-disposition": f'attachment; filename="{name}"', "x-audits": str(summary["audits"]),
        "x-days": f"{summary['days']:g}", "x-overdue": str(summary["overdue"])})


@app.get("/training/topics")
def training_topics(persona: str) -> list[dict]:
    """The core GxP training topics."""
    with read_pool.connection() as conn:
        try:
            return training.catalogue(conn, persona)
        except drafting.DraftRefused as e:
            raise _drafting_error(e) from e


@app.get("/training/topics/{topic_id}/file")
def training_topic_file(topic_id: str, persona: str) -> Response:
    """One core topic as an editable PowerPoint deck."""
    with read_pool.connection() as conn:
        try:
            filename, content = training.topic_file(conn, persona, topic_id)
        except drafting.DraftRefused as e:
            raise _drafting_error(e) from e
    return Response(content, media_type=training.PPTX, headers={"content-disposition": f'attachment; filename="{filename}"'})


@app.get("/drafts/{seq}/file")
def draft_download(seq: int, persona: str, kind: str = "draft") -> Response:
    """The recorded Word file, served only if its SHA-256 still matches the audit record."""
    if kind not in ("draft", "approved"):
        raise HTTPException(status_code=422, detail="kind is draft or approved")
    with read_pool.connection() as conn:
        try:
            found = drafting.draft_file(conn, persona, seq, kind)
        except drafting.DraftRefused as e:
            raise _drafting_error(e) from e
    if found is None:
        raise HTTPException(status_code=404, detail="No such file visible to you.")
    filename, content = found
    return Response(content, media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    headers={"content-disposition": f'attachment; filename="{filename}"'})


@app.post("/drafts/{seq}/review")
def draft_review(seq: int, req: SignRequest) -> dict:
    """Electronic signature on a draft: approve (produces the approved Word file) or reject."""
    with pool.connection() as conn:
        try:
            result = drafting.review_draft(conn, req.persona, seq, req.decision, req.password, req.reason)
        except SignatureRefused as e:
            conn.commit()
            raise HTTPException(status_code=e.status, detail={"code": e.code, "message": str(e)}) from e
        except ValueError as e:
            raise HTTPException(status_code=422, detail=str(e)) from e
        conn.commit()
    return result


# --- SOP drafting: an approved knowledge pack + the client's answers -> SOP draft (app/sop) ----

@app.get("/sop/types")
def sop_types(persona: str) -> dict:
    """SOP types with their pack status, and the clients this person may draft for."""
    with read_pool.connection() as conn:
        try:
            p = drafting.persona(conn, persona)
        except drafting.DraftRefused as e:
            raise _drafting_error(e) from e
        clients = sop_workspace.library(conn, p) if sop_workspace.may_draft_sop(p) else []
    return {"types": sop_packs.summaries(),
            "clients": [{"id": c["id"], "name": c["legal_name"], "short_name": c["short_name"], "status": c["status"],
                         "created_by_name": c["created_by_name"]} for c in clients]}


class SopInputs(BaseModel):
    persona: str = Field(max_length=64)
    type: str = Field(max_length=10, pattern=r"^[A-Z]{2}-\d{2}$")
    client: str = Field(max_length=40)
    answers: dict = Field(default_factory=dict)
    layout: dict | None = None   # computed by the web tier (ELK); checked here before it is drawn
    revises: int | None = Field(default=None, gt=0)


@app.post("/sop/evaluate")
def sop_evaluate(req: SopInputs) -> dict:
    """Questionnaire state, procedure model, preview (with the flowchart once laid out) and every
    check. Records nothing; no AI is called."""
    with read_pool.connection() as conn:
        try:
            result = sop_engine.evaluate_for(conn, req.persona, req.type, req.client, req.answers, req.layout,
                                             req.revises)
        except drafting.DraftRefused as e:
            raise _drafting_error(e) from e
    return sop_engine.public(result)


@app.post("/sop/drafts")
def sop_draft_create(req: SopInputs) -> dict:
    """Check everything again, assign the number, write the Word draft (flowchart included) and record
    it. The draft then goes through the same list, detail page and e-signature review as other drafts."""
    with pool.connection() as conn:
        try:
            result = sop_engine.generate(conn, req.persona, req.type, req.client, req.answers, req.layout,
                                         revises=req.revises)
        except drafting.DraftRefused as e:
            raise _drafting_error(e) from e
        conn.commit()
    return result


# --- SOPs for any client: the client library, SOPs in progress, client invitations (app/sop/workspace)

class SopClientNew(BaseModel):
    persona: str = Field(max_length=64)
    legal_name: str = Field(max_length=200)
    short_name: str = Field(max_length=60)


class SopSessionNew(BaseModel):
    persona: str = Field(max_length=64)
    type: str = Field(max_length=10, pattern=r"^[A-Z]{2}-\d{2}$")
    client: str = Field(max_length=40)


class SopSessionRead(BaseModel):
    persona: str = Field(max_length=64)
    client: str | None = Field(default=None, max_length=40)
    layout: dict | None = None


class SopSessionAnswers(BaseModel):
    persona: str = Field(max_length=64)
    client: str = Field(max_length=40)     # the client on the person's screen: must be the session's
    patch: dict


class SopSessionInvite(BaseModel):
    persona: str = Field(max_length=64)
    client: str = Field(max_length=40)
    questions: list[str] = Field(max_length=100)


class SopSessionGenerate(BaseModel):
    persona: str = Field(max_length=64)
    client: str = Field(max_length=40)
    layout: dict | None = None


class SopInvitationAnswers(BaseModel):
    patch: dict


def _workspace(write: bool, fn, *args):
    with (pool if write else read_pool).connection() as conn:
        try:
            out = fn(conn, *args)
        except drafting.DraftRefused as e:
            raise _drafting_error(e) from e
        if write:
            conn.commit()
    return out


@app.post("/sop/clients")
def sop_client_create(req: SopClientNew) -> dict:
    """Add a client to the library. It can be used straight away; its profile is saved with its SOPs."""
    record = _workspace(True, sop_workspace.create_client, req.persona, req.legal_name, req.short_name)
    return {k: record[k] for k in ("id", "legal_name", "short_name", "status")}


@app.post("/sop/sessions")
def sop_session_create(req: SopSessionNew) -> dict:
    return {"id": _workspace(True, sop_workspace.start_session, req.persona, req.type, req.client)}


@app.get("/sop/sessions")
def sop_session_list(persona: str) -> list[dict]:
    return _workspace(False, sop_workspace.list_sessions, persona)


@app.post("/sop/sessions/{session_id}/view")
def sop_session_view(session_id: str, req: SopSessionRead) -> dict:
    """The SOP in progress: questions, preview, checks, its client and invitation. Records nothing."""
    return _workspace(False, sop_workspace.session_view, req.persona, session_id, req.layout, req.client)


@app.post("/sop/sessions/{session_id}/answers")
def sop_session_answers(session_id: str, req: SopSessionAnswers) -> dict:
    """Save changed answers, refused unless the session belongs to the client on the person's screen."""
    def save(conn, persona, sid, client, patch):
        sop_workspace.save_answers(conn, persona, sid, client, patch)
        return sop_workspace.session_view(conn, persona, sid, None, client)
    return _workspace(True, save, req.persona, session_id, req.client, req.patch)


@app.post("/sop/sessions/{session_id}/invitations")
def sop_session_invite(session_id: str, req: SopSessionInvite) -> dict:
    """A 24-hour link for the client to answer the chosen questions. The token is returned only here."""
    return _workspace(True, sop_workspace.invite, req.persona, session_id, req.client, req.questions)


@app.post("/sop/sessions/{session_id}/drafts")
def sop_session_generate(session_id: str, req: SopSessionGenerate) -> dict:
    return _workspace(True, sop_workspace.generate, req.persona, session_id, req.client, req.layout)


@app.get("/sop/invitations/{token}")
def sop_invitation(token: str) -> dict:
    """What the invited client sees: only the questions sent to it."""
    return _workspace(False, sop_workspace.invitation_view, token)


@app.post("/sop/invitations/{token}/answers")
def sop_invitation_answers(token: str, req: SopInvitationAnswers) -> dict:
    return _workspace(True, sop_workspace.answer_invitation, token, req.patch)


@app.post("/sop/invitations/{token}/submit")
def sop_invitation_submit(token: str) -> dict:
    return _workspace(True, sop_workspace.submit_invitation, token)


# --- the knowledge pack library: review, feedback, reference templates, SME decisions (app/library) ---

class LibraryExample(BaseModel):
    persona: str = Field(max_length=64)
    region: str = Field(max_length=8)
    layout: dict | None = None


class LibraryFeedback(BaseModel):
    persona: str = Field(max_length=64)
    item_kind: str = Field(max_length=20)
    item_id: str = Field(max_length=120)
    body: str = Field(max_length=5000)
    proposed_text: str | None = Field(default=None, max_length=5000)


class LibraryFeedbackStatus(BaseModel):
    persona: str = Field(max_length=64)
    status: str = Field(max_length=20)
    reason: str | None = Field(default=None, max_length=2000)
    resolved_in: int | None = None


class LibraryReference(BaseModel):
    persona: str = Field(max_length=64)
    filename: str = Field(max_length=255)
    content_type: str = Field(max_length=120)
    content_base64: str
    note: str | None = Field(default=None, max_length=2000)


class LibraryDelete(BaseModel):
    persona: str = Field(max_length=64)
    reason: str = Field(max_length=2000)


class LibraryDecision(BaseModel):
    persona: str = Field(max_length=64)
    version: int = Field(gt=0)
    regions: list[str] = Field(max_length=10)
    decision: str = Field(max_length=20)
    password: str = Field(max_length=200)
    reason: str | None = Field(default=None, max_length=2000)


def _library(write: bool, fn, *args):
    with (pool if write else read_pool).connection() as conn:
        try:
            out = fn(conn, *args)
        except library.LibraryRefused as e:
            raise HTTPException(status_code=e.status, detail={"code": e.code, "message": str(e)}) from e
        except drafting.DraftRefused as e:
            raise _drafting_error(e) from e
        except SignatureRefused as e:
            conn.commit()   # every refused signature is recorded
            raise HTTPException(status_code=e.status, detail={"code": e.code, "message": str(e)}) from e
        if write:
            conn.commit()
    return out


@app.get("/library")
def library_list(persona: str) -> list[dict]:
    """Every knowledge pack, with its approval status per region (a new content state is registered here)."""
    return _library(True, library.library, persona)


@app.get("/library/packs/{pack_id}")
def library_pack(pack_id: str, persona: str) -> dict:
    return _library(True, library.pack_detail, persona, pack_id)


@app.get("/library/packs/{pack_id}/compare")
def library_compare(pack_id: str, persona: str, from_version: int, to_version: int) -> dict:
    """What changed between two versions of a pack, item by item, with word-level differences."""
    return _library(True, library.compare, persona, pack_id, from_version, to_version)


@app.post("/library/packs/{pack_id}/example")
def library_example(pack_id: str, req: LibraryExample) -> dict:
    """The worked example for a fictional client in one region. Records nothing."""
    out = _library(False, library.worked_example, req.persona, pack_id, req.region, req.layout)
    return {k: v for k, v in out.items() if not k.startswith("_")}


@app.post("/library/packs/{pack_id}/example.docx")
def library_example_docx(pack_id: str, req: LibraryExample) -> Response:
    name, content = _library(False, library.example_docx, req.persona, pack_id, req.region, req.layout)
    media = {"zip": "application/zip", "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation"}
    return Response(content, media_type=media.get(name.rsplit(".", 1)[-1],
                                                  "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
                    headers={"content-disposition": f'attachment; filename="{name}"'})


@app.post("/library/packs/{pack_id}/feedback")
def library_feedback(pack_id: str, req: LibraryFeedback) -> dict:
    return _library(True, library.add_feedback, req.persona, pack_id, req.item_kind, req.item_id, req.body,
                    req.proposed_text)


@app.post("/library/feedback/{feedback_id}/status")
def library_feedback_status(feedback_id: int, req: LibraryFeedbackStatus) -> dict:
    return _library(True, library.set_feedback_status, req.persona, feedback_id, req.status, req.reason, req.resolved_in)


@app.post("/library/packs/{pack_id}/references")
def library_reference_upload(pack_id: str, req: LibraryReference) -> dict:
    try:
        content = base64.b64decode(req.content_base64, validate=True)
    except ValueError as e:
        raise HTTPException(status_code=422, detail={"code": "invalid", "message": "The file could not be read."}) from e
    return _library(True, library.upload_reference, req.persona, pack_id, req.filename, req.content_type, content,
                    req.note)


@app.get("/library/references/{reference_id}")
def library_reference_open(reference_id: int, persona: str) -> Response:
    """A reference template, for PQP staff only; every opening is recorded."""
    name, content_type, content = _library(True, library.open_reference, persona, reference_id)
    return Response(content, media_type=content_type,
                    headers={"content-disposition": f'attachment; filename="{name}"', "cache-control": "no-store"})


@app.post("/library/references/{reference_id}/delete")
def library_reference_delete(reference_id: int, req: LibraryDelete) -> dict:
    return _library(True, library.delete_reference, req.persona, reference_id, req.reason)


@app.post("/library/packs/{pack_id}/decisions")
def library_decision(pack_id: str, req: LibraryDecision) -> dict:
    """An SME's signed decision on the current version, for the chosen regions."""
    return _library(True, library.decide, req.persona, pack_id, req.version, req.regions, req.decision, req.password,
                    req.reason)


@app.get("/q9")
def q9_endpoint() -> dict:
    """ICH Q9(R1) alignment: principles with verified quotes, the tiers, and live routing counts."""
    with read_pool.connection() as conn:
        return q9(conn)


@app.get("/controls")
def controls_endpoint() -> dict:
    """Regulations against the company procedures and system controls that meet them, gaps included."""
    with read_pool.connection() as conn:
        return controls(conn)


@app.get("/platform-risk")
def platform_risk_endpoint() -> dict:
    """The assistant's own risk assessment (FMEA), with live counts of what each rule has caught."""
    with read_pool.connection() as conn:
        return platform_risk(conn)


@app.get("/team-requests")
def team_requests(persona: str) -> list[dict]:
    """Questions sent to a team, as this persona may see them: their own, their teams', or all (auditors)."""
    with read_pool.connection() as conn:
        try:
            return requests(conn, persona)
        except TeamInputRefused as e:
            raise HTTPException(status_code=e.status, detail=str(e)) from e


@app.get("/team-requests/count")
def team_request_count(persona: str) -> dict:
    """Open requests this persona can answer (the menu badge)."""
    with read_pool.connection() as conn:
        try:
            return {"waiting": waiting_count(conn, persona)}
        except TeamInputRefused:
            return {"waiting": 0}


class TeamRequest(BaseModel):
    persona: str = Field(max_length=64)
    ask_seq: int
    team: str = Field(max_length=40)
    question: str = Field(min_length=3, max_length=1000)


@app.post("/team-requests")
def team_request_create(req: TeamRequest) -> dict:
    """Send a question the documents could not answer to a team. Recorded in the audit trail."""
    with pool.connection() as conn:
        try:
            result = ask_team(conn, req.persona, req.ask_seq, req.team, req.question)
        except TeamInputRefused as e:
            raise HTTPException(status_code=e.status, detail=str(e)) from e
        conn.commit()
    return result


class TeamAnswer(BaseModel):
    persona: str = Field(max_length=64)
    answer: str = Field(min_length=3, max_length=1000)


@app.post("/team-requests/{request_seq}/answer")
def team_request_answer(request_seq: int, req: TeamAnswer) -> dict:
    """A team member answers an open request. Recorded in the audit trail."""
    with pool.connection() as conn:
        try:
            result = answer_request(conn, req.persona, request_seq, req.answer)
        except TeamInputRefused as e:
            if e.recorded:
                conn.commit()
            raise HTTPException(status_code=e.status, detail=str(e)) from e
        conn.commit()
    return result


@app.get("/audit/verify")
def audit_verify() -> dict:
    with read_pool.connection() as conn:
        return verify_chain(conn)
