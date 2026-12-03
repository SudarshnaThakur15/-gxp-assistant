-- PQP replaces the NorthBridge CDMO demo.
--
-- PQP is a quality consultancy that also holds an MHRA licence to import investigational
-- medicinal products and certify them through its Qualified Person. Its clients (fictional here)
-- are walled off from each other exactly as a CDMO's are.
--
-- NorthBridge is made inactive, not deleted: the audit trail is append-only and its questions,
-- answers and signatures stay verifiable. Its personas leave the persona switcher; ingestion
-- withdraws its documents once they are no longer in the loaded corpus. PQP gets new personas
-- (new ids), so no NorthBridge history appears in PQP's question lists.

ALTER TABLE tenants DROP CONSTRAINT tenants_kind_check;
ALTER TABLE tenants ADD CONSTRAINT tenants_kind_check CHECK (kind IN ('cdmo', 'biotech', 'consultancy', 'public'));
ALTER TABLE tenants ADD COLUMN active boolean NOT NULL DEFAULT true;

UPDATE tenants SET active = false WHERE id = 'northbridge';

INSERT INTO tenants (id, name, kind) VALUES
    ('pqp', 'PQP Group', 'consultancy');

INSERT INTO clients (id, tenant_id, name) VALUES
    ('halcyra', 'pqp', 'Bluefield Therapeutics'),
    ('ferrowmoor', 'pqp', 'Kingsley Pharma Services');

-- Fictional people. None of them is a member of PQP's real team.
INSERT INTO users (id, name, title, role, tenant_id, client_ids, can_sign, teams, is_test) VALUES
    ('consultant-halcyra', 'Maya Okafor', 'Consultant, Bluefield Therapeutics engagement',
     'qa_analyst', 'pqp', '{halcyra}', false, '{}', false),
    ('consultant-ferrowmoor', 'Ruth Calder', 'Consultant, Kingsley Pharma Services engagement',
     'qa_analyst', 'pqp', '{ferrowmoor}', false, '{}', false),
    ('qp-reviewer', 'Elena Marsh', 'Qualified Person, reviewer and approver',
     'qa_manager', 'pqp', '{halcyra,ferrowmoor}', true, '{quality-assurance,qp-release}', false),
    ('pqp-auditor', 'Owen Price', 'Quality Auditor, read-only',
     'auditor', 'pqp', '{halcyra,ferrowmoor}', false, '{}', false),
    ('pqp-team', 'Leo Brandt', 'Commercial and Clinical Operations lead, answers for both teams',
     'team_member', 'pqp', '{halcyra,ferrowmoor}', false, '{commercial,clinical-operations}', false),
    ('test-consultant-halcyra', 'Test account H', 'Automated evaluation, Bluefield Therapeutics engagement',
     'qa_analyst', 'pqp', '{halcyra}', false, '{}', true),
    ('test-consultant-ferrowmoor', 'Test account F', 'Automated evaluation, Kingsley Pharma Services engagement',
     'qa_analyst', 'pqp', '{ferrowmoor}', false, '{}', true);
