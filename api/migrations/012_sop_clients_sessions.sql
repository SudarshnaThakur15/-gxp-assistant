-- SOP drafting for any client: PQP's client library, SOPs in progress, and client invitations.
--
-- sop_clients     clients created by PQP people for SOP drafting. A new client is 'pending' until a
--                 PQP person other than its creator confirms its profile; only then is it reused.
--                 (The two demo clients come from drafting/registers/ and are confirmed already.)
-- sop_sessions    one SOP being built for one client. The client and SOP type are fixed when the
--                 session is created and can never change: answers can only ever belong to it.
-- sop_invitations a link for the client to answer chosen questions of one session for 24 hours.
--                 Only the SHA-256 of the link's token is kept.
-- Who created, confirmed, invited and answered is also recorded in the audit log.

CREATE TABLE sop_clients (
    id           text PRIMARY KEY CHECK (id ~ '^[a-z0-9][a-z0-9-]{1,39}$'),
    tenant_id    text NOT NULL REFERENCES tenants (id),
    legal_name   text NOT NULL CHECK (length(legal_name) BETWEEN 2 AND 200),
    short_name   text NOT NULL CHECK (length(short_name) BETWEEN 2 AND 60),
    profile      jsonb NOT NULL DEFAULT '{}',
    status       text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'confirmed')),
    created_by   text NOT NULL REFERENCES users (id),
    created_at   timestamptz NOT NULL DEFAULT now(),
    confirmed_by text REFERENCES users (id),
    confirmed_at timestamptz,
    CHECK (confirmed_by IS NULL OR confirmed_by <> created_by),
    CHECK ((status = 'confirmed') = (confirmed_by IS NOT NULL))
);

CREATE UNIQUE INDEX sop_clients_legal_name ON sop_clients (tenant_id, lower(legal_name));

CREATE TABLE sop_sessions (
    id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id  text NOT NULL REFERENCES tenants (id),
    client_id  text NOT NULL,
    type_id    text NOT NULL CHECK (type_id ~ '^[A-Z]{2}-\d{2}$'),
    created_by text NOT NULL REFERENCES users (id),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    answers    jsonb NOT NULL DEFAULT '{}',
    draft_seq  bigint
);

CREATE INDEX sop_sessions_client ON sop_sessions (tenant_id, client_id);

CREATE FUNCTION sop_sessions_keep_client() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.client_id <> OLD.client_id OR NEW.type_id <> OLD.type_id OR NEW.tenant_id <> OLD.tenant_id THEN
        RAISE EXCEPTION 'an SOP session keeps its client and SOP type';
    END IF;
    RETURN NEW;
END $$;

CREATE TRIGGER sop_sessions_client_fixed
    BEFORE UPDATE ON sop_sessions
    FOR EACH ROW EXECUTE FUNCTION sop_sessions_keep_client();

CREATE TABLE sop_invitations (
    id           bigserial PRIMARY KEY,
    session_id   uuid NOT NULL REFERENCES sop_sessions (id),
    token_sha256 text NOT NULL UNIQUE CHECK (token_sha256 ~ '^[0-9a-f]{64}$'),
    questions    text[] NOT NULL CHECK (cardinality(questions) > 0),
    created_by   text NOT NULL REFERENCES users (id),
    created_at   timestamptz NOT NULL DEFAULT now(),
    expires_at   timestamptz NOT NULL,
    submitted_at timestamptz
);

CREATE INDEX sop_invitations_session ON sop_invitations (session_id);
