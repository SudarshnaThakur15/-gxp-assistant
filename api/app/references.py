"""Gate 1, before any rule: which documents the person means.

People rarely write a document's code exactly as it is filed. They write "SOP QA 12", "sop-qa-012",
"SOPQA012", "DEV 26 19", slip a digit ("SOP-QA-061"), or name the document by its title
("the change controll SOP"). The question is read against the documents this person may see:

  - a code written in another format is rewritten as the exact code ("SOP QA 12" -> SOP-QA-012);
  - a code that matches none of their documents is read as a code a single letter or digit away
    (wrong, missing, extra or two swapped) only if the question's own words confirm it (they share a
    word with that document's title). Record numbers run in sequence, so a near code alone is no
    evidence: otherwise the near documents are suggested and none is used;
  - a document named by its title and a document word (SOP, procedure, specification, agreement...)
    gets its code added ("the change control SOP (SOP-QA-020)");
  - misspelled words are corrected against the words of the person's approved documents, for the
    search and the title match only: the question the AI answers keeps the person's own words.
    A real word that does not fit its neighbour ("shelf live") is read as the word one edit away that
    does ("shelf life"), when the pair as written never occurs in those documents and the corrected
    pair occurs often.

Every guess about a document is shown to the person with the document's title, so a wrong reading is
visible, never silent. Only documents the person may see are candidates, and a code that belongs to a
document they may not see is treated exactly like a code that does not exist: nothing reveals it.
"""

import re
from dataclasses import dataclass, field

import psycopg

from app.retrieval import STOPWORDS

SEP = r"[\s\-_./()]*"
INFLECTIONS = ("s", "es", "ed", "d", "ing", "ings", "er", "ers", "ly", "al")  # a word ending, not a typo
CUE = (r"\b(?:sops?|procedures?|polic(?:y|ies)|specs?|specifications?|agreements?|guidelines?|guidances?|"
       r"annex(?:es)?)(?![A-Za-z])")
CUE_WITH_NUMBER = CUE + r"(?:[\s\-]*\d+)?"  # "Annex 11": the code goes after the number
CUE_TYPES = {"sop": {"sop", "policy"}, "pro": {"sop", "policy"}, "pol": {"sop", "policy"},
             "spe": {"specification"}, "agr": {"quality_agreement"}, "gui": {"guideline"}, "ann": {"guideline"}}
TITLE_STOPWORDS = STOPWORDS | {"and", "the", "for", "into", "under", "between", "solution", "injection"}
CODE_PREFIX_MIN_KEY = 5  # shortest code-like token checked for a typo ("QA 2" is not a code)

DOCUMENTS_SQL = """
SELECT d.id, d.code, d.title, d.doc_type, d.fingerprint
  FROM documents d JOIN users u ON u.id = %(persona)s
 WHERE d.status = 'effective'
   AND d.tenant_id IN (u.tenant_id, 'public')
   AND (d.client_id IS NULL OR d.client_id = ANY (u.client_ids))
 ORDER BY d.code
"""
# The words of those documents with their counts, counted in the database. ts_stat takes its query as
# text, so the ids (integers from the query above) are written into it.
WORDS_SQL = ("SELECT word, nentry FROM ts_stat('SELECT to_tsvector(''simple'', text) FROM chunks "
             "WHERE status = ''effective'' AND document_id = ANY (ARRAY[{ids}]::bigint[])')")
TEXTS_SQL = "SELECT text FROM chunks WHERE status = 'effective' AND document_id = ANY (%s)"
PAIR_MIN = 3  # how often a corrected word pair must occur in the person's documents ("shelf life")
WORD = re.compile(r"(?<![A-Za-z0-9\-])[A-Za-z]+(?![A-Za-z0-9\-])")


@dataclass
class Doc:
    code: str
    title: str
    doc_type: str


@dataclass
class Reading:
    text: str          # the question with every document reference written as its exact code
    search_text: str   # `text` with misspelled words corrected: for the search and title match only
    notes: list[str] = field(default_factory=list)     # guesses shown to the person
    changes: list[dict] = field(default_factory=list)  # every change, for the record

    def merged_with(self, earlier: "Reading") -> "Reading":
        """This reading (of a follow-up's rewrite), keeping what an earlier reading of the same message noted."""
        return Reading(self.text, self.search_text, list(dict.fromkeys(earlier.notes + self.notes)),
                       earlier.changes + [c for c in self.changes if c not in earlier.changes])


def osa(a: str, b: str) -> int:
    """Edits between two strings: a letter added, dropped, changed, or two neighbours swapped."""
    prev2, prev = None, list(range(len(b) + 1))
    for i in range(1, len(a) + 1):
        cur = [i] + [0] * len(b)
        for j in range(1, len(b) + 1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (a[i - 1] != b[j - 1]))
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                cur[j] = min(cur[j], prev2[j - 2] + 1)
        prev2, prev = prev, cur
    return prev[-1]


def _segments(code: str) -> list[str]:
    return re.findall(r"[A-Za-z]+|\d+", code)


def _number(digits: str) -> str:
    """A number as people write it: no leading zeros, a year's century optional (2026 -> 26)."""
    if len(digits) == 4 and digits.startswith("20"):
        return digits[2:]
    return digits.lstrip("0") or "0"


def _qualifier_start(segments: list[str]) -> int:
    """Where a trailing revision or status qualifier starts (ICH-Q9[R1], EU-GMP-ANX22[-DRAFT]); people leave it out."""
    for i in range(2, len(segments)):
        if segments[i].isalpha() and segments[i - 1].isdigit():
            return i
    return len(segments)


def code_key(text: str) -> str:
    """What identifies a code however it is written: SOP-QA-012, sop qa 12 and SOPQA012 -> SOPQA12."""
    return "".join(s.upper() if s.isalpha() else _number(s) for s in _segments(text))


def _part(s: str) -> str:
    if s.isalpha():
        return re.escape(s)
    if len(s) == 4 and s.startswith("20"):
        return f"(?:20)?{s[2:]}"
    return f"0*{s.lstrip('0') or '0'}"


def code_pattern(code: str) -> str:
    """A code in any common spelling: any case, any separator or none, leading zeros, the century and a
    trailing revision qualifier optional."""
    segments = _segments(code)
    q = _qualifier_start(segments)
    body = SEP.join(map(_part, segments[:q]))
    if q < len(segments):  # "ICH Q9", "ICH Q9 R1", "ICH Q9(R1)"
        body += rf"(?:[\s\-_./]*\(?{SEP.join(map(_part, segments[q:]))}\)?)?"
    return r"(?<![A-Za-z0-9])" + body + r"(?![A-Za-z0-9])"


def _base(word: str) -> str:
    """A word without its ending: sample, sampled, samples -> sampl."""
    for ending in sorted(INFLECTIONS, key=len, reverse=True) + ["e"]:
        if word.endswith(ending) and len(word) - len(ending) >= 4:
            return word[:-len(ending)]
    return word


def _stem(word: str) -> str:
    return word.lower()[:6]


def _title_stems(title: str) -> set[str]:
    """A title's distinctive words (by stem) and its numbers of two or more digits ("Annex 11")."""
    return ({_stem(w) for w in re.findall(r"[A-Za-z]{4,}", title) if w.lower() not in TITLE_STOPWORDS}
            | set(re.findall(r"(?<![A-Za-z0-9])\d{2,}(?![0-9])", title)))


def _replace_spans(text: str, spans: list[tuple[int, int, str]]) -> str:
    for start, end, new in sorted(spans, reverse=True):
        text = text[:start] + new + text[end:]
    return text


Neighbours = tuple[dict[str, dict[str, int]], dict[str, dict[str, int]]]


def _neighbours(pairs: dict[tuple[str, str], int]) -> Neighbours:
    """Neighbouring words in the documents, with counts: what follows each word, and what comes before it."""
    after: dict[str, dict[str, int]] = {}
    before: dict[str, dict[str, int]] = {}
    for (a, b), n in pairs.items():
        after.setdefault(a, {})[b] = n
        before.setdefault(b, {})[a] = n
    return after, before


def _label(doc: Doc) -> str:
    return f"{doc.code} ({doc.title})"


class Library:
    """The documents one person may see, and the words they contain."""

    _vocab_cache: dict[tuple, tuple[dict[str, int], Neighbours]] = {}

    def __init__(self, docs: list[Doc], vocab: dict[str, int], pairs: dict[tuple[str, str], int] | None = None, *,
                 neighbours: Neighbours | None = None):
        self.docs = {d.code: d for d in docs}
        self.vocab = vocab
        self.after, self.before = neighbours or _neighbours(pairs or {})
        self.by_length: dict[int, list[str]] = {}
        for w in vocab:
            self.by_length.setdefault(len(w), []).append(w)
        self.patterns = [(re.compile(code_pattern(c), re.I), c) for c in sorted(self.docs, key=len, reverse=True)]
        self.keys = {code_key(c): c for c in self.docs}
        for c in self.docs:  # the code without its qualifier, unless another code has that key
            segments = _segments(c)
            self.keys.setdefault(code_key("".join(segments[:_qualifier_start(segments)])), c)
        prefixes = sorted({_segments(c)[0] for c in self.docs}, key=len, reverse=True)
        segment = r"(?:[A-Za-z]{1,3}\d*|\d{1,4}[A-Za-z]?\d*)"
        self.code_like = re.compile(
            rf"(?<![A-Za-z0-9])(?:{'|'.join(map(re.escape, prefixes))})(?:{SEP}{segment}){{1,3}}(?![A-Za-z0-9])", re.I
        ) if prefixes else None

    @classmethod
    def load(cls, conn: psycopg.Connection, persona: str) -> "Library":
        rows = conn.execute(DOCUMENTS_SQL, {"persona": persona}).fetchall()
        docs = [Doc(code, title, doc_type) for _, code, title, doc_type, _ in rows]
        key = tuple((doc_id, fp) for doc_id, _, _, _, fp in rows)
        if key not in cls._vocab_cache:
            ids = ",".join(str(int(r[0])) for r in rows) or "NULL"
            counts = {w: n for w, n in conn.execute(WORDS_SQL.format(ids=ids)).fetchall()
                      if re.fullmatch(r"[a-z]{4,}", w)}
            for w in (w.lower() for d in docs for w in re.findall(r"[A-Za-z]{4,}", d.title)):
                counts[w] = counts.get(w, 0) + 1
            pairs: dict[tuple[str, str], int] = {}
            for (text,) in conn.execute(TEXTS_SQL, ([int(r[0]) for r in rows],)):
                words = re.findall(r"[a-z]+", text.lower())
                for pair in zip(words, words[1:]):
                    pairs[pair] = pairs.get(pair, 0) + 1
            if len(cls._vocab_cache) > 32:
                cls._vocab_cache.clear()
            cls._vocab_cache[key] = (counts, _neighbours(pairs))
        counts, neighbours = cls._vocab_cache[key]
        return cls(docs, counts, neighbours=neighbours)

    # --- codes ---------------------------------------------------------------------

    def _exact_codes(self, text: str, reading: Reading) -> str:
        """Codes written in another format, rewritten as the exact code."""
        found: dict[tuple[int, int], set[str]] = {}
        for pattern, code in self.patterns:
            for m in pattern.finditer(text):
                found.setdefault(m.span(), set()).add(code)
        spans, taken = [], []
        for (start, end), codes in sorted(found.items(), key=lambda x: (x[0][0], -(x[0][1] - x[0][0]))):
            if any(start < e and s < end for s, e in taken):
                continue
            taken.append((start, end))
            written = text[start:end]
            if len(codes) > 1:
                options = " or ".join(_label(self.docs[c]) for c in sorted(codes))
                reading.notes.append(f"“{written}” could be {options}. Ask again with the full code.")
                reading.changes.append({"kind": "ambiguous_code", "written": written, "candidates": sorted(codes)})
                continue
            code = codes.pop()
            if written != code:
                spans.append((start, end, code))
                reading.changes.append({"kind": "code_format", "written": written, "read_as": code})
        return _replace_spans(text, spans)

    def _mistyped_codes(self, text: str, stems: set[str], reading: Reading) -> str:
        """Code-like words that match no document: read as the code a single edit away that the question's
        words confirm (`stems`: the question's title words), if exactly one does; otherwise suggested."""
        if self.code_like is None:
            return text
        known = [m.span() for pattern, _ in self.patterns for m in pattern.finditer(text)]
        spans = []
        for m in self.code_like.finditer(text):
            if any(m.start() < e and s < m.end() for s, e in known):
                continue  # an exact code, perhaps followed by its version ("DEV-2026-019 v1")
            written = re.sub(rf"(?<=\d)(?:{SEP}[A-Za-z]+)+$", "", m.group(0)).strip()  # drop words after it
            key = code_key(written)
            if written in self.docs or key in self.keys or len(key) < CODE_PREFIX_MIN_KEY or not re.search(r"\d", key):
                continue
            close = sorted({c for k, c in self.keys.items() if osa(key, k) <= 1})
            confirmed = [c for c in close if _title_stems(self.docs[c].title) & stems]
            if len(confirmed) == 1:
                doc = self.docs[confirmed[0]]
                spans.append((m.start(), m.start() + len(written), doc.code))
                reading.notes.append(f"No document you can access is coded {written}. It was read as the closest "
                                     f"code, {_label(doc)}: check this is the document you meant.")
                reading.changes.append({"kind": "code_typo", "written": written, "read_as": doc.code})
            elif close:
                options = " or ".join(_label(self.docs[c]) for c in close)
                reading.notes.append(f"No document you can access is coded {written}. Did you mean {options}? "
                                     "Ask again with the exact code.")
                reading.changes.append({"kind": "unknown_code", "written": written, "candidates": close})
            else:
                reading.notes.append(f"No document you can access is coded {written}.")
                reading.changes.append({"kind": "unknown_code", "written": written, "candidates": []})
        return _replace_spans(text, spans)

    # --- words ---------------------------------------------------------------------

    def correct_word(self, word: str) -> str | None:
        """The approved documents' word a misspelled word was meant to be, or None."""
        w = word.lower()
        if len(w) < 5 or w in self.vocab or w in STOPWORDS:
            return None
        limit = 2 if len(w) >= 10 else 1
        best: tuple[int, int, str] | None = None
        for n in range(len(w) - limit, len(w) + limit + 1):
            for v in self.by_length.get(n, ()):
                if v[0] != w[0] and v[1] != w[1]:
                    continue
                if _base(w) == _base(v):
                    continue  # "sampled" is not a misspelling of "samples"
                d = osa(w, v)
                if d <= limit and (best is None or (d, -self.vocab[v]) < best[:2]):
                    best = (d, -self.vocab[v], v)
        return best[2] if best else None

    def correct_in_context(self, word: str, before: str | None, after: str | None) -> str | None:
        """A word that does not fit its neighbour, even if it is a real word: "shelf live" -> "shelf life".
        Read differently only when the pair as written never occurs in the person's documents and a word
        one edit away forms a pair with that neighbour that occurs at least PAIR_MIN times."""
        w = word.lower()
        if len(w) < 4 or w in STOPWORDS:
            return None
        best: tuple[int, str] | None = None
        for anchor, seen in ((before, self.after), (after, self.before)):
            if (anchor is None or len(anchor) < 4 or anchor in STOPWORDS or anchor not in self.vocab
                    or seen.get(anchor, {}).get(w)):
                continue
            for v, n in seen.get(anchor, {}).items():
                if (n >= PAIR_MIN and len(v) >= 4 and abs(len(v) - len(w)) <= 1 and _base(v) != _base(w)
                        and osa(w, v) == 1 and (best is None or (-n, v) < (-best[0], best[1]))):
                    best = (n, v)
        return best[1] if best else None

    def _spelling(self, text: str, reading: Reading) -> str:
        matches = list(WORD.finditer(text))
        words = [m.group(0).lower() for m in matches]
        fixed = [self.correct_word(w) if len(w) >= 5 else None for w in words]
        read = [f or w for f, w in zip(fixed, words)]
        spans = []
        for i, m in enumerate(matches):
            v = fixed[i]
            if v is None:  # neighbours count only when nothing but spaces separates them
                before = read[i - 1] if i > 0 and text[matches[i - 1].end():m.start()].isspace() else None
                after = (read[i + 1] if i + 1 < len(matches) and text[m.end():matches[i + 1].start()].isspace()
                         else None)
                v = self.correct_in_context(words[i], before, after)
            if v is not None:
                reading.changes.append({"kind": "spelling", "written": m.group(0), "read_as": v})
                spans.append((m.start(), m.end(), v))
        return _replace_spans(text, spans)

    # --- titles --------------------------------------------------------------------

    def _titles(self, text: str, search_text: str, reading: Reading) -> str:
        """A document named by its title and a document word gets its code added after that word."""
        cues = list(re.finditer(CUE, search_text, re.I))
        if not cues:
            return text
        types = set().union(*(CUE_TYPES[c.group(0).lower()[:3]] for c in cues))
        named = set(re.findall("|".join(map(re.escape, self.docs)), text)) if self.docs else set()
        candidates = [d for d in self.docs.values() if d.doc_type in types and d.code not in named]
        if not candidates:
            return text
        words = re.findall(r"[A-Za-z]+|\d+", search_text)
        stems = _title_stems(" ".join(words))
        title_stems = {d.code: _title_stems(d.title) for d in candidates}
        # A number the person names that identifies a title ("Annex 13") is decisive: titles carrying
        # another such number are out, however many other words they share ("certification", "batch").
        if named_numbers := {s for s in stems if s.isdigit()} & {s for t in title_stems.values() for s in t}:
            title_stems = {c: s for c, s in title_stems.items() if s & named_numbers}
            candidates = [d for d in candidates if d.code in title_stems]
        # one-word names count only right before the document word: "the deviation SOP", "CAPA procedure"
        before_cue = {_stem(words[i - k]) for i, w in enumerate(words) if re.fullmatch(CUE, w, re.I)
                      for k in (1, 2) if i - k >= 0}
        scores = {}
        for d in candidates:
            matched = title_stems[d.code] & stems
            others = set().union(*(s for c, s in title_stems.items() if c != d.code))
            if len(matched) >= 2 or (len(matched) == 1 and not matched & others and matched & before_cue):
                scores[d.code] = len(matched)
        if not scores:
            return text
        best = max(scores.values())
        chosen = sorted(c for c, s in scores.items() if s == best)
        for code in chosen:
            reading.notes.append(f"Taken to mean {_label(self.docs[code])}.")
            reading.changes.append({"kind": "title", "read_as": code})
        addition = " (" + ", ".join(chosen) + ")"
        if m := re.search(CUE_WITH_NUMBER, text, re.I):
            return text[:m.end()] + addition + text[m.end():]
        return text.rstrip() + addition

    # --- the whole reading ---------------------------------------------------------

    def read(self, question: str) -> Reading:
        reading = Reading(question, question)
        text = self._exact_codes(question, reading)
        stems = _title_stems(self._spelling(text, Reading("", "")))
        text = self._mistyped_codes(text, stems, reading)
        search_text = self._spelling(text, reading)
        text = self._titles(text, search_text, reading)
        search_text = self._titles(search_text, search_text, Reading("", ""))
        reading.text, reading.search_text = text, search_text
        return reading


def read(conn: psycopg.Connection, persona: str, question: str) -> Reading:
    return Library.load(conn, persona).read(question)
