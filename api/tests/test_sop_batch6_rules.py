"""Qualification (FE-01), calibration (FE-02), maintenance (FE-03), equipment cleaning (FE-04), premises
cleaning and pest control (FE-05) and process validation (PR-02): the behaviour specific to each,
including markets the two synthetic clients do not cover. No database, no AI.

    uv run pytest -q tests/test_sop_batch6_rules.py
"""

import pytest

from tests.test_sop_batch2_rules import applying, evaluate, nodes, text
from tests.test_sop_batch3_rules import complete


@pytest.mark.parametrize("type_id", ["FE-01", "FE-02", "FE-03", "FE-04", "FE-05", "PR-02"])
@pytest.mark.parametrize("markets", [["EU"], ["US"]])
def test_each_pack_is_complete_for_a_single_market(type_id, markets):
    assert complete(evaluate(type_id, "ferrowmoor", markets=markets))


def test_cleaning_validation_rejects_cleaning_until_it_passes_and_rechecks_manual_cleaning():
    result = evaluate("FE-04", "ferrowmoor")
    assert {"ANX15-10.2", "ANX15-10.6", "ANX15-10.15"} <= applying(result)
    assert "never the only one" in text(result)
    automated = evaluate("FE-04", "ferrowmoor", manual_cleaning=False)
    assert "ANX15-10.15" not in applying(automated) and "Manual cleaning is re-confirmed" not in text(automated)


def test_a_distributor_keeps_its_premises_clean_and_free_of_pests_under_gdp():
    result = evaluate("FE-05", "halcyra", org_types=["distributor"], markets=["EU"], qp_certification=False)
    assert {"GDP-3.2-clean", "GDP-3.2-pest"} <= applying(result) and "EU-CH4-4.29-clean" not in applying(result)
    assert complete(result)


def test_maintenance_with_gmp_impact_goes_through_change_control():
    result = evaluate("FE-03", "ferrowmoor")
    assert {"m.impact", "m.change"} <= nodes(result)
    assert ("m.impact", "m.change") in {(e["from"], e["to"]) for e in result["procedure"]["edges"]}


def test_process_validation_decides_the_release_of_validation_batches_in_advance():
    result = evaluate("PR-02", "ferrowmoor")
    assert {"ANX15-5.14", "ANX15-5.21", "ANX15-5.32", "CFR-211.110a"} <= applying(result)
    assert "decided in the protocol, before they are" in text(result)
