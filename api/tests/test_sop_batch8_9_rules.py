"""Distribution (DS-01, DS-02, EV-11) and sterile and shared facilities (FE-06, FE-07, PR-03, PR-04): the
behaviour specific to each, including client kinds the two synthetic clients do not cover. No database,
no AI.

    uv run pytest -q tests/test_sop_batch8_9_rules.py
"""

import pytest

from tests.test_sop_batch2_rules import applying, evaluate, nodes, text
from tests.test_sop_batch3_rules import complete

EU_DISTRIBUTOR = {"org_types": ["distributor"], "markets": ["EU"], "qp_certification": False}


@pytest.mark.parametrize("type_id", ["DS-01", "DS-02", "EV-11"])
def test_an_eu_distributor_meets_every_gdp_requirement(type_id):
    result = evaluate(type_id, "halcyra", **EU_DISTRIBUTOR)
    assert {r for r in applying(result) if r.startswith("GDP-")} and complete(result)


def test_the_responsible_person_approves_partners_and_decides_on_returns():
    result = evaluate("DS-01", "halcyra", **EU_DISTRIBUTOR)
    assert {"GDP-2.2-vi", "GDP-2.2-x-xi", "GDP-5.2", "GDP-5.3"} <= applying(result)
    assert [lane["role"] for lane in result["procedure"]["lanes"]] == ["R-PURCH", "R-RP"]


def test_a_manufacturer_monitors_transport_continuously_and_a_us_site_records_distribution():
    result = evaluate("DS-02", "ferrowmoor")
    assert {"ANX15-6.4", "ANX15-6.2-6.3", "CFR-211.150b"} <= applying(result) and complete(result)


def test_an_excursion_holds_the_product_until_it_is_assessed():
    result = evaluate("EV-11", "ferrowmoor")
    assert {"ex.hold", "ex.assess", "ex.reject", "ex.release"} <= nodes(result) and complete(result)


@pytest.mark.parametrize("type_id", ["FE-06", "FE-07", "PR-04"])
def test_sterile_packs_apply_annex_1_only_to_a_sterile_manufacturer(type_id):
    sterile = evaluate(type_id, "ferrowmoor")
    assert {r for r in applying(sterile) if r.startswith("ANX1-")} and complete(sterile)
    plain = evaluate(type_id, "ferrowmoor", sterile=False)
    assert not {r for r in applying(plain) if r.startswith("ANX1-")}
    assert "does not make sterile products today" in text(plain) and complete(plain)


def test_aseptic_simulation_is_twice_a_year_and_zero_growth():
    result = evaluate("PR-04", "ferrowmoor")
    assert {"ANX1-9.38-freq", "ANX1-9.46", "CFR-211.113b"} <= applying(result)
    assert "about every six months" in text(result)


def test_shared_facilities_set_their_measures_from_a_toxicological_evaluation():
    result = evaluate("PR-03", "ferrowmoor", markets=["EU"])
    assert {"CH5-5.20", "CH5-5.20-dedicate", "CH5-5.22", "ANX15-10.6-tox"} <= applying(result) and complete(result)
