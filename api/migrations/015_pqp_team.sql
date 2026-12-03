-- PQP's own consultants and Qualified Person replace the fictional PQP personas.
--
-- Existing accounts keep their ids, so every question, draft, signature and audit entry made
-- under them stays with that account; only the names and titles shown in the app change. Two
-- consultant accounts are added, so each client has two consultants. An account has one role,
-- so Emine Cesur and Jack Kelly also take over the auditor and team member accounts: one person,
-- two accounts. The clients and the people at the clients remain fictional.

UPDATE users SET name = 'Damian Larrington', title = 'Co-founder and Qualified Person, reviewer and approver'
    WHERE id = 'qp-reviewer';
UPDATE users SET name = 'Andrew Lovell', title = 'Consultant, Bluefield Therapeutics engagement'
    WHERE id = 'consultant-halcyra';
UPDATE users SET name = 'Tatiana Carvalho', title = 'Consultant, Kingsley Pharma Services engagement'
    WHERE id = 'consultant-ferrowmoor';
UPDATE users SET name = 'Emine Cesur', title = 'Consultant, quality auditor view (read-only)'
    WHERE id = 'pqp-auditor';
UPDATE users SET name = 'Jack Kelly', title = 'Consultant, answers for Commercial and Clinical Operations'
    WHERE id = 'pqp-team';

INSERT INTO users (id, name, title, role, tenant_id, client_ids, can_sign, teams, is_test) VALUES
    ('consultant-halcyra-2', 'Emine Cesur', 'Consultant, Bluefield Therapeutics engagement',
     'qa_analyst', 'pqp', '{halcyra}', false, '{}', false),
    ('consultant-ferrowmoor-2', 'Jack Kelly', 'Consultant, Kingsley Pharma Services engagement',
     'qa_analyst', 'pqp', '{ferrowmoor}', false, '{}', false);
