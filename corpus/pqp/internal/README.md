# PQP internal documents

PQP's own approved documents. Everything in this folder except this README is
gitignored: the repository is public, so these files must never be committed.

Put each document here unchanged (Word or PDF) with a metadata file beside it:

```
SOP-XX-000 Title.docx
SOP-XX-000 Title.meta.yaml
```

```yaml
code: SOP-XX-000
title: "..."
version: "1.0"
status: effective
doc_type: sop
effective_date: 2026-01-01
review_date: 2028-01-01
owner: Head of Quality
tenant: pqp
client: null
confidentiality: restricted      # required here, allowed nowhere else
confidence: internal_approved    # required here
```

Safeguards:

- `api/tests/test_confidential.py` fails if any file here other than this README is
  tracked by git, or if the folder stops being ignored.
- `python -m app.ingest` leaves restricted documents out (and withdraws any that
  were ingested earlier). Use `--include-restricted` only against a database the
  hosted demo does not use: once ingested, passages that answer a question are
  sent to the AI provider.
