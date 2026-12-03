-- The knowledge pack library (docs/knowledge-pack-library.md): pack versions, SME decisions per region,
-- feedback on pack items, and reference templates. Every action is also recorded in the audit log.
--
-- pack_versions   each content state of a pack, registered when first seen, with a fingerprint per
--                 region of the content that applies to it (to tell which regions a change affects).
-- pack_decisions  SME decisions (electronic signatures) per region, and approvals carried over to a
--                 new version for regions it did not change. Append-only.
-- pack_feedback   feedback on one item of a pack, or on the whole pack. Its text never changes; only
--                 its status does.
-- pack_references reference templates uploaded by SMEs. Kept until deleted explicitly; a deletion
--                 removes the file and keeps the record (who, when, why, and the file's fingerprint).

CREATE TABLE pack_versions (
    pack_id       text NOT NULL,
    version_no    integer NOT NULL CHECK (version_no > 0),
    sha256        text NOT NULL CHECK (sha256 ~ '^[0-9a-f]{64}$'),
    label         text NOT NULL,
    regions       text[] NOT NULL CHECK (cardinality(regions) > 0),
    region_prints jsonb NOT NULL,
    snapshot      jsonb NOT NULL,
    summary       text NOT NULL,
    created_at    timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (pack_id, version_no),
    UNIQUE (pack_id, sha256)
);

CREATE TABLE pack_decisions (
    id           bigserial PRIMARY KEY,
    pack_id      text NOT NULL,
    version_no   integer NOT NULL,
    region       text NOT NULL,
    decision     text NOT NULL CHECK (decision IN ('approved', 'changes_requested')),
    signer       text NOT NULL REFERENCES users (id),
    signer_name  text NOT NULL,
    meaning      text NOT NULL,
    reason       text,
    carried_from integer,
    signed_at    timestamptz NOT NULL DEFAULT now(),
    audit_seq    bigint NOT NULL,
    FOREIGN KEY (pack_id, version_no) REFERENCES pack_versions (pack_id, version_no),
    CHECK (carried_from IS NULL OR (decision = 'approved' AND carried_from < version_no))
);

CREATE INDEX pack_decisions_version ON pack_decisions (pack_id, version_no, region);

CREATE FUNCTION pack_library_append_only() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION '% is append-only: % is not allowed', TG_TABLE_NAME, TG_OP;
END $$;

CREATE TRIGGER pack_versions_append_only BEFORE UPDATE OR DELETE ON pack_versions
    FOR EACH ROW EXECUTE FUNCTION pack_library_append_only();
CREATE TRIGGER pack_decisions_append_only BEFORE UPDATE OR DELETE ON pack_decisions
    FOR EACH ROW EXECUTE FUNCTION pack_library_append_only();

CREATE TABLE pack_feedback (
    id            bigserial PRIMARY KEY,
    pack_id       text NOT NULL,
    version_no    integer NOT NULL,
    item_kind     text NOT NULL,
    item_id       text NOT NULL,
    item_label    text NOT NULL,
    author        text NOT NULL REFERENCES users (id),
    created_at    timestamptz NOT NULL DEFAULT now(),
    body          text NOT NULL CHECK (length(body) BETWEEN 2 AND 5000),
    proposed_text text CHECK (proposed_text IS NULL OR length(proposed_text) <= 5000),
    status        text NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'accepted', 'not_accepted', 'resolved')),
    status_reason text,
    status_by     text REFERENCES users (id),
    status_at     timestamptz,
    resolved_in   integer,
    FOREIGN KEY (pack_id, version_no) REFERENCES pack_versions (pack_id, version_no),
    CHECK (status <> 'not_accepted' OR status_reason IS NOT NULL),
    CHECK (status <> 'resolved' OR resolved_in IS NOT NULL)
);

CREATE INDEX pack_feedback_pack ON pack_feedback (pack_id, created_at);

CREATE FUNCTION pack_feedback_keep_text() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'feedback is never deleted';
    END IF;
    IF NEW.body IS DISTINCT FROM OLD.body OR NEW.proposed_text IS DISTINCT FROM OLD.proposed_text
       OR NEW.author <> OLD.author OR NEW.created_at <> OLD.created_at OR NEW.pack_id <> OLD.pack_id
       OR NEW.version_no <> OLD.version_no OR NEW.item_kind <> OLD.item_kind OR NEW.item_id <> OLD.item_id THEN
        RAISE EXCEPTION 'feedback text and its subject never change; only its status does';
    END IF;
    RETURN NEW;
END $$;

CREATE TRIGGER pack_feedback_text_fixed BEFORE UPDATE OR DELETE ON pack_feedback
    FOR EACH ROW EXECUTE FUNCTION pack_feedback_keep_text();

CREATE TABLE pack_references (
    id            bigserial PRIMARY KEY,
    pack_id       text NOT NULL,
    filename      text NOT NULL CHECK (length(filename) BETWEEN 1 AND 255),
    content_type  text NOT NULL,
    size_bytes    bigint NOT NULL CHECK (size_bytes > 0),
    sha256        text NOT NULL CHECK (sha256 ~ '^[0-9a-f]{64}$'),
    note          text,
    uploaded_by   text NOT NULL REFERENCES users (id),
    uploaded_at   timestamptz NOT NULL DEFAULT now(),
    content       bytea,
    deleted_by    text REFERENCES users (id),
    deleted_at    timestamptz,
    delete_reason text,
    CHECK ((content IS NULL) = (deleted_at IS NOT NULL)),
    CHECK (deleted_at IS NULL OR (deleted_by IS NOT NULL AND delete_reason IS NOT NULL))
);

CREATE INDEX pack_references_pack ON pack_references (pack_id, uploaded_at);

CREATE FUNCTION pack_references_delete_only_explicitly() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'a reference template record is never removed; delete its file instead';
    END IF;
    IF OLD.deleted_at IS NOT NULL OR NEW.deleted_at IS NULL OR NEW.content IS NOT NULL
       OR NEW.filename <> OLD.filename OR NEW.sha256 <> OLD.sha256 OR NEW.size_bytes <> OLD.size_bytes
       OR NEW.uploaded_by <> OLD.uploaded_by OR NEW.uploaded_at <> OLD.uploaded_at OR NEW.pack_id <> OLD.pack_id
       OR NEW.note IS DISTINCT FROM OLD.note THEN
        RAISE EXCEPTION 'a reference template can only be deleted, once, with who, when and why';
    END IF;
    RETURN NEW;
END $$;

CREATE TRIGGER pack_references_explicit_delete BEFORE UPDATE OR DELETE ON pack_references
    FOR EACH ROW EXECUTE FUNCTION pack_references_delete_only_explicitly();
