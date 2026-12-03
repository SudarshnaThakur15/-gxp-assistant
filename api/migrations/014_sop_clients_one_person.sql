-- One PQP person may add a client and prepare SOPs for it straight away (decision 11, revised on
-- 27 November 2026). A client is confirmed when it is added, by the person who adds it; there is no
-- second-person confirmation for now (roles may come later). The client's profile is saved from the
-- SOPs generated for it. Clients still waiting under the old rule are confirmed by their creator.

DO $$
DECLARE
    name text;
BEGIN
    SELECT conname INTO name FROM pg_constraint
     WHERE conrelid = 'sop_clients'::regclass AND contype = 'c'
       AND pg_get_constraintdef(oid) LIKE '%confirmed_by <> created_by%';
    IF name IS NOT NULL THEN
        EXECUTE format('ALTER TABLE sop_clients DROP CONSTRAINT %I', name);
    END IF;
END $$;

ALTER TABLE sop_clients ALTER COLUMN status SET DEFAULT 'confirmed';

UPDATE sop_clients SET status = 'confirmed', confirmed_by = created_by, confirmed_at = created_at
 WHERE status = 'pending';
