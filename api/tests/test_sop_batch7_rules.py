"""Materials (MA-01 to MA-04), production (PR-01, PR-05, PR-06), packaging (PK-01, PK-02), logbooks and
master records (DC-05, DC-06), returned goods (EV-09) and hygiene (PE-03): the behaviour specific to each,
including markets and client kinds the two synthetic clients do not cover. No database, no AI.

    uv run pytest -q tests/test_sop_batch7_rules.py
"""

import pytest

from tests.test_sop_batch2_rules import applying, evaluate, nodes, text
from tests.test_sop_batch3_rules import complete, table

BATCH7 = ["MA-01", "MA-02", "MA-03", "MA-04", "PR-01", "PR-05", "PR-06", "PK-01", "PK-02", "DC-05", "DC-06", "EV-09", "PE-03"]


@pytest.mark.parametrize("type_id", BATCH7)
@pytest.mark.parametrize("markets", [["EU"], ["US"]])
def test_each_pack_is_complete_for_a_single_market(type_id, markets):
    assert complete(evaluate(type_id, "ferrowmoor", markets=markets))


def test_a_material_is_used_only_once_quality_control_releases_it():
    result = evaluate("MA-01", "ferrowmoor")
    assert [row[0] for row in table(result, "statuses")] == ["Quarantine", "Released", "Rejected"]
    assert {"CH5-5.34", "CH5-5.35", "CFR-211.82b", "CFR-211.87"} <= applying(result)


def test_aseptic_gowning_is_qualified_only_where_sterile_products_are_made():
    sterile = evaluate("PE-03", "ferrowmoor")
    assert "ANX1-7.4" in applying(sterile) and "reassessed at least once a year" in text(sterile)
    plain = evaluate("PE-03", "ferrowmoor", sterile=False)
    assert "ANX1-7.4" not in applying(plain) and "aseptic gowning" not in text(plain)


def test_a_distributor_handles_returns_by_a_risk_based_gdp_process():
    result = evaluate("EV-09", "halcyra", org_types=["distributor"], markets=["EU"], qp_certification=False)
    assert {"GDP-6.3", "CH5-5.70"} <= applying(result) and complete(result)
    assert "GDP-6.3" not in applying(evaluate("EV-09", "ferrowmoor", markets=["EU"]))


def test_an_eu_labelling_change_goes_to_the_authority_before_use():
    eu = evaluate("PK-02", "ferrowmoor", markets=["EU"])
    assert "DIR-61-3" in applying(eu) and "submitted to the competent authority" in text(eu)
    assert "DIR-61-3" not in applying(evaluate("PK-02", "ferrowmoor"))


def test_labels_are_reconciled_and_discrepancies_investigated_before_release():
    result = evaluate("PK-01", "ferrowmoor")
    assert {"pk.recon", "pk.investigate", "pk.destroy"} <= nodes(result)
    assert {"CFR-211.125c", "CH5-5.61", "CFR-211.130e"} <= applying(result)


def test_reprocessing_needs_the_quality_units_approval_first():
    result = evaluate("PR-05", "ferrowmoor")
    assert {"CFR-211.115b", "CH5-5.67"} <= applying(result) and "rp.approve" in nodes(result)
