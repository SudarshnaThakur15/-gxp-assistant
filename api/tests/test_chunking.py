"""Chunk windows start on a sentence, and a bullet in PDF text starts a new sentence for the quote check."""

from app.assurance import quote_context_problem
from app.ingest import MAX_WORDS, OVERLAP_WORDS, chunk_section, overlap_tail
from app.parse import Section

FILLER = [f"line {i} of the opening paragraph runs on and" for i in range(40)]  # no sentence ends


def test_overlap_starts_at_a_sentence_inside_a_line():
    current = FILLER + [
        "the continued manufacture of the product. The impact of the deviation should be",
        "assessed in accordance with a quality risk",
        "management process using an appropriate approach such as described in Part III",
        "of the GMP Guide and the outcome should be recorded with the batch",
        "documentation so that the certifying person can see it later.",
    ]
    tail = overlap_tail(current)
    assert tail[0] == "The impact of the deviation should be"
    assert tail[1:] == current[-4:]


def test_overlap_starts_at_a_bullet():
    current = FILLER + [
        "• production conditions;",
        "• the validation status of facilities, processes and methods, including the",
        "computerised systems used to hold the batch records for the product and",
        "any equipment used in its manufacture, testing and storage at the site;",
        "• examination of finished packs;",
    ]
    assert overlap_tail(current)[0] == "• the validation status of facilities, processes and methods, including the"


def test_overlap_without_a_sentence_start_in_reach_stays_short():
    current = ["word " * 8 + "and"] * 60  # no punctuation anywhere
    tail = overlap_tail(current)
    assert sum(len(line.split()) for line in tail) <= OVERLAP_WORDS


def test_every_window_after_the_first_starts_a_sentence():
    sentences = [f"Sentence {i} explains one requirement for the batch record review in some detail." for i in range(80)]
    lines, line = [], []
    for word in " ".join(sentences).split():  # wrap like a PDF: lines break mid-sentence
        line.append(word)
        if len(line) == 11:
            lines.append(" ".join(line))
            line = []
    lines.append(" ".join(line))
    chunks = chunk_section(Section("3", "Deviations", "\n".join(lines)))
    assert len(chunks) > 1
    assert all(len(c.split()) <= MAX_WORDS + OVERLAP_WORDS * 3 for c in chunks)
    assert all(c.split()[0] == "Sentence" for c in chunks[1:]), [c[:40] for c in chunks]


def test_a_pdf_bullet_ends_the_lead_in_for_the_context_check():
    source = ("Assessment of each batch for certification prior to release may include as appropriate:\n"
              "• batch records, including control reports;\n"
              "• production conditions;")
    assert quote_context_problem("batch records, including control reports;", source) is None
    assert quote_context_problem("release may include as appropriate", source) == "leaves out 'prior to' just before it"


def test_a_lead_in_keeps_its_short_lists():
    from app.ingest import fold_lead_ins
    sections = [
        Section("1", "Approved for marketing authorisation", "These countries are approved:"),
        Section("1.1", "EU countries", "Austria, Belgium"),
        Section("1.2", "EEA", "Iceland, Liechtenstein, Norway"),
        Section("2", "Approved for QP certification", "The following countries are approved:"),
        Section("2.1", "EU countries", "Austria, Belgium"),
        Section("3", "Contact", "Write to the agency."),
        Section("3.1", "Address", "10 South Colonnade"),
    ]
    folded = fold_lead_ins(sections)
    assert [s.path for s in folded] == ["1 Approved for marketing authorisation", "2 Approved for QP certification",
                                        "3 Contact"]
    assert folded[0].text.endswith("1.2 EEA\nIceland, Liechtenstein, Norway")


def test_subsections_with_a_passage_among_them_are_left_alone():
    from app.ingest import fold_lead_ins
    sections = [Section("4", "Steps", "Do the following:"), Section("4.1", "First", "Sign."),
                Section("4.2", "Second", " ".join(["word"] * 60))]
    assert fold_lead_ins(sections) == sections
