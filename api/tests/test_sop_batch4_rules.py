"""Quality manual (QS-01), product quality review (QS-04), quality metrics (QS-05), inspections and client
audits (QS-07 with AU-04), data integrity incidents (EV-12), blank forms (DC-04), computerised systems
(FE-08) and consultants (PE-04): the behaviour specific to each, including the client kinds and markets the
two synthetic clients do not cover. The checks every pack passes are in test_sop_packs.py. No database,
no AI.

    uv run pytest -q tests/test_sop_batch4_rules.py
"""

from tests.test_sop_batch2_rules import applying, evaluate, flags, nodes, text
from tests.test_sop_batch3_rules import complete, table

EU_CMO = {"org_types": ["contract_manufacturer"], "markets": ["EU"], "products": ["medicinal"], "qp_certification": True}
EU_DISTRIBUTOR = {"org_types": ["distributor"], "markets": ["EU"], "qp_certification": False}


def test_the_quality_manual_lists_each_process_with_the_clients_own_procedure_or_a_gap():
    result = evaluate("QS-01", "ferrowmoor")
    rows = dict(table(result, "processes"))
    assert rows["Quality risk management"] == "KPS-QA-011 Quality Risk Management"
    assert rows["Complaints"].startswith("[Complaints SOP: not yet written")
    assert "Product quality review" in rows and "QP certification and batch release" in rows
    sponsor = dict(table(evaluate("QS-01", "halcyra", markets=["US"]), "processes"))
    assert "Product quality review" not in sponsor and "QP certification and batch release" not in sponsor
    distributor = evaluate("QS-01", "halcyra", **EU_DISTRIBUTOR)
    assert "GDP-1.2" in applying(distributor) and "EU-CH1-1.7" not in applying(distributor) and complete(distributor)


def test_a_product_quality_review_covers_each_regimes_list_and_is_shared_with_the_mah_when_they_differ():
    gb = evaluate("QS-04", "ferrowmoor")   # a contract manufacturer: the review is shared with the MAH
    assert flags(gb)["shared"] and "EU-CH1-1.11-agreement" in applying(gb)
    areas = [row[0] for row in table(gb, "pqr_content")]
    assert {"Starting and packaging materials", "Batches", "Equipment and utilities"} <= set(areas)
    us_only = evaluate("QS-04", "ferrowmoor", markets=["US"], org_types=["manufacturer"])
    assert not flags(us_only)["shared"] and "Starting and packaging materials" not in [r[0] for r in table(us_only, "pqr_content")]
    assert {"CFR-211.180e", "CFR-211.180e1", "CFR-211.180e2"} <= applying(us_only) and complete(us_only)
    api = evaluate("QS-04", "ferrowmoor", org_types=["manufacturer"], products=["api"])
    assert {"Q7-2.50", "Q7-2.51"} <= applying(api)


def test_a_site_that_makes_products_tracks_process_metrics_and_a_sponsor_tracks_quality_system_ones():
    def metrics(client, **facts):
        return set(next(q for q in evaluate("QS-05", client, **facts)["questions"] if q["id"] == "metrics")["value"])
    assert {"rejections", "oos", "right_first_time", "deviations"} <= metrics("ferrowmoor")
    assert "rejections" not in metrics("halcyra") and "deviations" in metrics("halcyra")


def test_a_contract_acceptor_is_audited_by_its_customers_and_inspected_for_them():
    cmo = evaluate("QS-07", "ferrowmoor", **EU_CMO)
    assert next(q for q in cmo["questions"] if q["id"] == "client_audits")["value"] is True
    assert {"EU-CH7-7.13", "EU-CH7-7.17-audit", "REG1569-13-4"} <= applying(cmo) and complete(cmo)
    sponsor = evaluate("QS-07", "halcyra")
    assert next(q for q in sponsor["questions"] if q["id"] == "client_audits")["value"] is False
    assert {"CFR-211.180c", "CFR-211.180f"} <= applying(sponsor) and "customers and contract givers" not in text(sponsor)


def test_electronic_signatures_bring_part_11_and_annex_11_controls_only_when_records_are_signed_electronically():
    signed = evaluate("FE-08", "ferrowmoor")
    assert {"CFR-11.100a", "CFR-11.70-100", "ANX11-14", "ANX11-15"} <= applying(signed) and complete(signed)
    unsigned = evaluate("FE-08", "ferrowmoor", e_signatures=False)
    assert not {"CFR-11.100a", "ANX11-14"} & applying(unsigned)
    assert "Electronic signatures are unique" not in text(unsigned)
    assert {"cs.urs", "cs.validate", "cs.evaluate", "cs.retire"} <= nodes(signed)


def test_blank_forms_follow_the_mhra_guidance_in_gb_and_the_master_record_rule_in_the_us():
    gb_us = evaluate("DC-04", "ferrowmoor")
    assert {"MHRA-DI-6.7-forms", "MHRA-DI-5.1-proformas", "CFR-211.188a", "EU-CH4-4.1-templates"} <= applying(gb_us)
    eu = evaluate("DC-04", "ferrowmoor", markets=["EU"])
    assert not {r for r in applying(eu) if r.startswith(("MHRA", "CFR"))} and complete(eu)


def test_a_significant_data_integrity_incident_is_notified_in_gb():
    gb = evaluate("EV-12", "ferrowmoor")
    assert {"MHRA-DI-3.9", "MHRA-DI-6.5-reporting", "ANX11-13-incidents"} <= applying(gb)
    assert "notified to the competent authority" in text(gb) and complete(gb)
    eu = evaluate("EV-12", "ferrowmoor", markets=["EU"])
    assert "MHRA-DI-3.9" not in applying(eu) and "notified to the competent authority" not in text(eu)


def test_consultants_are_qualified_and_recorded_under_every_regime():
    result = evaluate("PE-04", "ferrowmoor", markets=["EU", "US"], org_types=["manufacturer"], products=["api"])
    assert {"EU-CH2-2.23", "EU-CH2-2.23-records", "CFR-211.34", "Q7-3.30"} <= applying(result) and complete(result)
