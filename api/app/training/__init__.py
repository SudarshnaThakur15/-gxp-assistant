"""Training material: editable PowerPoint decks built without an LLM.

  deck.py      the styled deck builder: a list of slide dicts in, a .pptx out (real placeholders, speaker
               notes, text measured so nothing overflows)
  sources.py   every requirement and source the packs hold, so a slide can show a verified quote
  from_sop.py  a deck that trains people on a client's SOP draft (steps, roles, records, rules, quiz)
  topics.py    the catalogue of core GxP topics (drafting/training/topics/*.yaml) as decks
  check.py     the checks every topic and every generated deck must pass

Every quotation on a slide comes from a requirement whose wording pack_check has already verified
against the corpus; the topics' own explanations are marked as authored, like pack wording, and stay
`sme_review` until an expert approves them.
"""
