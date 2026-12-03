"""Out-of-specification investigation (EV-05), sampling and testing (LB-01), method validation (LB-02),
laboratory instruments (LB-03), stability (LB-04) and reference and retention samples (LB-05): the
behaviour specific to each, including markets the two synthetic clients do not cover. Also the FDA data
integrity guidance in DC-04, EV-12 and FE-08. No database, no AI.

    uv run pytest -q tests/test_sop_batch5_rules.py
"""

from tests.test_sop_batch2_rules import applying, evaluate, nodes, text
from tests.test_sop_batch3_rules import complete


def test_an_oos_result_is_invalidated_only_on_clear_evidence_and_us_sites_follow_the_fda_guidance():
    us = evaluate("EV-05", "ferrowmoor")
    assert {"FDA-OOS-invalidate", "FDA-OOS-phase2", "FDA-OOS-solutions", "EU-CH6-6.9"} <= applying(us) and complete(us)
    assert {"oos.assess", "oos.invalidate", "oos.full", "oos.conclude"} <= nodes(us)
    assert "never assumed to be a laboratory error" in text(us)
    eu = evaluate("EV-05", "ferrowmoor", markets=["EU"])
    assert not {r for r in applying(eu) if r.startswith(("FDA", "CFR"))} and complete(eu)


def test_test_records_are_reviewed_with_their_audit_trail_in_the_us():
    result = evaluate("LB-01", "ferrowmoor")
    assert {"FDA-DI-audit-trail", "CFR-211.194a8", "EU-CH6-6.17", "EU-CH6-6.13"} <= applying(result) and complete(result)


def test_a_maker_develops_methods_to_q14_and_a_sponsor_validates_and_verifies_only():
    def develops(client):
        result = evaluate("LB-02", client)
        return next(q for q in result["questions"] if q["id"] == "develops_methods")["value"], result
    value, sponsor = develops("halcyra")
    assert value is False and "Q14-atp" not in applying(sponsor) and "ICH-Q14" not in sponsor["rules"]["cite"]
    maker = evaluate("LB-02", "ferrowmoor", org_types=["manufacturer"])
    assert "Q14-atp" in applying(maker) and complete(maker)
    assert {"EU-CH6-6.37", "EU-CH6-6.38", "EU-CH6-6.40"} <= applying(maker)


def test_a_failed_calibration_takes_the_instrument_out_of_use_and_reaches_back_to_earlier_results():
    result = evaluate("LB-03", "ferrowmoor")
    assert {"li.out", "li.impact"} <= nodes(result) and {"CFR-211.160b4", "ANX15-periodic"} <= applying(result)
    assert "every result obtained with the instrument since its last passing calibration" in text(result)


def test_the_stability_programme_adds_a_batch_each_year_and_reports_market_failures():
    result = evaluate("LB-04", "ferrowmoor", markets=["EU"])
    assert {"EU-CH6-6.32", "EU-CH6-6.33", "EU-CH6-6.35", "EU-CH6-6.36", "Q1-purpose"} <= applying(result)
    assert complete(result) and "ICH-Q1" in result["rules"]["cite"]


def test_retention_samples_follow_the_revised_annex_19_in_the_eu_and_part_211_in_the_us():
    eu = evaluate("LB-05", "ferrowmoor", markets=["EU"])
    assert {"ANX19-3.1", "ANX19-3.2", "ANX19-4.1", "ANX19-8.1"} <= applying(eu) and complete(eu)
    assert "kept in the EEA" in text(eu)
    gb_us = evaluate("LB-05", "ferrowmoor")
    assert not {r for r in applying(gb_us) if r.startswith("ANX19")}
    assert {"CFR-211.170a", "CFR-211.170b", "CFR-211.170b1"} <= applying(gb_us) and complete(gb_us)
    sponsor = evaluate("LB-05", "halcyra")
    assert "CFR-211.170a" not in applying(sponsor)   # no starting materials of its own


def test_the_fda_data_integrity_guidance_applies_to_us_forms_incidents_and_audit_trails():
    forms = evaluate("DC-04", "ferrowmoor")
    assert {"FDA-DI-Q6-forms", "FDA-DI-Q6-replaced"} <= applying(forms) and complete(forms)
    incidents = evaluate("EV-12", "ferrowmoor")
    assert {"FDA-DI-falsification", "FDA-DI-remediate"} <= applying(incidents) and complete(incidents)
    systems = evaluate("FE-08", "ferrowmoor")
    assert "FDA-DI-audit-review" in applying(systems) and complete(systems)
    assert "FDA-DI-QA" not in evaluate("DC-04", "ferrowmoor", markets=["EU"])["rules"]["cite"]
