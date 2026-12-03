"""QP certification (RL-02), batch record review (RL-01), emergency unblinding and recall of trial
products (CT-02), oversight of GMP vendors (CT-03), release of trial products (RL-03), their labelling,
supply, returns and destruction (CT-01), suspected falsified products (EV-10) and safety features
(PK-03): the behaviour specific to each, above all the client kinds and markets the two synthetic
clients do not cover. The checks every pack passes are in test_sop_packs.py. No database, no AI.

    uv run pytest -q tests/test_sop_batch3_rules.py
"""

from tests.test_sop_batch2_rules import applying, evaluate, flags, nodes, text

EU_IMPORTER = {"org_types": ["importer"], "markets": ["EU"], "qp_certification": True}
EU_DISTRIBUTOR = {"org_types": ["distributor"], "markets": ["EU"], "qp_certification": False}
EU_MAKER = {"org_types": ["manufacturer"], "markets": ["EU"], "products": ["medicinal"], "qp_certification": True}


def unmet(result: dict) -> list[str]:
    return [c["id"] for c in result["coverage"] if c["applies"] and not c["met_by"]]


def complete(result: dict) -> bool:
    return (not unmet(result) and [i["code"] for i in result["issues"]] == ["D-01"]
            and not [w for w in result["warnings"] if w["code"] == "T-03"])


def table(result: dict, table_id: str) -> list[list[str]]:
    return next(b["rows"] for b in result["preview"] if b["kind"] == "table" and b.get("id") == table_id)


# --- RL-02 QP certification and batch release -------------------------------------------------------

def test_a_qp_site_certifies_after_its_checklist_and_an_eu_importer_also_checks_import_testing():
    result = evaluate("RL-02", "ferrowmoor", **EU_IMPORTER)
    assert flags(result)["qp_site"] and flags(result)["import"]
    assert {"rl.file", "rl.import", "rl.review", "rl.deviation", "rl.certify"} <= nodes(result)
    assert "rl.receive" not in nodes(result)
    points = [row[0] for row in table(result, "qp_checklist")]
    assert any("safety features" in p for p in points) and any("imported batch" in p for p in points)
    assert {"ANX16-1.5.4", "ANX16-1.7.21"} <= applying(result) and complete(result)


def test_a_client_without_its_own_qp_receives_the_certification_and_releases():
    result = evaluate("RL-02", "halcyra")
    assert flags(result)["external"] and not flags(result)["qp_site"]
    assert "rl.receive" in nodes(result) and not {"rl.review", "rl.certify"} & nodes(result)
    assert not [lane for lane in result["procedure"]["lanes"] if lane["role"] == "R-QP"]
    assert "EU-GMP-CH7" in result["rules"]["cite"] and "exercises full responsibility" in text(result)
    assert table(result, "statuses")[0][2] == "Quality Assurance, once the certification is received"


def test_certifying_at_one_site_and_releasing_at_another_adds_the_formal_notification():
    same = evaluate("RL-02", "ferrowmoor")
    other = evaluate("RL-02", "ferrowmoor", transfer_site="other")
    assert "rl.notify" not in nodes(same) and "rl.notify" in nodes(other)
    assert "ANX16-4.3" in applying(other) and complete(other)


# --- RL-01 batch record review and disposition -------------------------------------------------------

def test_an_approved_batch_goes_to_the_qp_in_the_eu_and_gb_and_is_released_by_qa_in_the_us():
    eu_gb = evaluate("RL-01", "ferrowmoor")
    us = evaluate("RL-01", "ferrowmoor", markets=["US"])
    assert "br.to_qp" in nodes(eu_gb) and "br.approve" not in nodes(eu_gb)
    assert "br.approve" in nodes(us) and "br.to_qp" not in nodes(us)
    assert complete(us)


def test_an_api_maker_reviews_by_ich_q7_and_a_virtual_company_reviews_its_contract_manufacturers_records():
    api = evaluate("RL-01", "ferrowmoor", org_types=["manufacturer"], products=["api"])
    assert {"Q7-6.70", "Q7-6.71", "Q7-6.72", "Q7-2.22-release"} <= applying(api) and complete(api)
    sponsor = evaluate("RL-01", "halcyra")
    assert "br.prod" not in nodes(sponsor) and "CFR-211.22a-contract" in applying(sponsor)
    assert "certificate of analysis" in text(sponsor)


# --- CT-02 emergency unblinding and recall of trial products ----------------------------------------

def test_an_eu_sponsor_follows_regulation_2017_1569_and_an_open_label_trial_needs_no_unblinding():
    eu = evaluate("CT-02", "halcyra", markets=["EU"])
    assert {"REG1569-14-recall", "REG1569-14-unblind", "IMP-11.1", "IMP-11.2"} <= applying(eu)
    assert not {r for r in applying(eu) if r.startswith("ANX13")} and complete(eu)
    open_label = evaluate("CT-02", "halcyra", blinded=False)
    assert "ct.unblind" not in nodes(open_label) and "code-break" not in text(open_label)


def test_a_us_sponsor_discontinues_a_risky_investigation_within_five_working_days():
    result = evaluate("CT-02", "halcyra")
    assert {"CFR-312.56d", "CFR-312.56d-time"} <= applying(result)
    assert "no later than 5 working days" in text(result)
    assert "CFR-312.56d" not in applying(evaluate("CT-02", "ferrowmoor"))   # a manufacturer is not the sponsor


# --- CT-03 oversight of GMP vendors -------------------------------------------------------------------

def test_a_sponsor_gives_out_every_gmp_activity_and_an_eu_contract_needs_the_qp_clause():
    sponsor = evaluate("CT-03", "halcyra", markets=["EU", "US"])
    activities = next(q for q in sponsor["questions"] if q["id"] == "vendor_activities")["value"]
    assert set(activities) == {"manufacture", "packaging", "testing", "release", "storage"}
    assert {"REG1569-13-contract", "REG1569-13-subcontract", "CFR-312.52a", "E6-3.6.9"} <= applying(sponsor)
    assert complete(sponsor)
    maker = evaluate("CT-03", "ferrowmoor")
    assert set(next(q for q in maker["questions"] if q["id"] == "vendor_activities")["value"]) == {"testing", "storage"}


# --- RL-03 release of trial products -------------------------------------------------------------------

def test_release_is_two_steps_and_eu_certified_batches_for_gb_sites_are_verified_first():
    result = evaluate("RL-03", "halcyra", listed_imports=True)
    assert "ir.verify" in nodes(result) and "ir.release" in nodes(result)
    assert {"MHRA-IMP-verify", "MHRA-IMP-evidence", "ANX13-43"} <= applying(result) and complete(result)
    plain = evaluate("RL-03", "halcyra")
    assert "ir.verify" not in nodes(plain)
    # a phase left with no steps does not leave an empty heading
    headings = [b["text"] for b in plain["preview"] if b["kind"] == "h3"]
    assert not any(h.endswith("Certification") for h in headings)


def test_an_eu_qp_keeps_the_register_for_five_years_after_the_last_trial():
    result = evaluate("RL-03", "ferrowmoor", markets=["EU"])
    assert {"REG1569-12-register", "REG1569-12-keep", "IMP-8-psf"} <= applying(result) and complete(result)
    assert "five years after the end of the last trial" in text(result)


# --- CT-01 labelling, supply, returns and destruction -------------------------------------------------

def test_labels_follow_each_regime_and_destruction_waits_for_reconciliation():
    result = evaluate("CT-01", "halcyra", markets=["EU", "GB", "US"])
    words = text(result)
    assert "Annex VI to Regulation (EU) No 536/2014" in words and "Clinical Trials Regulations" in words
    assert "Caution: New Drug" in words
    assert {"IMP-6.6-labelling", "MHRA-CT-labelling", "CFR-312.6a", "ANX13-54", "IMP-11.3-reconcile"} <= applying(result)
    assert complete(result)
    kinds = {(e["from"], e["to"], e["kind"]) for e in result["procedure"]["edges"]}
    assert ("is.investigate", "is.reconcile", "rework") in kinds


# --- EV-10 suspected falsified products ----------------------------------------------------------------

def test_an_eu_distributor_reports_at_once_segregates_and_checks_risky_offers():
    result = evaluate("EV-10", "halcyra", **EU_DISTRIBUTOR)
    assert flags(result)["gdp"] and not flags(result)["gmp"]
    assert {"GDP-6.4-inform", "GDP-6.4-segregate", "GDP-5.2-offers", "DIR-80i", "REG161-24"} <= applying(result)
    assert complete(result) and "out-of-range prices" in text(result)


def test_an_eu_manufacturer_does_not_release_a_suspect_product_and_informs_the_authority_and_mah():
    result = evaluate("EV-10", "ferrowmoor", **EU_MAKER)
    assert {"DIR-46g", "REG161-18", "EU-CH8-8.6"} <= applying(result) and complete(result)
    assert not {r for r in applying(result) if r.startswith("GDP-")}


# --- PK-03 safety features -----------------------------------------------------------------------------

def test_safety_features_apply_only_on_the_eu_market_and_differ_for_makers_and_wholesalers():
    gb = evaluate("PK-03", "ferrowmoor")
    assert not applying(gb) and "do not apply in Great Britain" in text(gb)
    maker = evaluate("PK-03", "ferrowmoor", **EU_MAKER)
    assert {"sf.place", "sf.verify", "sf.upload"} <= nodes(maker) and "sf.receive" not in nodes(maker)
    assert {"REG161-14", "REG161-15", "REG161-16", "REG161-33"} <= applying(maker) and complete(maker)
    wholesaler = evaluate("PK-03", "halcyra", **EU_DISTRIBUTOR)
    assert {"sf.receive", "sf.decommission"} <= nodes(wholesaler) and "sf.place" not in nodes(wholesaler)
    assert {"REG161-20", "REG161-22", "REG161-24"} <= applying(wholesaler) and complete(wholesaler)
