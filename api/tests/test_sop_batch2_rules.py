"""Complaints (EV-06), recalls (EV-07), reporting to authorities (EV-08), escalation (QS-06),
self-inspection (AU-01), suppliers (AU-02), outsourcing (AU-03), organisation (PE-02) and record
retention (DC-03): the behaviour specific to each. The checks every pack passes are in
test_sop_packs.py. No database, no AI.

    uv run pytest -q tests/test_sop_batch2_rules.py
"""

from datetime import date

from app.sop import engine

TODAY = date(2026, 11, 27)


def evaluate(type_id: str, client: str, **changes) -> dict:
    first = engine.evaluate(type_id, client, {}, today=TODAY)
    answers = {q["id"]: {"value": q["default"]["value"], "by": "client"}
               for q in first["questions"] if q.get("default") and q["default"]["mode"] == "offer" and q["visible"]}
    answers |= {k: {"value": v, "by": "client"} for k, v in changes.items()}
    return engine.evaluate(type_id, client, answers, today=TODAY)


def applying(result: dict) -> set[str]:
    return {c["id"] for c in result["coverage"] if c["applies"]}


def nodes(result: dict) -> set[str]:
    return {n["id"] for n in result["procedure"]["nodes"]}


def edges(result: dict) -> set[tuple[str, str]]:
    return {(e["from"], e["to"]) for e in result["procedure"]["edges"]}


def text(result: dict) -> str:
    """The draft's words, with filled placeholders joined to the text around them."""
    out: list[str] = []

    def walk(x):
        if isinstance(x, list) and x and all(isinstance(v, dict) and "text" in v for v in x):
            out.append("".join(v["text"] for v in x))   # a run of segments
        elif isinstance(x, list):
            for v in x:
                walk(v)
        elif isinstance(x, dict):
            if isinstance(x.get("text"), str):
                out.append(x["text"])
            for v in x.values():
                walk(v)
    walk(result["preview"])
    return "\n".join(out)


def flags(result: dict) -> dict:
    return result["rules"]["flags"]


def test_a_complaint_about_an_adverse_event_goes_to_pharmacovigilance_and_quality_ones_are_checked_for_falsification():
    result = evaluate("EV-06", "ferrowmoor")
    assert {("cmp.ae", "cmp.pv"), ("cmp.quality", "cmp.falsified"), ("cmp.falsified", "cmp.falsified_handle")} <= edges(result)


def test_only_a_qp_site_keeps_the_qp_informed_of_complaints_and_only_a_contract_manufacturer_tells_its_client():
    site, sponsor = evaluate("EV-06", "ferrowmoor"), evaluate("EV-06", "halcyra")
    assert {"cmp.qp", "cmp.contract"} <= nodes(site)
    assert not {"cmp.qp", "cmp.contract"} & nodes(sponsor)
    assert ("cmp.recall", "cmp.capa_needed") in edges(sponsor)   # the dropped step is bypassed


def test_a_recall_can_end_without_a_recall_and_trial_sites_are_covered_only_for_a_sponsor():
    site, sponsor = evaluate("EV-07", "ferrowmoor"), evaluate("EV-07", "halcyra")
    for result in (site, sponsor):
        assert {"rc.no_recall", "rc.end"} <= nodes(result)
    assert "every trial site and country of destination" in text(sponsor)
    assert "every trial site and country of destination" not in text(site)
    assert "As a contract manufacturer" in text(site) and "As a contract manufacturer" not in text(sponsor)


def test_us_reports_appear_only_for_the_us_applications_the_client_holds():
    neither = evaluate("EV-08", "halcyra")
    assert "field alert report" not in text(neither) and "US-CFR-314.81" not in neither["rules"]["cite"]
    nda = evaluate("EV-08", "halcyra", us_nda=True)
    assert "field alert report" in text(nda) and "US-CFR-314.81" in nda["rules"]["cite"]
    bla = evaluate("EV-08", "halcyra", us_bla=True)
    assert "US-CFR-600.14" in bla["rules"]["cite"] and "US-CFR-314.81" not in bla["rules"]["cite"]


def test_only_a_contract_manufacturer_tells_the_authorisation_holder_before_reporting():
    assert "rr.mah" in nodes(evaluate("EV-08", "ferrowmoor"))
    assert "rr.mah" not in nodes(evaluate("EV-08", "halcyra"))


def test_an_issue_that_is_not_escalated_is_recorded_and_ends_there():
    result = evaluate("QS-06", "ferrowmoor")
    assert {("esc.assess", "esc.record"), ("esc.record", "esc.no")} <= edges(result)
    assert ", or when" in text(result)   # the closing line names both ends


def test_self_inspection_areas_follow_what_the_client_does():
    def areas(client):
        return next(q for q in evaluate("AU-01", client)["questions"] if q["id"] == "areas")["value"]
    assert {"production", "premises", "equipment"} <= set(areas("ferrowmoor"))
    assert not {"production", "premises", "equipment"} & set(areas("halcyra"))


def test_a_finding_response_that_is_not_accepted_goes_back_to_the_area():
    kinds = {(e["from"], e["to"], e["kind"]) for e in evaluate("AU-01", "halcyra")["procedure"]["edges"]}
    assert ("si.accept", "si.respond", "rework") in kinds


def test_only_a_manufacturer_traces_its_starting_material_suppliers():
    site, sponsor = evaluate("AU-02", "ferrowmoor"), evaluate("AU-02", "halcyra")
    assert flags(site)["materials_eu"] and flags(site)["materials_us"]
    assert not flags(sponsor)["materials_eu"] and not flags(sponsor)["materials_us"]
    assert "EU-GMP-CH5" in site["rules"]["cite"] and "EU-GMP-CH5" not in sponsor["rules"]["cite"]
    assert "supply chain is traced back" in text(site) and "supply chain is traced back" not in text(sponsor)


def test_only_a_contract_manufacturer_gets_the_contract_acceptor_section():
    site, sponsor = evaluate("AU-03", "ferrowmoor"), evaluate("AU-03", "halcyra")
    def sections(result):
        return {b.get("section") for b in result["preview"] if b["kind"] in ("h2", "h3")}
    assert "acceptor" in sections(site) and "acceptor" not in sections(sponsor)


def test_only_a_site_describes_its_organisation_chart_and_its_key_people():
    site, sponsor = evaluate("PE-02", "ferrowmoor"), evaluate("PE-02", "halcyra")
    assert flags(site)["site_eu"] and not flags(sponsor)["site_eu"]
    assert "reporting relationships of the heads of Production" in text(site)
    assert "reporting relationships of the heads of Production" not in text(sponsor)


def test_retention_periods_follow_what_the_client_does_and_where_it_sells():
    site, sponsor = evaluate("DC-03", "ferrowmoor"), evaluate("DC-03", "halcyra")
    assert {"EU-CH4-4.11-batch", "CFR-211.180a"} <= applying(site) and "EU-CH4-4.11-imp" not in applying(site)
    assert "EU-CH4-4.11-imp" in applying(sponsor) and not {"EU-CH4-4.11-batch", "CFR-211.180a"} & applying(sponsor)
    us_only = evaluate("DC-03", "halcyra", markets=["US"])
    assert not {r for r in applying(us_only) if r.startswith(("EU-", "ANX11-"))}


def test_a_record_under_a_hold_is_kept_and_one_without_is_destroyed_with_approval():
    result = evaluate("DC-03", "ferrowmoor")
    assert {("ret.due", "ret.destroy"), ("ret.due", "ret.keep"), ("ret.keep", "ret.kept")} <= edges(result)
    assert "approved by the record owner and QA" in text(result)
    assert "approved by QA," in text(evaluate("DC-03", "ferrowmoor", destruction_approval="qa"))


def areas_for(**facts) -> list[str]:
    result = evaluate("AU-01", "halcyra", markets=["GB", "EU"], **facts)
    return next(q for q in result["questions"] if q["id"] == "areas")["value"]


def test_an_importer_inspects_its_premises_testing_and_batch_release():
    areas = areas_for(org_types=["importer"], qp_certification=True)
    assert {"premises", "equipment", "quality_control", "batch_release", "distribution"} <= set(areas)
    assert "production" not in areas


def test_a_distributor_is_inspected_against_gdp_including_transport():
    result = evaluate("AU-01", "halcyra", markets=["GB", "EU"], org_types=["distributor"], qp_certification=False)
    assert flags(result)["gdp"] and not flags(result)["gmp"]
    assert "EU-GDP" in result["rules"]["cite"] and "EU-GMP-CH9" not in result["rules"]["cite"]
    assert {"EU-GDP-8.1", "EU-GDP-8.2-external"} <= applying(result)
    assert not {r for r in applying(result) if r.startswith("EU-CH9")}
    assert {"premises", "transport"} <= set(next(q for q in result["questions"] if q["id"] == "areas")["value"])
    assert "check that GDP is applied" in text(result)
    assert "does not replace a self-inspection" in text(result)
    assert "EU-GDP-2.2-viii" in applying(result)
    assert "Responsible Person (of the distributor used) makes sure that self-inspections are carried out" in text(result)
    assert [i["code"] for i in result["issues"]] == ["D-01"]   # only the layout, done in the browser, is left


def test_a_gmp_site_with_a_qp_ties_self_inspection_to_its_quality_system_and_batch_certification():
    result = evaluate("AU-01", "ferrowmoor")
    assert {"EU-GMP-CH1", "EU-GMP-CH9", "EU-GMP-ANX16", "ICH-Q9R1"} <= set(result["rules"]["cite"])
    assert {"EU-CH1-1.4-xvii", "EU-CH1-1.11", "EU-ANX16-1.7.19", "Q9-II.1-audits", "Q10-3.2.4-audits"} <= applying(result)
    assert not [c["id"] for c in result["coverage"] if c["applies"] and not c["met_by"]]
    words = text(result)
    assert "Qualified Person confirms that the self-inspection programme is active and current" in words
    assert "quality system as a whole is effective" in words
    assert "product quality reviews checks that the actions they raise" in words
    assert "results of previous audits and regulatory inspections" in words


def test_a_maker_of_only_active_substances_follows_ich_q7_and_not_chapter_9():
    result = evaluate("AU-01", "ferrowmoor", org_types=["manufacturer"], markets=["EU"], products=["api"],
                      qp_certification=False)
    assert flags(result)["api"] and not flags(result)["part1"]
    assert "ICH-Q7" in result["rules"]["cite"] and "EU-GMP-CH9" not in result["rules"]["cite"]
    assert {"Q7-2.40", "Q7-2.41"} <= applying(result) and not {r for r in applying(result) if r.startswith("EU-")}
    assert "A copy of the report goes to management" in text(result)
    assert not [c["id"] for c in result["coverage"] if c["applies"] and not c["met_by"]]


def test_a_maker_of_atmps_follows_part_iv_and_one_making_both_kinds_follows_both():
    atmp = evaluate("AU-01", "ferrowmoor", org_types=["manufacturer"], markets=["GB"], products=["atmp"])
    assert "EU-GMP-ATMP" in atmp["rules"]["cite"] and "EU-GMP-CH9" not in atmp["rules"]["cite"]
    assert {"ATMP-1.25", "ATMP-1.25-records"} <= applying(atmp)
    assert "corrective and preventive actions" in text(atmp)
    both = evaluate("AU-01", "ferrowmoor", org_types=["manufacturer"], markets=["GB"], products=["medicinal", "atmp"])
    assert {"EU-GMP-ATMP", "EU-GMP-CH9"} <= set(both["rules"]["cite"])
    # the question is only asked of a manufacturer
    sponsor = evaluate("AU-01", "halcyra")
    assert not next(q for q in sponsor["questions"] if q["id"] == "products")["visible"]


def test_a_client_with_two_activities_gets_both_lists_and_both_regimes():
    areas = areas_for(org_types=["qc_lab", "distributor"], qp_certification=False)
    assert {"quality_control", "transport"} <= set(areas)
    result = evaluate("AU-01", "halcyra", markets=["GB", "EU"], org_types=["manufacturer", "distributor"])
    assert {"EU-GMP-CH9", "EU-GDP"} <= set(result["rules"]["cite"])
    assert "check that GMP and GDP are applied" in text(result)


def test_the_scope_lists_areas_in_the_packs_order_whatever_order_they_were_ticked():
    result = evaluate("AU-01", "ferrowmoor", areas=["self_inspection", "premises", "personnel"])
    scope = text(result)
    assert scope.index("personnel matters") < scope.index("premises") < scope.index("the self-inspection programme itself")


def test_outsourcing_defaults_follow_every_activity_the_client_has():
    def outsourced(**facts):
        result = evaluate("AU-03", "halcyra", **facts)
        return set(next(q for q in result["questions"] if q["id"] == "outsourced")["value"])
    assert outsourced(org_types=["distributor"], qp_certification=False) == {"storage_distribution", "services"}
    assert outsourced(org_types=["virtual_sponsor", "qc_lab"]) >= {"manufacturing", "clinical_supply", "services"}


def test_an_sop_asks_only_the_profile_questions_that_can_change_it():
    def asked(type_id, client="ferrowmoor"):
        return {q["id"] for q in evaluate(type_id, client)["questions"]}
    assert "sterile" not in asked("AU-01") and "sterile" in asked("QS-03")
    assert "products" in asked("AU-01") and "products" not in asked("QS-03")
    assert "org_types" not in asked("QS-06") and "markets" in asked("QS-06")
    # the document control facts are asked in every SOP, as the engine fills the control block from them
    assert {"sites", "owner_department", "sop_number", "supersedes", "review_interval", "roles"} <= asked("QS-06")
    # and a US-only client is still asked about markets: another answer would change the SOP
    assert "markets" in asked("AU-01", "halcyra")


def test_data_integrity_is_inspected_on_paper_too_and_gb_clients_cite_the_mhra_guidance():
    paper = areas_for(org_types=["manufacturer"], computerised_systems=False)
    assert "data_integrity" in paper and "computerised" not in paper
    gb = evaluate("AU-01", "ferrowmoor")
    assert {"data_integrity", "computerised"} <= set(next(q for q in gb["questions"] if q["id"] == "areas")["value"])
    assert "MHRA-GXP-DI" in gb["rules"]["cite"] and "MHRA-DI-3.5" in applying(gb)
    assert "for paper and electronic records alike" in text(gb)
    eu = evaluate("AU-01", "ferrowmoor", markets=["EU"])
    assert "MHRA-GXP-DI" not in eu["rules"]["cite"] and "MHRA-DI-3.5" not in applying(eu)
    # a GB client that leaves data integrity out of the programme is told a requirement is not met
    left_out = evaluate("AU-01", "ferrowmoor", areas=["personnel", "premises"])
    assert "MHRA-DI-3.5" in [c["id"] for c in left_out["coverage"] if c["applies"] and not c["met_by"]]
