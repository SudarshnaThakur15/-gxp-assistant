-- The fictional demo clients get names that are easier to say aloud. Only the display names
-- change: the ids (halcyra, ferrowmoor) stay, because past audit entries refer to them.
-- A database created after 009 was edited already has these names; this is then a no-op.

UPDATE clients SET name = 'Bluefield Therapeutics' WHERE id = 'halcyra';
UPDATE clients SET name = 'Kingsley Pharma Services' WHERE id = 'ferrowmoor';

UPDATE users SET title = 'Consultant, Bluefield Therapeutics engagement' WHERE id = 'consultant-halcyra';
UPDATE users SET title = 'Consultant, Kingsley Pharma Services engagement' WHERE id = 'consultant-ferrowmoor';
UPDATE users SET title = 'Automated evaluation, Bluefield Therapeutics engagement' WHERE id = 'test-consultant-halcyra';
UPDATE users SET title = 'Automated evaluation, Kingsley Pharma Services engagement' WHERE id = 'test-consultant-ferrowmoor';
