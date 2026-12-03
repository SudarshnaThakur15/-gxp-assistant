"""SOP drafting engine: an approved knowledge pack plus a client's answers become an SOP draft.

The design is in docs/sop-drafting-engine.md. In short:

  pack (drafting/sop/)      approved wording, questions, decision tables, requirements with verified
                            quotes, and one procedure model per SOP type
  answers                   facts and the client's policy decisions, each recording who gave it
  rules.py                  decision tables decide what applies (deterministic, recorded)
  procedure.py              the procedure model instance: the numbered steps AND the diagram come
                            from it, so the text and the diagram cannot disagree
  document.py               sections, generated tables and coverage of every applicable requirement
  diagram.py                draws the swimlane diagram from the model and a stored layout (the layout
                            itself is computed by ELK in the web tier); one drawing for preview and Word
  engine.py                 evaluate (records nothing), generate (Word file + audit entry), and the
                            hooks the draft list, detail and e-signature review use

No LLM is called anywhere in this package: a draft is complete without one.
"""
