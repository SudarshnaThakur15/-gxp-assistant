"""Corpus metadata rules: every document says how far it can be trusted, and the checks enforce it."""

import copy

import pytest

from app.corpus import check_source, load_and_validate, load_sources

SOURCES = {s.meta.get("code"): s for s in load_sources()}


def problems_after(code: str, change) -> list[str]:
    source = copy.deepcopy(SOURCES[code])
    source.problems = []
    change(source.meta)
    check_source(source)
    return source.problems


def test_corpus_documents_are_valid():
    accepted, _, errors = load_and_validate()
    assert not errors, errors
    assert {s.meta["tenant"] for s in accepted} >= {"public", "pqp"}


@pytest.mark.parametrize("code, change, expected", [
    ("PQP-IP-001", lambda m: m.pop("required_qualifier"), "industry_practice content needs a required_qualifier"),
    ("PQP-CO-004", lambda m: m.pop("required_qualifier"), "unconfirmed content needs a required_qualifier"),
    ("PQP-CO-001", lambda m: m.pop("source_url"), "verified content needs a source_url"),
    ("SOP-QP-020", lambda m: m.pop("confidence"), "confidence must be one of"),
    ("PQP-GL-001", lambda m: m.update(confidence="synthetic"), "missing synthetic-data banner"),
    ("POL-AI-001", lambda m: m.update(confidence="verified", source_url="https://example.org"),
     "synthetic-data banner on a document not marked confidence: synthetic"),
    ("EU-GMP-ANX13", lambda m: m.pop("jurisdiction"), "regulatory documents need a jurisdiction"),
    ("US-CFR-211", lambda m: m.update(jurisdiction="UK"), "unknown jurisdiction"),
    ("DEV-2026-031", lambda m: m.update(client="ferrowmoor"), "does not match tenant/client"),
])
def test_metadata_rule_is_enforced(code, change, expected):
    assert any(expected in p for p in problems_after(code, change))


def test_answers_citing_annex_13_say_where_it_applies():
    assert "Great Britain" in SOURCES["EU-GMP-ANX13"].meta["required_qualifier"]


def test_client_audit_report_stays_in_the_commissioning_clients_wall():
    audit = SOURCES["AUD-2026-004"].meta
    assert (audit["client"], audit["confidentiality"]) == ("halcyra", "client-confidential")
