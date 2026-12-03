"""The Word file of an SOP draft, built from the same blocks as the preview.

A4 portrait pages. Every header carries the document's identity and status (client, title, number,
the draft stamp and the not-compliance-ready notice) and every footer the page number. The first page
holds the title and the document control table, the second the contents, and the procedure itself
starts on the third; definitions, responsibilities, records and references are tables. The flowchart has a landscape section of its own: the PNG drawn from the
stored layout (python-docx cannot embed SVG), on one page whenever its labels stay legible.

Type hierarchy (Arial throughout): title 20 pt, section headings 13 pt with a rule, procedure phases
11 pt, body 10 pt, tables 9 pt, captions and header/footer 7.5 to 8.5 pt.
"""

import io

from docx import Document
from docx.enum.section import WD_ORIENT, WD_SECTION
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK, WD_TAB_ALIGNMENT, WD_TAB_LEADER
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Mm, Pt, RGBColor

FONT = "Arial"
NAVY, INK, GREY = RGBColor(0x1F, 0x3A, 0x5F), RGBColor(0x1C, 0x25, 0x2E), RGBColor(0x55, 0x61, 0x6D)
RED, GREEN = RGBColor(0xB4, 0x23, 0x18), RGBColor(0x1E, 0x7B, 0x4A)
RULE, SHADE, NOTICE_FILL = "9AA8B5", "E8EEF4", "FBEAEA"

PORTRAIT = {"w": 210, "h": 297, "left": 20, "right": 20, "top": 25, "bottom": 18, "header": 9, "footer": 8}
LANDSCAPE = {"w": 297, "h": 210, "left": 12, "right": 12, "top": 23, "bottom": 12, "header": 7, "footer": 5}
TEXT_W_MM = PORTRAIT["w"] - PORTRAIT["left"] - PORTRAIT["right"]       # 170
FIG_W_MM = LANDSCAPE["w"] - LANDSCAPE["left"] - LANDSCAPE["right"]      # 273
FIG_H_MM = 155.0   # what the landscape page leaves for the flowchart under its heading, above caption and key


# --- low-level formatting ------------------------------------------------------------------

# WordprocessingML fixes the order of formatting elements; Word rejects a file that breaks it
ORDER = {
    "pPr": ["pStyle", "keepNext", "keepLines", "pageBreakBefore", "framePr", "widowControl", "numPr",
            "suppressLineNumbers", "pBdr", "shd", "tabs", "suppressAutoHyphens", "kinsoku", "wordWrap",
            "overflowPunct", "topLinePunct", "autoSpaceDE", "autoSpaceDN", "bidi", "adjustRightInd", "snapToGrid",
            "spacing", "ind", "contextualSpacing", "mirrorIndents", "suppressOverlap", "jc", "textDirection",
            "textAlignment", "textboxTightWrap", "outlineLvl", "divId", "cnfStyle", "rPr", "sectPr", "pPrChange"],
    "rPr": ["rStyle", "rFonts", "b", "bCs", "i", "iCs", "caps", "smallCaps", "strike", "dstrike", "outline",
            "shadow", "emboss", "imprint", "noProof", "snapToGrid", "vanish", "webHidden", "color", "spacing", "w",
            "kern", "position", "sz", "szCs", "highlight", "u", "effect", "bdr", "shd", "fitText", "vertAlign",
            "rtl", "cs", "em", "lang", "eastAsianLayout", "specVanish", "oMath"],
    "tcPr": ["cnfStyle", "tcW", "gridSpan", "hMerge", "vMerge", "tcBorders", "shd", "noWrap", "tcMar",
             "textDirection", "tcFitText", "vAlign", "hideMark"],
    "tblPr": ["tblStyle", "tblpPr", "tblOverlap", "bidiVisual", "tblStyleRowBandSize", "tblStyleColBandSize", "tblW",
              "jc", "tblCellSpacing", "tblInd", "tblBorders", "shd", "tblLayout", "tblCellMar", "tblLook"],
    "trPr": ["cnfStyle", "divId", "gridBefore", "gridAfter", "wBefore", "wAfter", "cantSplit", "trHeight",
             "tblHeader", "tblCellSpacing", "jc", "hidden"],
}


def _el(tag: str, **attrs) -> OxmlElement:
    el = OxmlElement(tag)
    for k, v in attrs.items():
        el.set(qn(f"w:{k}"), str(v))
    return el


def _put(parent, child):
    """Add a formatting element where the schema puts it (replacing one of the same kind)."""
    order = ORDER[parent.tag.split("}")[1]]
    name = child.tag.split("}")[1]
    existing = parent.find(child.tag)
    if existing is not None:
        parent.replace(existing, child)
        return child
    later = set(order[order.index(name) + 1:])
    for sibling in parent:
        if sibling.tag.split("}")[1] in later:
            sibling.addprevious(child)
            return child
    parent.append(child)
    return child


def _plain_font(rpr) -> None:
    """Arial for every script, with the template's theme fonts removed (they would win over it)."""
    fonts = rpr.find(qn("w:rFonts"))
    if fonts is None:
        fonts = _put(rpr, _el("w:rFonts"))
    for attr in ("asciiTheme", "hAnsiTheme", "eastAsiaTheme", "cstheme"):
        fonts.attrib.pop(qn(f"w:{attr}"), None)
    for attr in ("ascii", "hAnsi", "eastAsia", "cs"):
        fonts.set(qn(f"w:{attr}"), FONT)


def _style(doc, name: str, *, size: float, bold: bool = False, colour: RGBColor = INK, before: float = 0,
           after: float = 6, keep: bool = False, base: str | None = "Normal"):
    styles = doc.styles
    try:
        style = styles[name]
    except KeyError:
        style = styles.add_style(name, WD_STYLE_TYPE.PARAGRAPH, builtin=name.startswith("toc "))
        if base:
            style.base_style = styles[base]
    style.font.size, style.font.bold, style.font.italic = Pt(size), bold, False
    style.font.color.rgb = colour
    _plain_font(style.element.get_or_add_rPr())
    fmt = style.paragraph_format
    fmt.space_before, fmt.space_after, fmt.keep_with_next = Pt(before), Pt(after), keep
    return style


def _border(ppr, side: str, *, sz: int = 4, colour: str = RULE, space: int = 1) -> None:
    """A rule on one side of a paragraph (sides kept in the schema's order: top, left, bottom, right)."""
    box = ppr.find(qn("w:pBdr"))
    if box is None:
        box = _put(ppr, _el("w:pBdr"))
    rule = _el(f"w:{side}", val="single", sz=sz, space=space, color=colour)
    sides = ["top", "left", "bottom", "right", "between", "bar"]
    for other in box:
        if sides.index(other.tag.split("}")[1]) > sides.index(side):
            other.addprevious(rule)
            return
    box.append(rule)


def _shade(pr, fill: str) -> None:
    _put(pr, _el("w:shd", val="clear", color="auto", fill=fill))


def _field(paragraph, instr: str, placeholder: str = "1", size: float | None = None) -> None:
    """A simple field (PAGE, NUMPAGES): Word fills it in when the page is laid out."""
    fld = _el("w:fldSimple", instr=instr)
    run = paragraph.add_run(placeholder)
    if size:
        run.font.size = Pt(size)
    fld.append(run._r)
    paragraph._p.append(fld)


def _runs(paragraph, segs: list[dict], *, size: float | None = None) -> None:
    for s in segs:
        run = paragraph.add_run(s["text"])
        if s.get("strong"):
            run.bold = True
        if s.get("filled") is False or s.get("kind") == "gap":
            run.font.color.rgb = RED
        if size:
            run.font.size = Pt(size)


def _update_fields_on_open(doc) -> None:
    """Ask Word to refresh the contents (page numbers) when the file is opened."""
    settings = doc.settings.element
    later = ("hdrShapeDefaults", "footnotePr", "endnotePr", "compat", "docVars", "rsids", "mathPr",
             "attachedSchema", "themeFontLang", "clrSchemeMapping", "doNotIncludeSubdocsInStats",
             "doNotAutoCompressPictures", "forceUpgrade", "captions", "readModeInkLockDown", "smartTagType",
             "schemaLibrary", "shapeDefaults", "doNotEmbedSmartTags", "decimalSymbol", "listSeparator")
    flag = _el("w:updateFields", val="true")
    for child in settings:
        if child.tag in {qn(f"w:{t}") for t in later}:
            child.addprevious(flag)
            return
    settings.append(flag)


# --- tables ------------------------------------------------------------------------------------

def _table(doc, widths_mm: list[float], header: list[str] | None = None):
    table = doc.add_table(rows=0, cols=len(widths_mm))
    table.alignment = WD_TABLE_ALIGNMENT.LEFT
    table.autofit = False
    borders = _el("w:tblBorders")
    for side in ("top", "left", "bottom", "right", "insideH", "insideV"):
        borders.append(_el(f"w:{side}", val="single", sz=4, space=0, color=RULE))
    _put(table._tbl.tblPr, borders)
    if header:
        cells = _row(table, widths_mm)
        for cell, text in zip(cells, header):
            _cell_text(cell, [{"text": text, "strong": True}], fill=SHADE)
        _put(table.rows[0]._tr.get_or_add_trPr(), _el("w:tblHeader", val="true"))   # repeated on every page
    return table


def _row(table, widths_mm: list[float]):
    row = table.add_row()
    _put(row._tr.get_or_add_trPr(), _el("w:cantSplit", val="true"))
    for cell, w in zip(row.cells, widths_mm):
        cell.width = Mm(w)
    return row.cells


def _cell_text(cell, segs: list[dict], *, fill: str | None = None, size: float = 9, colour: RGBColor | None = None,
               italic: bool = False, new_paragraph: bool = False) -> None:
    p = cell.add_paragraph() if new_paragraph else cell.paragraphs[0]
    p.paragraph_format.space_after = Pt(1)
    p.paragraph_format.space_before = Pt(1)
    _runs(p, segs, size=size)
    for run in p.runs:
        if colour is not None:
            run.font.color.rgb = colour
        run.italic = italic or None
    if fill:
        _shade(cell._tc.get_or_add_tcPr(), fill)


def _after_table(doc) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.line_spacing = Pt(6)


def _widths(header: list[str], rows: list[list[str]], total: float) -> list[float]:
    """Column widths from how much each column holds: a score column stays narrow, text grows."""
    longest = [max([len(h)] + [len(r[i]) for r in rows if i < len(r)]) for i, h in enumerate(header)]
    weight = [max(6.0, min(float(n), 60.0)) ** 0.8 for n in longest]
    total_w = sum(weight)
    widths = [max(16.0, total * w / total_w) for w in weight]
    scale = total / sum(widths)
    return [w * scale for w in widths]


# --- page furniture ------------------------------------------------------------------------------

def _furniture(section, page: dict, *, meta: str, number: str, stamp: str, approved: bool, notice: str | None,
               signature: str | None, footer: str) -> None:
    width = page["w"] - page["left"] - page["right"]
    section.header.is_linked_to_previous = False
    section.footer.is_linked_to_previous = False
    head = section.header
    for p in head.paragraphs[1:]:
        p._p.getparent().remove(p._p)
    first = head.paragraphs[0]
    first.text = ""
    first.paragraph_format.tab_stops.add_tab_stop(Mm(width), WD_TAB_ALIGNMENT.RIGHT)
    run = first.add_run(meta)
    run.font.size, run.font.color.rgb = Pt(8.5), GREY
    run = first.add_run(f"\t{number}")
    run.font.size, run.bold, run.font.color.rgb = Pt(8.5), True, INK
    p = head.add_paragraph()
    run = p.add_run(stamp)
    run.bold, run.font.size = True, Pt(9)
    run.font.color.rgb = GREEN if approved else RED
    last = p
    if notice:
        last = head.add_paragraph()
        run = last.add_run(notice)
        run.italic, run.font.size, run.font.color.rgb = True, Pt(7.5), RED
    if signature:
        last = head.add_paragraph()
        run = last.add_run(signature)
        run.font.size, run.font.color.rgb = Pt(7.5), INK
    for p in head.paragraphs:
        p.paragraph_format.space_after = Pt(0)
    last.paragraph_format.space_after = Pt(2)
    _border(last._p.get_or_add_pPr(), "bottom", sz=6, space=4)

    foot = section.footer.paragraphs[0]
    foot.text = ""
    foot.paragraph_format.tab_stops.add_tab_stop(Mm(width), WD_TAB_ALIGNMENT.RIGHT)
    _border(foot._p.get_or_add_pPr(), "top", sz=4, space=4)
    run = foot.add_run(footer)
    run.font.size, run.font.color.rgb = Pt(7.5), GREY
    run = foot.add_run("\tPage ")
    run.font.size = Pt(8)
    _field(foot, "PAGE", size=8)
    run = foot.add_run(" of ")
    run.font.size = Pt(8)
    _field(foot, "NUMPAGES", size=8)


def _page(section, page: dict, landscape: bool) -> None:
    section.orientation = WD_ORIENT.LANDSCAPE if landscape else WD_ORIENT.PORTRAIT
    section.page_width, section.page_height = Mm(page["w"]), Mm(page["h"])
    section.left_margin, section.right_margin = Mm(page["left"]), Mm(page["right"])
    section.top_margin, section.bottom_margin = Mm(page["top"]), Mm(page["bottom"])
    section.header_distance, section.footer_distance = Mm(page["header"]), Mm(page["footer"])


# --- the document --------------------------------------------------------------------------------

def build_docx(blocks: list[dict], *, stamp: str, approved: bool, footer: str, title: str, author: str,
               pages: list[tuple[bytes, float, float]] | None, signature: str | None = None) -> bytes:
    doc = Document()
    styles = doc.styles
    defaults = styles.element.find(qn("w:docDefaults"))
    if defaults is not None and defaults.find(qn("w:rPrDefault")) is not None:
        rpr = defaults.find(qn("w:rPrDefault")).find(qn("w:rPr"))
        if rpr is not None:
            _plain_font(rpr)
    normal = _style(doc, "Normal", size=10, after=6, base=None)
    normal.paragraph_format.line_spacing = 1.12
    h1 = _style(doc, "Heading 1", size=13, bold=True, colour=NAVY, before=16, after=6, keep=True)
    _border(h1.element.get_or_add_pPr(), "bottom", sz=6, colour=RULE, space=2)
    _style(doc, "Heading 2", size=11, bold=True, colour=NAVY, before=10, after=4, keep=True)
    _style(doc, "List Bullet", size=10, after=3)
    for level, (size, bold, indent) in {1: (10, True, 0), 2: (9.5, False, 6)}.items():
        toc = _style(doc, f"toc {level}", size=size, bold=bold, after=2, before=3 if level == 1 else 0)
        toc.paragraph_format.left_indent = Mm(indent)
        toc.paragraph_format.tab_stops.add_tab_stop(Mm(TEXT_W_MM), WD_TAB_ALIGNMENT.RIGHT, WD_TAB_LEADER.DOTS)

    title_block = next((b for b in blocks if b["kind"] == "title"), {"text": title, "sub": ""})
    control = next((b for b in blocks if b["kind"] == "control"), {"rows": []})
    number = next((r["text"] for r in control["rows"] if r["label"] == "Version"), "")
    number = number.removeprefix("Draft for review (").removesuffix(")") if "(" in number else "Draft"
    notice = next((b["text"] for b in blocks if b["kind"] == "notice"), None)
    meta = f"{title_block.get('sub', '')} · {title_block['text']}".strip(" ·")
    furniture = {"meta": meta, "number": number, "stamp": stamp, "approved": approved, "notice": notice,
                 "signature": signature, "footer": footer}
    section = doc.sections[0]
    _page(section, PORTRAIT, landscape=False)
    _furniture(section, PORTRAIT, **furniture)
    doc.core_properties.title, doc.core_properties.author = title, author
    landscape = False

    for at, b in enumerate(blocks):
        kind = b["kind"]
        follows = blocks[at + 1]["kind"] if at + 1 < len(blocks) else None
        if kind == "notice":
            p = doc.add_paragraph()
            pr = p._p.get_or_add_pPr()
            _shade(pr, NOTICE_FILL)
            _border(pr, "left", sz=18, colour="B42318", space=6)
            p.paragraph_format.space_after = Pt(10)
            r = p.add_run(b["text"])
            r.bold, r.font.size, r.font.color.rgb = True, Pt(9), RED
        elif kind == "title":
            p = doc.add_paragraph()
            p.paragraph_format.space_before, p.paragraph_format.space_after = Pt(6), Pt(2)
            r = p.add_run(b.get("label", "").upper())
            r.bold, r.font.size, r.font.color.rgb = True, Pt(8.5), GREY
            _put(r._r.get_or_add_rPr(), _el("w:spacing", val=30))
            p = doc.add_paragraph()
            p.paragraph_format.space_after = Pt(2)
            r = p.add_run(b["text"])
            r.bold, r.font.size, r.font.color.rgb = True, Pt(20), NAVY
            p = doc.add_paragraph()
            p.paragraph_format.space_after = Pt(10)
            r = p.add_run(b["sub"])
            r.font.size, r.font.color.rgb = Pt(11), GREY
        elif kind == "control":
            _control(doc, b["rows"])
        elif kind == "toc":
            _contents(doc, b["items"])
        elif kind == "h2":
            if follows == "diagram" and not landscape:   # a section that opens with the flowchart: landscape
                section = doc.add_section(WD_SECTION.NEW_PAGE)
                _page(section, LANDSCAPE, landscape=True)
                _furniture(section, LANDSCAPE, **furniture)
                landscape = True
            elif landscape:
                section = doc.add_section(WD_SECTION.NEW_PAGE)
                _page(section, PORTRAIT, landscape=False)
                _furniture(section, PORTRAIT, **furniture)
                landscape = False
            heading = doc.add_heading(b["text"], level=1)
            if landscape:   # the flowchart's page keeps every millimetre for the chart
                heading.paragraph_format.space_before = Pt(0)
        elif kind == "h3":
            doc.add_heading(b["text"], level=2)
        elif kind == "p":
            _runs(doc.add_paragraph(), b["segments"])
        elif kind == "bullets":
            for item in b["items"]:
                _runs(doc.add_paragraph(style="List Bullet"), item)
        elif kind == "roles":
            widths = [46, 102, 22]
            table = _table(doc, widths, ["Role", "Responsibilities", "Steps"])
            for item in b["items"]:
                role, duties, steps = _row(table, widths)
                _cell_text(role, [{"text": item["title"], "strong": True}])
                _cell_text(role, [{"text": item["role"]}], size=8, colour=GREY, new_paragraph=True)
                _cell_text(duties, item["duties"])
                _cell_text(steps, [{"text": ", ".join(item["steps"]) or "None"}])
            _after_table(doc)
        elif kind == "terms":
            widths = [36, 100, 34]
            table = _table(doc, widths, ["Term", "Definition", "Source"])
            for item in b["items"]:
                term, definition, source = _row(table, widths)
                _cell_text(term, [{"text": item["term"], "strong": True}])
                _cell_text(definition, [{"text": item["definition"]}])
                _cell_text(source, [{"text": item["source"]}], size=8, colour=GREY)
            _after_table(doc)
        elif kind == "records":
            widths = [130, 40]
            table = _table(doc, widths, ["Record", "Made at step"])
            for item in b["items"]:
                record, steps = _row(table, widths)
                _cell_text(record, [{"text": item["record"]}])
                _cell_text(steps, [{"text": ", ".join(item["steps"]) or "Throughout"}])
            _after_table(doc)
        elif kind == "refs":
            widths = [104, 40, 26]
            table = _table(doc, widths, ["Document", "Version", "Applies in"])
            for item in b["items"]:
                ref, version, where = _row(table, widths)
                _cell_text(ref, [{"text": item["title"]}])
                if item.get("note"):
                    _cell_text(ref, [{"text": item["note"]}], size=8, colour=GREY, italic=True, new_paragraph=True)
                _cell_text(version, [{"text": item["version"]}], size=8.5)
                _cell_text(where, [{"text": item["where"]}], size=8.5)
            _after_table(doc)
        elif kind == "related":
            widths = [90, 80]
            table = _table(doc, widths, ["Procedure", "The client's document"])
            for item in b["items"]:
                name, ref = _row(table, widths)
                _cell_text(name, [{"text": item["title"]}])
                _cell_text(ref, [item["doc"]])
            _after_table(doc)
        elif kind == "table":
            if b.get("caption"):
                cap = doc.add_paragraph()
                cap.paragraph_format.keep_with_next = True
                cap.paragraph_format.space_before, cap.paragraph_format.space_after = Pt(4), Pt(3)
                r = cap.add_run(b["caption"])
                r.bold, r.font.size, r.font.color.rgb = True, Pt(9), NAVY
            widths = _widths(b["header"], b["rows"], TEXT_W_MM)
            table = _table(doc, widths, b["header"])
            for row in b["rows"]:
                for cell, text in zip(_row(table, widths), row):
                    _cell_text(cell, [{"text": text}])
            _after_table(doc)
        elif kind == "steps":   # one table per phase: who, which step, what to do and where it leads
            widths = [36, 16, 118]
            table = _table(doc, widths, ["Responsible role", "Step", "Action"])
            for item in b["items"]:
                role, step, action = _row(table, widths)
                _cell_text(role, [{"text": item["role"], "strong": True}])
                _cell_text(step, [{"text": item["step"], "strong": True}], colour=NAVY)
                _cell_text(action, item["segments"], size=9.5)
                for then in item["then"]:
                    p = action.add_paragraph()
                    p.paragraph_format.left_indent = Mm(4)
                    p.paragraph_format.first_line_indent = Mm(-3)
                    p.paragraph_format.space_after = Pt(1)
                    r = p.add_run(f"\u2022 {then}")
                    r.font.size = Pt(9)
            _after_table(doc)
        elif kind == "diagram":
            if pages:
                for i, (png, width_mm, _) in enumerate(pages):
                    if i:
                        doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
                    doc.add_picture(io.BytesIO(png), width=Mm(width_mm))
                    doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
                    doc.paragraphs[-1].paragraph_format.space_after = Pt(2)
                    part = f" (part {i + 1} of {len(pages)})" if len(pages) > 1 else ""
                    cap = doc.add_paragraph()
                    cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    r = cap.add_run((b.get("caption") or "") + part)
                    r.italic, r.font.size, r.font.color.rgb = True, Pt(8.5), GREY
                    if b.get("key"):
                        r = cap.add_run(f" {b['key']}")
                        r.font.size, r.font.color.rgb = Pt(8), GREY
            else:
                _runs(doc.add_paragraph(), [{"text": "Flowchart not laid out.", "filled": False}])
            if follows is not None and landscape:   # back to portrait for the steps
                section = doc.add_section(WD_SECTION.NEW_PAGE)
                _page(section, PORTRAIT, landscape=False)
                _furniture(section, PORTRAIT, **furniture)
                landscape = False
    _update_fields_on_open(doc)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _control(doc, rows: list[dict]) -> None:
    """Document control: label cells shaded, two items to a row, long items across the whole width."""
    widths = [30, 55, 30, 55]
    table = _table(doc, widths)
    pending = []

    def flush():
        cells = _row(table, widths)
        for i, r in enumerate(pending):
            _cell_text(cells[2 * i], [{"text": r["label"], "strong": True}], fill=SHADE, size=8.5)
            _cell_text(cells[2 * i + 1], [{"text": r["text"]}])
        if len(pending) == 1:
            cells[1].merge(cells[3])
        pending.clear()

    for r in rows:
        if r.get("wide"):
            if pending:
                flush()
            cells = _row(table, widths)
            _cell_text(cells[0], [{"text": r["label"], "strong": True}], fill=SHADE, size=8.5)
            merged = cells[1].merge(cells[3])
            _cell_text(merged, [{"text": r["text"], "strong": r["label"] == "Title"}])
        else:
            pending.append(r)
            if len(pending) == 2:
                flush()
    if pending:
        flush()
    _after_table(doc)


def _contents(doc, items: list[dict]) -> None:
    """The table of contents on a page of its own, as a Word field, so Word adds the page numbers;
    until it does, the entries it will show are already there. The content starts on the next page."""
    p = doc.add_paragraph()
    p.paragraph_format.page_break_before = True
    p.paragraph_format.space_before, p.paragraph_format.space_after = Pt(0), Pt(4)
    r = p.add_run("Contents")
    r.bold, r.font.size, r.font.color.rgb = True, Pt(13), NAVY
    paragraphs = []
    for i, item in enumerate(items):
        entry = doc.add_paragraph(style=f"toc {item['level']}")
        if i == 0:
            for el in (_el("w:fldChar", fldCharType="begin"), None, _el("w:fldChar", fldCharType="separate")):
                run = entry.add_run()
                if el is None:
                    instr = _el("w:instrText")
                    instr.set(qn("xml:space"), "preserve")
                    instr.text = ' TOC \\o "1-2" \\h \\z \\u '
                    run._r.append(instr)
                else:
                    run._r.append(el)
        entry.add_run(f"{item['text']}\t")
        paragraphs.append(entry)
    if paragraphs:
        paragraphs[-1].add_run()._r.append(_el("w:fldChar", fldCharType="end"))
    doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
