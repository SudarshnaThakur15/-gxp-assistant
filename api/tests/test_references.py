from app.references import Doc, Library, code_key, osa

DOCS = [
    Doc("SOP-QA-012", "Deviation Management", "sop"),
    Doc("SOP-QA-015", "Corrective and Preventive Action (CAPA) Management", "sop"),
    Doc("SOP-QA-020", "Change Control", "sop"),
    Doc("SOP-QA-030", "Document and Record Control", "sop"),
    Doc("SOP-QA-060", "Batch Record Review and Batch Disposition", "sop"),
    Doc("SOP-ENG-080", "Cleaning and Disinfection of Isolator ISO-2", "sop"),
    Doc("DEV-2026-019", "Temperature excursion during shipment, batch ALD-26-112", "deviation"),
    Doc("DEV-2026-027", "Grade A settle plate excursion during filling, batch ALD-26-117", "deviation"),
    Doc("EU-GMP-ANX11", "EudraLex Volume 4, Annex 11: Computerised Systems", "guideline"),
    Doc("EU-GMP-ANX22-DRAFT", "EudraLex Volume 4, Annex 22: Artificial Intelligence (consultation draft)", "guideline"),
    Doc("ICH-Q9R1", "ICH Q9(R1): Quality Risk Management", "guideline"),
]
WORDS = ["deviation", "management", "control", "change", "isolator", "cleaning", "released", "release", "batch",
         "timelines", "sample", "samples", "approval"]
LIB = Library(DOCS, {w: 3 for w in WORDS})


def read(q):
    return LIB.read(q)


def test_a_named_annex_number_beats_shared_title_words():
    lib = Library(DOCS + [
        Doc("EU-GMP-ANX13", "EudraLex Volume 4, Annex 13: Investigational Medicinal Products", "guideline"),
        Doc("EU-GMP-ANX16", "EudraLex Volume 4, Annex 16: Certification by a Qualified Person and Batch Release",
            "guideline"),
    ], {w: 3 for w in WORDS})
    r = lib.read("What does Annex 13 say about assessing each batch before certification?")
    assert "EU-GMP-ANX13" in r.text and "EU-GMP-ANX16" not in r.text, r.text
    r = lib.read("What does Annex 16 say about certification of a batch?")
    assert "EU-GMP-ANX16" in r.text and "EU-GMP-ANX13" not in r.text, r.text


def test_edit_distance_counts_a_swap_as_one():
    assert osa("SOPQA21", "SOPQA12") == 1
    assert osa("deviaton", "deviation") == 1


def test_code_key_ignores_format():
    assert code_key("SOP-QA-012") == code_key("sop qa 12") == code_key("SOPQA0012") == "SOPQA12"
    assert code_key("DEV-2026-019") == code_key("dev 26 19")


def test_loose_formats_become_the_exact_code_without_a_notice():
    for q in ("What does SOP QA 12 say?", "what does sop-qa-12 say?", "What does SOPQA012 say?",
              "What does SOP_QA_0012 say?", "What does sop.qa.012 say?"):
        r = read(q)
        assert "SOP-QA-012" in r.text, q
        assert r.notes == [], q
    assert read("summarise DEV 2026 19").text == "summarise DEV-2026-019"
    assert read("summarise dev-26-019").text == "summarise DEV-2026-019"


def test_exact_code_and_its_version_are_left_alone():
    r = read("What does SOP-QA-012 v4.0 say?")
    assert r.text == "What does SOP-QA-012 v4.0 say?" and not r.changes


def test_revision_qualifier_is_optional():
    assert read("what does ICH Q9 say about risk").text == "what does ICH-Q9R1 say about risk"
    assert read("ICH Q9(R1) on risk").text == "ICH-Q9R1 on risk"


def test_mistyped_code_confirmed_by_the_question_is_read_as_that_code_with_a_notice():
    r = read("What does SOP-QA-061 say about batch disposition?")
    assert r.text == "What does SOP-QA-060 say about batch disposition?"
    assert "SOP-QA-061" in r.notes[0] and "SOP-QA-060 (Batch Record Review and Batch Disposition)" in r.notes[0]


def test_mistyped_code_is_not_guessed_without_confirming_words():
    r = read("Tell me about DEV-2026-021")  # record numbers run in sequence: a near number is another record
    assert r.text == "Tell me about DEV-2026-021"
    assert "Did you mean DEV-2026-027" in r.notes[0]


def test_two_equally_close_codes_are_suggested_not_chosen():
    r = read("What does SOP-QA-021 say about timelines?")
    assert "SOP-QA-021" in r.text
    assert "SOP-QA-012 (Deviation Management) or SOP-QA-020 (Change Control)" in r.notes[0]


def test_the_question_words_pick_between_close_codes():
    assert "SOP-QA-012" in read("What does SOP-QA-021 say about deviation timelines?").text


def test_unknown_code_is_reported():
    r = read("What does SOP-QA-099 say?")
    assert r.notes == ["No document you can access is coded SOP-QA-099."]


def test_short_tokens_are_not_codes():
    assert not read("Does QA 2 sign off?").changes


def test_document_named_by_misspelled_title_gets_its_code():
    r = read("What does the deviaton managment SOP say about timelines?")
    assert r.text == "What does the deviaton managment SOP (SOP-QA-012) say about timelines?"
    assert r.search_text == "What does the deviation management SOP (SOP-QA-012) say about timelines?"
    assert r.notes == ["Taken to mean SOP-QA-012 (Deviation Management)."]
    assert "SOP-QA-020" in read("what does the change controll procedure say about approval").text
    assert "SOP-ENG-080" in read("what does the isolater sop require").text


def test_one_word_title_counts_only_right_before_the_document_word():
    assert "SOP-QA-012" in read("what does the deviation SOP say?").text
    assert not read("does the SOP say anything about deviation?").changes


def test_title_needs_a_document_word():
    assert not read("How does change control work?").changes


def test_shared_title_words_do_not_name_a_document():
    assert not read("what does the management SOP say?").changes  # deviation or CAPA management


def test_annex_by_number():
    assert read("what does Annex 11 say").text == "what does Annex 11 (EU-GMP-ANX11) say"
    assert "EU-GMP-ANX11" in read("what does annex11 say").text


def test_spelling_is_corrected_for_the_search_only():
    r = read("Can batch ALD-26-117 be relesed?")
    assert r.text == "Can batch ALD-26-117 be relesed?"
    assert r.search_text == "Can batch ALD-26-117 be released?"
    assert r.notes == []


PAIRS = {("shelf", "life"): 12, ("live", "organisms"): 4, ("batch", "record"): 9, ("batch", "recall"): 1}
CONTEXT_LIB = Library(DOCS, {w: 3 for w in WORDS + ["shelf", "life", "live", "organisms", "record"]}, PAIRS)


def test_a_real_word_that_does_not_fit_its_neighbour_is_read_as_the_one_that_does():
    r = CONTEXT_LIB.read("what is the shelf live of BLF-201 ?")
    assert r.search_text == "what is the shelf life of BLF-201 ?"
    assert r.text == "what is the shelf live of BLF-201 ?"  # the AI answers the person's own words
    assert r.changes == [{"kind": "spelling", "written": "live", "read_as": "life"}]
    assert CONTEXT_LIB.read("What is the shelf lfie?").search_text == "What is the shelf life?"


def test_a_word_pair_that_occurs_is_left_alone():
    assert not CONTEXT_LIB.read("Are live organisms handled?").changes
    assert not CONTEXT_LIB.read("Who signs the batch record?").changes


def test_a_rare_pair_or_a_separated_neighbour_is_no_evidence():
    assert not CONTEXT_LIB.read("Who starts a batch recal?").changes  # "batch recall" occurs only once
    assert not CONTEXT_LIB.read("Check the shelf. Live data?").changes
    assert not LIB.read("what is the shelf live?").changes  # no word pairs known


def test_word_endings_are_not_misspellings():
    assert not read("How are materials sampled?").changes


def test_no_documents_no_changes():
    assert not Library([], {}).read("What does SOP QA 12 say?").changes
