"""SOP drafting for any client: PQP's client library, SOPs in progress, and client invitations.

Anyone at PQP who drafts may build an SOP for any client in the library, and see its details. What
keeps clients apart is that an SOP in progress (a session) is tied to one client when it is created,
and nothing can move an answer to another client:

  * the session's client and SOP type never change (a database trigger refuses it);
  * every change names the client the person is looking at, and is refused if it is not the
    session's client (a stale tab or a mix-up stops here, before anything is saved);
  * answers are stored with their session only; the only prefilled values are the same client's own
    profile and the knowledge pack's public suggestions, never another client's answers;
  * an invitation link reaches one session, and only the questions the consultant sent with it.

One PQP person may add a client and generate SOPs for it straight away (decision 11, revised): the
client is confirmed when it is added. Each SOP generated for it saves the company facts it used into
the client's profile, so the next SOP starts from them.
"""

import hashlib
import re
import secrets
import uuid
from datetime import UTC, date, datetime, timedelta

import psycopg
from psycopg.types.json import Jsonb

from app import drafting
from app.audit import append_event
from app.sop import edits, engine
from app.sop import pack as packs
from app.sop.pack import PackError

INVITATION_HOURS = 24
CLIENT_NOTE = "Entered by the client through PQP's invitation"
SLUG = re.compile(r"[^a-z0-9]+")


def _refused(code: str, message: str, issues=None) -> drafting.DraftRefused:
    return drafting.DraftRefused(code, message, issues)


def may_draft_sop(p: drafting.Persona) -> bool:
    return p.role in drafting.DRAFTERS and p.tenant_id == "pqp"


def _drafter(conn: psycopg.Connection, persona_id: str) -> drafting.Persona:
    p = drafting.persona(conn, persona_id)
    if not may_draft_sop(p):
        raise _refused("not_allowed", "Only PQP people who draft documents can prepare SOPs.")
    return p


# --- the client library -------------------------------------------------------------------------

CLIENTS_SQL = """
SELECT c.id, c.legal_name, c.short_name, c.status, c.profile, c.created_by, cu.name, c.created_at,
       c.confirmed_by, fu.name, c.confirmed_at
  FROM sop_clients c JOIN users cu ON cu.id = c.created_by LEFT JOIN users fu ON fu.id = c.confirmed_by
 WHERE c.tenant_id = 'pqp'
"""


def _row(r) -> dict:
    return {"id": r[0], "legal_name": r[1], "short_name": r[2], "status": r[3], "profile": r[4], "source": "library",
            "created_by": r[5], "created_by_name": r[6], "created_at": r[7].isoformat(),
            "confirmed_by": r[8], "confirmed_by_name": r[9], "confirmed_at": r[10].isoformat() if r[10] else None}


def _register_clients() -> dict[str, dict]:
    """The demo clients of drafting/registers/: confirmed, with their SOP profiles."""
    register, profiles = drafting.load_register()["clients"], packs.load_profiles()["profiles"]
    return {cid: {"id": cid, "legal_name": c["legal_name"], "short_name": c["short_name"], "status": "confirmed",
                  "profile": profiles[cid], "source": "register", "created_by": None, "created_by_name": None}
            for cid, c in register.items() if cid in profiles}


def client_record(conn: psycopg.Connection, client_id: str) -> dict | None:
    known = _register_clients().get(client_id)
    if known:
        return known
    row = conn.execute(CLIENTS_SQL + " AND c.id = %s", (client_id,)).fetchone()
    return _row(row) if row else None


def library(conn: psycopg.Connection, viewer: drafting.Persona) -> list[dict]:
    """Every client an SOP can be prepared for, confirmed ones first."""
    if viewer.tenant_id != "pqp":
        return []
    out = list(_register_clients().values())
    out += [_row(r) for r in conn.execute(CLIENTS_SQL + " ORDER BY lower(c.short_name)").fetchall()]
    out.sort(key=lambda c: c["short_name"].lower())
    return [{k: v for k, v in c.items() if k != "profile"} for c in out]


def client_names(conn: psycopg.Connection) -> dict[str, str]:
    """Short names of the clients created in the app (the register's come from drafting.client_name)."""
    return dict(conn.execute("SELECT id, short_name FROM sop_clients").fetchall())


def create_client(conn: psycopg.Connection, persona_id: str, legal_name: str, short_name: str) -> dict:
    p = _drafter(conn, persona_id)
    legal, short = " ".join(legal_name.split()), " ".join(short_name.split())
    if not 2 <= len(legal) <= 200 or not 2 <= len(short) <= 60:
        raise _refused("invalid", "Give the client's legal name and a short name (2 to 60 characters).")
    taken = [c for c in [*_register_clients().values(),
                         *(_row(r) for r in conn.execute(CLIENTS_SQL).fetchall())]
             if c["legal_name"].lower() == legal.lower()]
    if taken:
        raise _refused("exists", f"{legal} is already in the client library as {taken[0]['short_name']}. "
                                 "Choose it from the library instead.")
    base = SLUG.sub("-", short.lower()).strip("-")[:32] or "client"
    if not base[0].isalnum():
        base = f"c{base}"
    used = set(_register_clients()) | {r[0] for r in conn.execute("SELECT id FROM sop_clients").fetchall()}
    client_id, n = base, 2
    while client_id in used or len(client_id) < 2:
        client_id, n = f"{base}-{n}", n + 1
    conn.execute("INSERT INTO sop_clients (id, tenant_id, legal_name, short_name, status, created_by, confirmed_by, "
                 "confirmed_at) VALUES (%s, 'pqp', %s, %s, 'confirmed', %s, %s, now())",
                 (client_id, legal, short, p.id, p.id))
    append_event(conn, f"user:{p.id}", "sop_client_created",
                 {"client": client_id, "legal_name": legal, "short_name": short, "tenant": "pqp"})
    return client_record(conn, client_id)


def profile_from(pack: dict, values: dict) -> dict:
    """The organisation profile (layers L1-L4) in the shape of drafting/registers/sop-profiles.yaml."""
    profile: dict = {}
    for q in pack["questions"]:
        path, value = q.get("profile"), values.get(q["id"])
        if not path or value is None:
            continue
        *parents, last = path.split(".")
        node = profile
        for part in parents:
            node = node.setdefault(part, {})
        node[last] = value
    return profile


# --- SOPs in progress ----------------------------------------------------------------------------

SESSION_SQL = """
SELECT s.id, s.tenant_id, s.client_id, s.type_id, s.created_by, u.name, s.created_at, s.updated_at, s.answers,
       s.draft_seq
  FROM sop_sessions s JOIN users u ON u.id = s.created_by
"""


def _session_row(r) -> dict:
    return {"id": r[0], "tenant_id": r[1], "client_id": r[2], "type_id": r[3], "created_by": r[4],
            "created_by_name": r[5], "created_at": r[6], "updated_at": r[7], "answers": r[8], "draft_seq": r[9]}


def _session(conn: psycopg.Connection, p: drafting.Persona, session_id: str, client_id: str | None,
             lock: bool = False) -> dict:
    """The session, if this person may work on it, and only for the client they think it is for."""
    try:
        uuid.UUID(str(session_id))
    except ValueError:
        raise _refused("not_found", "This SOP could not be found.") from None
    row = conn.execute(SESSION_SQL + " WHERE s.id = %s" + (" FOR UPDATE OF s" if lock else ""),
                       (session_id,)).fetchone()
    if row is None or row[1] != p.tenant_id:
        raise _refused("not_found", "This SOP could not be found.")
    s = _session_row(row)
    if client_id is not None and client_id != s["client_id"]:
        record = client_record(conn, s["client_id"])
        name = record["short_name"] if record else s["client_id"]
        raise _refused("wrong_client", f"This SOP is for {name}, not for the client on your screen. "
                                       "Nothing was saved. Reload the page to see the right client.")
    return s


def _evaluate(s: dict, client: dict, layout: dict | None = None, draft_ref: str | None = None,
              conn: psycopg.Connection | None = None) -> dict:
    return engine.evaluate(s["type_id"], s["client_id"], s["answers"], layout, client=client,
                           profile=client["profile"], draft_ref=draft_ref,
                           approvals=engine._approvals(conn, s["type_id"]) if conn is not None else None)


def start_session(conn: psycopg.Connection, persona_id: str, type_id: str, client_id: str) -> str:
    p = _drafter(conn, persona_id)
    try:
        packs.load_pack(type_id)
    except PackError as e:
        raise _refused("unknown", str(e)) from e
    if client_record(conn, client_id) is None:
        raise _refused("unknown", "This client is not in the client library.")
    row = conn.execute("INSERT INTO sop_sessions (tenant_id, client_id, type_id, created_by) VALUES (%s, %s, %s, %s) "
                       "RETURNING id", (p.tenant_id, client_id, type_id, p.id)).fetchone()
    return str(row[0])


GENERATED = "This SOP was generated already, so its answers can no longer change. Open the draft from the drafts list."


def save_answers(conn: psycopg.Connection, persona_id: str, session_id: str, client_id: str, patch: dict) -> None:
    """Merge changed answers into the session. Each answer records who gave it; None removes one.
    A consultant who checks a client's answer sends it back unchanged with `checked`: it stays the
    client's answer, and the note says who checked it."""
    p = _drafter(conn, persona_id)
    s = _session(conn, p, session_id, client_id, lock=True)
    if s["draft_seq"] is not None:   # the draft records these answers: they never change afterwards
        raise _refused("conflict", GENERATED)
    _merge(conn, s, patch, by_client=False, checker=p.name)


def _merge(conn: psycopg.Connection, s: dict, patch: dict, *, by_client: bool, allowed: set[str] | None = None,
           checker: str | None = None) -> None:
    pack = packs.load_pack(s["type_id"])
    ids = {q["id"] for q in pack["questions"]} | ({edits.KEY} if not by_client else set())   # never through a client link
    if not isinstance(patch, dict) or not patch or len(patch) > len(ids):
        raise _refused("invalid", "Nothing to save.")
    answers = dict(s["answers"])
    for qid, given in patch.items():
        if qid not in ids or (allowed is not None and qid not in allowed):
            raise _refused("invalid", "This question is not part of this SOP.")
        if given is None:
            answers.pop(qid, None)
            continue
        if not isinstance(given, dict) or "value" not in given:
            raise _refused("invalid", "An answer needs a value.")
        if qid == edits.KEY and edits.problem(given["value"]):
            raise _refused("invalid", edits.problem(given["value"]))
        by = "client" if by_client else (given.get("by") if given.get("by") in ("client", "consultant") else "consultant")
        note = CLIENT_NOTE if by_client else (str(given.get("note") or "").strip()[:300] or None)
        if not by_client and note and note.startswith(CLIENT_NOTE):   # only the client's link writes that note
            note = None
        prev = s["answers"].get(qid) or {}
        if (not by_client and given.get("checked") is True and checker and prev.get("by") == "client"
                and (prev.get("note") or "").startswith(CLIENT_NOTE) and prev.get("value") == given["value"]):
            # a consultant checked the client's own answer, unchanged: it stays the client's
            answers[qid] = {"value": prev["value"], "by": "client", "note": f"{CLIENT_NOTE}; checked by {checker}",
                            "checked": True}
            continue
        answers[qid] = {"value": given["value"], "by": by, "note": note}
    conn.execute("UPDATE sop_sessions SET answers = %s, updated_at = now() WHERE id = %s", (Jsonb(answers), s["id"]))
    s["answers"] = answers


def session_view(conn: psycopg.Connection, persona_id: str, session_id: str, layout: dict | None = None,
                 client_id: str | None = None) -> dict:
    """The session's questions, preview and checks, with its client and invitation."""
    p = drafting.persona(conn, persona_id)
    if p.tenant_id != "pqp":
        raise _refused("not_allowed", "This SOP could not be found.")
    s = _session(conn, p, session_id, client_id)
    client = client_record(conn, s["client_id"])
    if client is None:
        raise _refused("unknown", "This SOP's client is no longer in the client library.")
    result = engine.public(_evaluate(s, client, layout, conn=conn))
    invitation = conn.execute(
        "SELECT i.questions, i.created_at, i.expires_at, i.submitted_at, u.name FROM sop_invitations i "
        "JOIN users u ON u.id = i.created_by WHERE i.session_id = %s ORDER BY i.id DESC LIMIT 1", (s["id"],)).fetchone()
    now = datetime.now(UTC)
    return result | {
        "session": {"id": str(s["id"]), "client": s["client_id"], "type": s["type_id"],
                    "created_by": s["created_by"], "created_by_name": s["created_by_name"],
                    "updated_at": s["updated_at"].isoformat(), "draft_seq": s["draft_seq"],
                    "can_edit": may_draft_sop(p) and s["draft_seq"] is None,
                    "answers": s["answers"]},
        "client_record": {k: client[k] for k in ("id", "legal_name", "short_name", "status", "source",
                                                  "created_by", "created_by_name")},
        "invitation": None if invitation is None else {
            "questions": invitation[0], "created_at": invitation[1].isoformat(), "expires_at": invitation[2].isoformat(),
            "submitted_at": invitation[3].isoformat() if invitation[3] else None, "created_by_name": invitation[4],
            "status": "answered" if invitation[3] else ("open" if invitation[2] > now else "expired")},
    }


def list_sessions(conn: psycopg.Connection, persona_id: str) -> list[dict]:
    p = drafting.persona(conn, persona_id)
    if p.tenant_id != "pqp":
        return []
    rows = conn.execute(SESSION_SQL + " WHERE s.tenant_id = %s AND s.draft_seq IS NULL ORDER BY s.updated_at DESC LIMIT 50",
                        (p.tenant_id,)).fetchall()
    invites = {r[0]: r[1:] for r in conn.execute(
        "SELECT DISTINCT ON (session_id) session_id, expires_at, submitted_at FROM sop_invitations "
        "ORDER BY session_id, id DESC").fetchall()}
    now, out = datetime.now(UTC), []
    for r in rows:
        s = _session_row(r)
        client = client_record(conn, s["client_id"])
        try:
            title = packs.load_pack(s["type_id"])["sop"]["title"]
        except PackError:
            continue
        inv = invites.get(s["id"])
        out.append({"id": str(s["id"]), "client": s["client_id"], "client_name": client["short_name"] if client else s["client_id"],
                    "client_status": client["status"] if client else "unknown", "type": s["type_id"], "title": title,
                    "created_by_name": s["created_by_name"], "updated_at": s["updated_at"].isoformat(),
                    "answered": len(s["answers"]),
                    "invitation": None if inv is None else ("answered" if inv[1] else ("open" if inv[0] > now else "expired"))})
    return out


def generate(conn: psycopg.Connection, persona_id: str, session_id: str, client_id: str, layout: dict | None,
             today: date | None = None) -> dict:
    p = _drafter(conn, persona_id)
    s = _session(conn, p, session_id, client_id, lock=True)
    if s["draft_seq"] is not None:
        raise _refused("conflict", "This SOP was generated already. Open the draft from the documents list.")
    out = engine.generate(conn, p.id, s["type_id"], s["client_id"], s["answers"], layout, today=today)
    conn.execute("UPDATE sop_sessions SET draft_seq = %s, updated_at = now() WHERE id = %s", (out["seq"], s["id"]))
    # the draft records these answers: a client link still open can no longer change them
    conn.execute("UPDATE sop_invitations SET expires_at = now() WHERE session_id = %s AND submitted_at IS NULL "
                 "AND expires_at > now()", (s["id"],))
    _save_profile(conn, p, s, out["seq"])
    return out


def _merged(old: dict, new: dict) -> dict:
    out = dict(old)
    for k, v in new.items():
        out[k] = _merged(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def _save_profile(conn: psycopg.Connection, p: drafting.Persona, s: dict, seq: int) -> None:
    """Keep the company facts an SOP was generated with in its client's profile, for the next SOP.
    Each SOP type adds its own systems, roles and procedures; the shared facts take the latest values."""
    row = conn.execute("SELECT profile FROM sop_clients WHERE id = %s FOR UPDATE", (s["client_id"],)).fetchone()
    if row is None:   # one of the demo clients, whose profile is kept in drafting/registers/
        return
    client = client_record(conn, s["client_id"])
    pack = packs.load_pack(s["type_id"])
    items = [q for q in _evaluate(s, client)["questions"] if q["visible"]]
    values = {q["id"]: q["value"] for q in items}
    facts = profile_from(pack, values)
    changes = next((q["value"] for q in items if q["id"] == edits.KEY), None)
    if changes is not None:   # this SOP type's changes replace the last ones; added roles are offered in every SOP
        facts["client_roles"] = {r["id"]: {"title": r["title"]} for r in changes["roles"]}
    if not facts and changes is None:
        return
    profile = _merged(row[0] or {}, facts)
    if changes is not None:
        profile.setdefault(edits.KEY, {})[s["type_id"]] = changes
        facts[edits.KEY] = {s["type_id"]: changes}
    conn.execute("UPDATE sop_clients SET profile = %s WHERE id = %s", (Jsonb(profile), s["client_id"]))
    append_event(conn, f"user:{p.id}", "sop_client_profile_saved",
                 {"client": s["client_id"], "session": str(s["id"]), "draft": seq, "type": s["type_id"], "facts": facts})


# --- invitations: the client answers the questions sent to it ------------------------------------

def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def invite(conn: psycopg.Connection, persona_id: str, session_id: str, client_id: str, questions: list[str]) -> dict:
    """A 24-hour link for the client to answer these questions of this SOP. A new link replaces any
    earlier one that is still open. Only the token's hash is stored; the link is shown once."""
    p = _drafter(conn, persona_id)
    s = _session(conn, p, session_id, client_id, lock=True)
    if s["draft_seq"] is not None:
        raise _refused("conflict", "This SOP was generated already.")
    client = client_record(conn, s["client_id"])
    visible = {q["id"] for q in _evaluate(s, client)["questions"] if q["visible"]}
    chosen = list(dict.fromkeys(questions))
    if not chosen or any(q not in visible for q in chosen):
        raise _refused("invalid", "Choose questions of this SOP to send to the client.")
    conn.execute("UPDATE sop_invitations SET expires_at = now() WHERE session_id = %s AND submitted_at IS NULL "
                 "AND expires_at > now()", (s["id"],))
    token = secrets.token_urlsafe(32)
    expires = datetime.now(UTC) + timedelta(hours=INVITATION_HOURS)
    conn.execute("INSERT INTO sop_invitations (session_id, token_sha256, questions, created_by, expires_at) "
                 "VALUES (%s, %s, %s, %s, %s)", (s["id"], _token_hash(token), chosen, p.id, expires))
    append_event(conn, f"user:{p.id}", "sop_invitation",
                 {"session": str(s["id"]), "client": s["client_id"], "type": s["type_id"], "questions": chosen,
                  "expires_at": expires.isoformat()})
    return {"token": token, "expires_at": expires.isoformat(), "questions": chosen}


INVITATION_SQL = """
SELECT i.id, i.session_id, i.questions, i.expires_at, i.submitted_at
  FROM sop_invitations i WHERE i.token_sha256 = %s
"""


def _invitation(conn: psycopg.Connection, token: str, lock: bool = False) -> tuple[dict, dict, dict]:
    if not re.fullmatch(r"[A-Za-z0-9_-]{20,100}", token or ""):
        raise _refused("not_found", "This link is not valid.")
    row = conn.execute(INVITATION_SQL + (" FOR UPDATE" if lock else ""), (_token_hash(token),)).fetchone()
    if row is None:
        raise _refused("not_found", "This link is not valid.")
    inv = {"id": row[0], "session_id": row[1], "questions": row[2], "expires_at": row[3], "submitted_at": row[4]}
    s = _session_row(conn.execute(SESSION_SQL + " WHERE s.id = %s" + (" FOR UPDATE OF s" if lock else ""),
                                  (inv["session_id"],)).fetchone())
    return inv, s, client_record(conn, s["client_id"])


QUESTION_KEYS = ("id", "text", "help", "type", "options", "columns", "policy", "required", "value", "roles",
                 "sop_types", "issue")


def invitation_view(conn: psycopg.Connection, token: str) -> dict:
    """What the client sees: its name, the SOP's title and only the questions sent to it."""
    inv, s, client = _invitation(conn, token)
    title = packs.load_pack(s["type_id"])["sop"]["title"]
    head = {"client": client["short_name"], "legal_name": client["legal_name"], "sop": title,
            "expires_at": inv["expires_at"].isoformat()}
    if inv["submitted_at"]:
        return head | {"status": "submitted", "questions": []}
    if s["draft_seq"] is not None:   # PQP generated the SOP: nothing more to answer through this link
        return head | {"status": "closed", "questions": []}
    if inv["expires_at"] <= datetime.now(UTC):
        return head | {"status": "expired", "questions": []}
    sent = set(inv["questions"])
    questions = []
    for q in _evaluate(s, client)["questions"]:
        if q["id"] not in sent or not q["visible"]:
            continue
        item = {k: q.get(k) for k in QUESTION_KEYS}
        if item["value"] is None:
            item["issue"] = None
        if q.get("default") and q["default"]["mode"] == "offer":
            item["default"] = {k: q["default"].get(k) for k in ("value", "note", "class", "mode")}
        questions.append(item)
    return head | {"status": "open", "questions": questions}


def _open(inv: dict, s: dict) -> None:
    """A link works for 24 hours, until the client sends its answers, and never once the SOP is generated."""
    if inv["submitted_at"] or inv["expires_at"] <= datetime.now(UTC) or s["draft_seq"] is not None:
        raise _refused("closed", "This link can no longer be used. Ask your PQP consultant for a new one.")


def answer_invitation(conn: psycopg.Connection, token: str, patch: dict) -> dict:
    inv, s, _ = _invitation(conn, token, lock=True)
    _open(inv, s)
    _merge(conn, s, patch, by_client=True, allowed=set(inv["questions"]))
    return invitation_view(conn, token)


def submit_invitation(conn: psycopg.Connection, token: str) -> dict:
    inv, s, client = _invitation(conn, token, lock=True)
    _open(inv, s)
    sent = set(inv["questions"])
    asked = [q for q in _evaluate(s, client)["questions"] if q["id"] in sent and q["visible"]]
    missing = [q for q in asked if q.get("issue")]
    if missing:
        raise _refused("not_ready", "Some answers are still needed.",
                       [{"label": q["text"], "issue": q["issue"]} for q in missing])
    conn.execute("UPDATE sop_invitations SET submitted_at = now() WHERE id = %s", (inv["id"],))
    append_event(conn, f"client:{s['client_id']}:invitation:{inv['id']}"[:80], "sop_client_answers",
                 {"session": str(s["id"]), "client": s["client_id"], "type": s["type_id"],
                  "answers": {q["id"]: q["value"] for q in asked}})
    return {"status": "submitted"}
