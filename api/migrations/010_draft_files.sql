-- Word files of document drafts, addressed by their SHA-256. The audit log records which file a
-- draft or an approval produced; the file itself is kept here and can never be changed or removed.

CREATE TABLE draft_files (
    sha256     text PRIMARY KEY CHECK (sha256 ~ '^[0-9a-f]{64}$'),
    filename   text NOT NULL,
    content    bytea NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE FUNCTION draft_files_block_mutation() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'draft_files is append-only: % is not allowed', TG_OP;
END $$;

CREATE TRIGGER draft_files_no_update_delete
    BEFORE UPDATE OR DELETE ON draft_files
    FOR EACH ROW EXECUTE FUNCTION draft_files_block_mutation();

CREATE TRIGGER draft_files_no_truncate
    BEFORE TRUNCATE ON draft_files
    FOR EACH STATEMENT EXECUTE FUNCTION draft_files_block_mutation();
