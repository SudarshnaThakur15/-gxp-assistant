"""The styled PowerPoint builder.

A deck is a dict {title, subtitle, client, presenter, footer, notice, slides: [slide, ...]} and each slide a dict
with a `kind` (title, section, bullets, rule, table, steps, flow, columns, scenario, quiz, answers, record,
sources, agenda), its content and optional `notes` (the speaker notes). The builder places the text, measures it
with the same font metrics PowerPoint's Arial uses (Liberation Sans) and splits a list over several slides rather
than let it overflow.

16:9, Arial throughout. Titles 28 pt, body 20 pt (never below 16 pt), tables 14 pt, footer 10 pt. Titles are real
title placeholders, so the outline view, slide sorter and accessibility reader all work; bullets are in a real body
placeholder; every other element is an ordinary shape or text box the user can edit. Colours follow the Word file.
"""

import io
import re
from functools import lru_cache
from pathlib import Path

from lxml import etree
from PIL import ImageFont
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.opc.constants import RELATIONSHIP_TYPE as RT
from pptx.util import Emu, Inches, Pt

FONTS = Path(__file__).resolve().parents[3] / "drafting" / "sop" / "fonts"
FACE = "Arial"
NAVY, ACCENT, INK, GREY = "1F3A5F", "2F7DA6", "1C252E", "55616D"
LIGHT, RULE, WHITE = "E8EEF4", "9AA8B5", "FFFFFF"
RED, GREEN, AMBER, PALE_RED, PALE_GREEN = "B42318", "1E7B4A", "9A6700", "FBEAEA", "E6F4EC"

W, H = 13.333, 7.5
MX = 0.6                      # side margin
BODY_TOP, BODY_BOTTOM = 1.75, 6.7
BODY_W = W - 2 * MX           # 12.133
BODY_H = BODY_BOTTOM - BODY_TOP
MIN_PT = 16
NS_A = "http://schemas.openxmlformats.org/drawingml/2006/main"
NS_P = "http://schemas.openxmlformats.org/presentationml/2006/main"


# --- text measuring ---------------------------------------------------------------------------

@lru_cache
def _font(bold: bool) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONTS / ("LiberationSans-Bold.ttf" if bold else "LiberationSans-Regular.ttf")), 200)


def width_pt(text: str, pt: float, bold: bool = False) -> float:
    return _font(bold).getlength(text) * pt / 200


def wrap(text: str, pt: float, w_in: float, bold: bool = False) -> list[str]:
    """Words broken into lines no wider than w_in inches."""
    limit, lines = w_in * 72, []
    for para in str(text).split("\n"):
        line = ""
        for word in para.split():
            trial = f"{line} {word}".strip()
            if width_pt(trial, pt, bold) <= limit or not line:
                line = trial
            else:
                lines.append(line)
                line = word
        lines.append(line)
    return lines


def text_h(text: str, pt: float, w_in: float, bold: bool = False, leading: float = 1.2) -> float:
    return len(wrap(plain(text), pt, w_in, bold)) * pt * leading / 72


def plain(text: str) -> str:
    return str(text).replace("**", "")


def runs_of(text: str) -> list[tuple[str, bool]]:
    """`**bold**` markup in a string -> [(text, bold)]."""
    parts = re.split(r"\*\*", str(text))
    return [(p, i % 2 == 1) for i, p in enumerate(parts) if p]


# --- low-level helpers ------------------------------------------------------------------------

def _rgb(hexcode: str) -> RGBColor:
    return RGBColor.from_string(hexcode)


def _drop_style(shape) -> None:
    """The default shape style adds a gradient, outline and shadow from the theme: remove it."""
    st = shape._element.find(qn("p:style"))
    if st is not None:
        shape._element.remove(st)


def _fill(shape, color: str | None, line: str | None = None, line_pt: float = 0.75) -> None:
    if color:
        shape.fill.solid()
        shape.fill.fore_color.rgb = _rgb(color)
    else:
        shape.fill.background()
    if line:
        shape.line.color.rgb = _rgb(line)
        shape.line.width = Pt(line_pt)
    else:
        shape.line.fill.background()
    _drop_style(shape)


def _write(frame, paras: list[dict], *, anchor=MSO_ANCHOR.TOP, margins=(0.0, 0.0, 0.0, 0.0), placeholder=False) -> None:
    """paras: dicts of text, pt, bold, italic, color, align, after (pt), level, bullet."""
    frame.word_wrap = True
    frame.vertical_anchor = anchor
    frame.margin_left, frame.margin_top, frame.margin_right, frame.margin_bottom = (Inches(m) for m in margins)
    bp = frame._txBody.find(qn("a:bodyPr"))
    for child in list(bp):
        bp.remove(child)
    etree.SubElement(bp, qn("a:noAutofit"))
    first = True
    for spec in paras:
        p = frame.paragraphs[0] if first else frame.add_paragraph()
        first = False
        p.alignment = {"c": PP_ALIGN.CENTER, "r": PP_ALIGN.RIGHT}.get(spec.get("align"), PP_ALIGN.LEFT)
        p.space_after = Pt(spec.get("after", 0))
        p.space_before = Pt(0)
        p.line_spacing = spec.get("leading", 1.0)
        if placeholder:
            p.level = spec.get("level", 0)
        elif not spec.get("bullet"):
            _no_bullet(p)
        for text, strong in runs_of(spec["text"]):
            r = p.add_run()
            r.text = text
            f = r.font
            f.name, f.size = FACE, Pt(spec.get("pt", 18))
            f.bold = bool(spec.get("bold")) or strong
            f.italic = bool(spec.get("italic"))
            f.color.rgb = _rgb(spec.get("color", INK))


def _no_bullet(p) -> None:
    pPr = p._p.get_or_add_pPr()
    pPr.set("marL", "0")
    pPr.set("indent", "0")
    for tag in ("a:buNone", "a:buChar", "a:buAutoNum"):
        for old in pPr.findall(qn(tag)):
            pPr.remove(old)
    etree.SubElement(pPr, qn("a:buNone"))


def shape(slide, x, y, w, h, *, fill=None, line=None, kind=MSO_SHAPE.RECTANGLE, radius: float | None = None,
          paras: list[dict] | None = None, anchor=MSO_ANCHOR.TOP, margins=(0.12, 0.08, 0.12, 0.08), name=None, line_pt=0.75):
    s = slide.shapes.add_shape(kind, Inches(x), Inches(y), Inches(w), Inches(h))
    _fill(s, fill, line, line_pt)
    if radius is not None and kind == MSO_SHAPE.ROUNDED_RECTANGLE:
        s.adjustments[0] = radius
    if name:
        s.name = name
    if paras:
        _write(s.text_frame, paras, anchor=anchor, margins=margins)
    return s


def textbox(slide, x, y, w, h, paras, *, anchor=MSO_ANCHOR.TOP, name=None):
    t = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    _write(t.text_frame, paras, anchor=anchor)
    if name:
        t.name = name
    return t


# --- master, theme and slide furniture --------------------------------------------------------

def _theme(prs) -> None:
    """Arial for the theme fonts and the deck's colours, so text a user adds matches."""
    master = prs.slide_master
    part = master.part.part_related_by(RT.THEME)
    root = etree.fromstring(part.blob)
    for tag in ("majorFont", "minorFont"):
        for el in root.iter(f"{{{NS_A}}}{tag}"):
            el.find(f"{{{NS_A}}}latin").set("typeface", FACE)
    scheme = {"dk1": INK, "lt1": WHITE, "dk2": NAVY, "lt2": LIGHT, "accent1": ACCENT, "accent2": NAVY,
              "accent3": GREEN, "accent4": AMBER, "accent5": RED, "accent6": GREY, "hlink": ACCENT, "folHlink": GREY}
    for el in root.iter(f"{{{NS_A}}}clrScheme"):
        for name, val in scheme.items():
            node = el.find(f"{{{NS_A}}}{name}")
            for child in list(node):
                node.remove(child)
            etree.SubElement(node, f"{{{NS_A}}}srgbClr").set("val", val)
    part._blob = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)


def _master(prs) -> None:
    """Placeholder positions, text styles and the furniture every slide shows (top bar, footer rule)."""
    master = prs.slide_master
    for ph in master.placeholders:
        t = ph.placeholder_format.type
        name = str(t)
        if "TITLE" in name:
            ph.left, ph.top, ph.width, ph.height = Inches(MX), Inches(0.62), Inches(BODY_W), Inches(0.95)
        elif "BODY" in name or "OBJECT" in name:
            ph.left, ph.top, ph.width, ph.height = Inches(MX), Inches(BODY_TOP), Inches(BODY_W), Inches(BODY_H)
    root = master._element
    styles = root.find(qn("p:txStyles"))
    title = styles.find(qn("p:titleStyle"))
    for child in list(title):
        title.remove(child)
    title.append(etree.fromstring(
        f'<a:lvl1pPr xmlns:a="{NS_A}" algn="l"><a:lnSpc><a:spcPct val="90000"/></a:lnSpc>'
        f'<a:defRPr sz="2800" b="1"><a:solidFill><a:srgbClr val="{NAVY}"/></a:solidFill>'
        f'<a:latin typeface="{FACE}"/></a:defRPr></a:lvl1pPr>'))
    body = styles.find(qn("p:bodyStyle"))
    for child in list(body):
        body.remove(child)
    for lvl, (marl, size, bullet) in enumerate([(342900, 2000, "•"), (685800, 1800, "–"), (1028700, 1600, "–")], start=1):
        body.append(etree.fromstring(
            f'<a:lvl{lvl}pPr xmlns:a="{NS_A}" marL="{marl}" indent="-285750" algn="l">'
            f'<a:spcBef><a:spcPts val="0"/></a:spcBef><a:buClr><a:srgbClr val="{ACCENT}"/></a:buClr>'
            f'<a:buFont typeface="Arial"/><a:buChar char="{bullet}"/>'
            f'<a:defRPr sz="{size}"><a:solidFill><a:srgbClr val="{INK}"/></a:solidFill><a:latin typeface="{FACE}"/>'
            f'</a:defRPr></a:lvl{lvl}pPr>'))
    tree = master.shapes._spTree
    for i, (x, y, w, h, color) in enumerate([(0, 0, W, 0.14, NAVY), (MX, 6.93, W - 2 * MX, 0.014, RULE)]):
        tree.append(etree.fromstring(
            f'<p:sp xmlns:p="{NS_P}" xmlns:a="{NS_A}"><p:nvSpPr><p:cNvPr id="{900 + i}" name="Furniture {i + 1}"/>'
            f'<p:cNvSpPr/><p:nvPr userDrawn="1"/></p:nvSpPr><p:spPr><a:xfrm><a:off x="{Inches(x)}" y="{Inches(y)}"/>'
            f'<a:ext cx="{Inches(w)}" cy="{Inches(h)}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom>'
            f'<a:solidFill><a:srgbClr val="{color}"/></a:solidFill><a:ln><a:noFill/></a:ln></p:spPr></p:sp>'))


def _footer(slide, deck: dict, n: int, *, dark: bool = False) -> None:
    color = "C9D6E3" if dark else GREY
    textbox(slide, MX, 7.0, 10.6, 0.3, [{"text": deck["footer"], "pt": 10, "color": color}], name="Footer")
    box = textbox(slide, W - MX - 1.2, 7.0, 1.2, 0.3, [{"text": "", "pt": 10, "color": color, "align": "r"}], name="Slide number")
    p = box.text_frame.paragraphs[0]._p
    for r in p.findall(qn("a:r")):
        p.remove(r)
    fld = etree.fromstring(
        f'<a:fld xmlns:a="{NS_A}" id="{{B6F15528-21DE-4FAA-801E-634DDDAF4B2B}}" type="slidenum">'
        f'<a:rPr lang="en-GB" sz="1000"><a:solidFill><a:srgbClr val="{color}"/></a:solidFill><a:latin typeface="{FACE}"/></a:rPr>'
        f'<a:t>{n}</a:t></a:fld>')
    p.insert(len(p.findall(qn("a:pPr"))), fld)


def _title(slide, text: str, *, color: str | None = None, box=None, pt: int = 28) -> None:
    t = slide.shapes.title
    if box:
        t.left, t.top, t.width, t.height = (Inches(v) for v in box)
    _write(t.text_frame, [{"text": text, "pt": pt, "bold": True, "color": color or NAVY, "leading": 0.9}],
           anchor=MSO_ANCHOR.TOP if not box else MSO_ANCHOR.TOP, placeholder=True)


def _kicker(slide, text: str | None) -> None:
    if text:
        textbox(slide, MX, 0.3, BODY_W, 0.3, [{"text": text.upper(), "pt": 12, "bold": True, "color": ACCENT}], name="Section label")


def _notes(slide, text: str | None) -> None:
    if text:
        slide.notes_slide.notes_text_frame.text = text


def _title_fit(text: str, w_in: float = BODY_W, pt: int = 28) -> int:
    """Largest title size (28 down to 22) that keeps the title to two lines."""
    for size in (pt, 26, 24, 22):
        if len(wrap(text, size, w_in, True)) <= 2:
            return size
    return 22


# --- slide kinds ------------------------------------------------------------------------------

class Builder:
    def __init__(self, deck: dict):
        self.deck = deck
        self.prs = Presentation()
        self.prs.slide_width, self.prs.slide_height = Inches(W), Inches(H)
        _theme(self.prs)
        _master(self.prs)
        self.layout_title_only = self.prs.slide_layouts[5]
        self.layout_content = self.prs.slide_layouts[1]
        self.n = 0
        self.kicker = None

    # every slide goes through here so numbering, footer and notes are uniform
    def new(self, title: str, *, layout=None, dark=False, notes=None, kicker=None, hidden=False, title_box=None):
        s = self.prs.slides.add_slide(layout or self.layout_title_only)
        self.n += 1
        if dark:
            bg = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, self.prs.slide_width, self.prs.slide_height)
            _fill(bg, NAVY)
            bg.name = "Background"
            s.shapes._spTree.remove(bg._element)
            s.shapes._spTree.insert(2, bg._element)
        _title(s, title, color=WHITE if dark else None, box=title_box, pt=_title_fit(title))
        _kicker(s, kicker if kicker is not None else self.kicker) if not dark else None
        _footer(s, self.deck, self.n, dark=dark)
        _notes(s, notes)
        if hidden:
            s._element.set("show", "0")
        return s

    def build(self) -> bytes:
        for spec in self.deck["slides"]:
            (self._title_slide if spec["kind"] == "title" else getattr(self, f"_{spec['kind']}"))(spec)
        cp = self.prs.core_properties
        cp.title, cp.author = self.deck["title"], self.deck.get("presenter", "")
        cp.subject = self.deck.get("subtitle", "")
        cp.keywords, cp.comments = "training", self.deck.get("notice", "")
        out = io.BytesIO()
        self.prs.save(out)
        return out.getvalue()

    # -- title and divider slides
    def _title_slide(self, spec):   # kind: title
        s = self.new(spec["title"], dark=True, notes=spec.get("notes"),
                     title_box=(MX + 0.2, 1.9, 10.8, 1.9))
        size = 40 if len(wrap(spec["title"], 40, 10.8, True)) <= 2 else 32
        for r in s.shapes.title.text_frame.paragraphs[0].runs:
            r.font.size = Pt(size)
        shape(s, MX + 0.2, 1.55, 1.2, 0.06, fill=ACCENT, name="Accent")
        textbox(s, MX + 0.2, 4.0, 10.8, 0.9, [{"text": spec.get("subtitle", ""), "pt": 22, "color": "DCE6F0"}], name="Subtitle")
        meta = [{"text": line, "pt": 14, "color": "C9D6E3", "after": 4} for line in spec.get("meta", [])]
        if meta:
            textbox(s, MX + 0.2, 5.2, 8.5, 1.4, meta, name="Details")
        if spec.get("stamp"):
            shape(s, W - MX - 3.9, 5.45, 3.7, 0.7, fill=None, line="F0B429", kind=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.2,
                  paras=[{"text": spec["stamp"], "pt": 12, "bold": True, "color": "F0B429", "align": "c"}],
                  anchor=MSO_ANCHOR.MIDDLE, name="Draft stamp")

    def _section(self, spec):
        s = self.new(spec["title"], dark=True, notes=spec.get("notes"), title_box=(MX + 0.2, 2.9, 11, 1.3))
        textbox(s, MX + 0.2, 2.2, 6, 0.6, [{"text": spec.get("label", ""), "pt": 20, "bold": True, "color": "7FB8D8"}], name="Number")
        if spec.get("lead"):
            textbox(s, MX + 0.2, 4.35, 10.5, 1.4, [{"text": spec["lead"], "pt": 20, "color": "DCE6F0"}], name="Lead")
        self.kicker = spec["title"]

    def _part(self, spec):
        """No slide: the title becomes the running label above the slides that follow."""
        self.kicker = spec["title"]

    def _agenda(self, spec):
        items = spec["items"]
        s = self.new(spec.get("title", "In this session"), notes=spec.get("notes"))
        y = BODY_TOP + 0.05
        step = min(0.78, (BODY_H - 0.1) / max(len(items), 1))
        for i, it in enumerate(items, start=1):
            shape(s, MX, y, 0.52, 0.52, fill=NAVY, kind=MSO_SHAPE.OVAL, margins=(0, 0, 0, 0), anchor=MSO_ANCHOR.MIDDLE,
                  paras=[{"text": str(i), "pt": 16, "bold": True, "color": WHITE, "align": "c"}], name=f"Number {i}")
            textbox(s, MX + 0.75, y + 0.06, BODY_W - 0.8, 0.5, [{"text": it, "pt": 20}], anchor=MSO_ANCHOR.MIDDLE, name=f"Item {i}")
            y += step

    # -- bullets (real body placeholder), paginated by measured height
    def _bullets(self, spec):
        items = [i if isinstance(i, dict) else {"text": i} for i in spec["bullets"]]
        side = spec.get("side")
        width = BODY_W - (3.9 if side else 0)
        for size in (20, 18, MIN_PT):
            if self._height(items, size, width) <= BODY_H - 0.05:
                break
        pages, page, used = [], [], 0.0
        for k, it in enumerate(items):
            h = self._height([it], size, width)
            # a heading never ends a slide: it goes with the line after it
            need = h + (self._height([items[k + 1]], size, width) if it.get("head") and k + 1 < len(items) else 0)
            if page and used + need > BODY_H - 0.05:
                pages.append(page)
                page, used = [], 0.0
            page.append(it)
            used += h
        pages.append(page)
        for k, chunk in enumerate(pages, start=1):
            title = spec["title"] if len(pages) == 1 else f"{spec['title']} ({k} of {len(pages)})"
            s = self.new(title, layout=self.layout_content, notes=spec.get("notes"))
            body = s.placeholders[1]
            body.left, body.top, body.width, body.height = Inches(MX), Inches(BODY_TOP), Inches(width), Inches(BODY_H)
            _write(body.text_frame, [
                {"text": i["text"], "pt": size, "bold": True, "color": ACCENT, "after": 4, "head": True} if i.get("head") else
                {"text": i["text"], "pt": size - 2 * i.get("level", 0), "level": i.get("level", 0),
                 "after": 9 if not i.get("level") else 4} for i in chunk], placeholder=True)
            for para, i in zip(body.text_frame.paragraphs, chunk):
                if i.get("head"):
                    _no_bullet(para)
                    para.space_before = Pt(10)
            body.name = "Content"
            if side:
                self._side_card(s, side)

    @staticmethod
    def _height(items, size, width) -> float:
        total = 0.0
        for i in items:
            lvl = i.get("level", 0)
            pt = size - 2 * lvl
            if i.get("head"):
                total += text_h(i["text"], size, width, True) + 14 / 72
                continue
            total += text_h(i["text"], pt, width - 0.375 - 0.375 * lvl) + (9 if not lvl else 4) / 72
        return total

    def _side_card(self, s, side):
        x, w = W - MX - 3.6, 3.6
        paras = [{"text": side["title"], "pt": 14, "bold": True, "color": ACCENT, "after": 6}] if side.get("title") else []
        paras += [{"text": t, "pt": 16, "after": 6} for t in side["lines"]]
        shape(s, x, BODY_TOP + 0.05, w, min(BODY_H - 0.1, 0.4 + sum(text_h(p["text"], p["pt"], w - 0.3) + 0.09 for p in paras)),
              fill=LIGHT, kind=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.04, paras=paras, margins=(0.15, 0.15, 0.15, 0.1), name="Side card")

    # -- a rule: the verbatim quote with its source, and what it means in practice
    def _rule(self, spec):
        s = self.new(spec["title"], notes=spec.get("notes"))
        quote, cite, means = spec["quote"], spec["cite"], spec.get("means", [])
        qw = BODY_W - 0.4
        for qpt in (22, 20, 18, MIN_PT):
            qh = text_h(f"“{quote}”", qpt, qw - 0.3, leading=1.25)
            if qh <= 2.5:
                break
        card_h = qh + 0.95
        shape(s, MX, BODY_TOP + 0.05, BODY_W, card_h, fill=LIGHT, name="Quote card")
        shape(s, MX, BODY_TOP + 0.05, 0.09, card_h, fill=ACCENT, name="Quote bar")
        textbox(s, MX + 0.3, BODY_TOP + 0.2, qw - 0.3, qh + 0.05, [{"text": f"“{quote}”", "pt": qpt, "italic": True, "leading": 1.05}],
                name="Quote")
        textbox(s, MX + 0.3, BODY_TOP + 0.2 + qh + 0.12, qw - 0.3, 0.3, [{"text": cite, "pt": 13, "bold": True, "color": GREY}],
                name="Source")
        y = BODY_TOP + card_h + 0.3
        if means:
            textbox(s, MX, y, BODY_W, 0.35, [{"text": "WHAT IT MEANS FOR YOU", "pt": 12, "bold": True, "color": ACCENT}], name="Heading")
            y += 0.4
            paras = [{"text": m, "pt": 18, "bullet": True, "after": 6} for m in means]
            box = textbox(s, MX, y, BODY_W, BODY_BOTTOM - y, paras, name="Meaning")
            for p in box.text_frame.paragraphs:
                _bullet(p, ACCENT)

    # -- tables (real table, editable), paginated
    def _table(self, spec):
        header, rows, widths = spec["header"], spec["rows"], spec.get("widths")
        widths = widths or [1 / len(header)] * len(header)
        col_w = [BODY_W * f for f in widths]
        pt = spec.get("pt")
        if not pt:   # the largest size at which the whole table fits one slide, else 14 pt over several
            def total(p):
                return sum(max(text_h(c, p, col_w[i] - 0.2) for i, c in enumerate(r)) + 0.2 for r in [header] + rows)
            pt = next((p for p in (18, 16) if total(p) <= BODY_H - 0.05), 14)

        def row_h(r):
            return max(text_h(c, pt, col_w[i] - 0.2) for i, c in enumerate(r)) + 0.2

        head_h = max(text_h(c, pt, col_w[i] - 0.2, True) for i, c in enumerate(header)) + 0.2
        pages, page, used = [], [], head_h
        for r in rows:
            if page and used + row_h(r) > BODY_H - 0.05:
                pages.append(page)
                page, used = [], head_h
            page.append(r)
            used += row_h(r)
        pages.append(page)
        for k, chunk in enumerate(pages, start=1):
            title = spec["title"] if len(pages) == 1 else f"{spec['title']} ({k} of {len(pages)})"
            s = self.new(title, notes=spec.get("notes"))
            heights = [head_h] + [row_h(r) if not spec.get("fixed_rows") else spec["fixed_rows"] for r in chunk]
            gf = s.shapes.add_table(len(chunk) + 1, len(header), Inches(MX), Inches(BODY_TOP + 0.05), Inches(BODY_W), Inches(sum(heights)))
            gf.name = "Table"
            tbl = gf.table
            tblPr = tbl._tbl.tblPr
            for attr in ("firstRow", "bandRow"):
                tblPr.set(attr, "0")
            sid = tblPr.find(qn("a:tableStyleId"))
            if sid is not None:
                tblPr.remove(sid)
            for i, w_ in enumerate(col_w):
                tbl.columns[i].width = Inches(w_)
            for r_i, h_ in enumerate(heights):
                tbl.rows[r_i].height = Inches(h_)
            for r_i, row in enumerate([header] + chunk):
                for c_i, val in enumerate(row):
                    cell = tbl.cell(r_i, c_i)
                    cell.fill.solid()
                    cell.fill.fore_color.rgb = _rgb(NAVY if r_i == 0 else (LIGHT if r_i % 2 == 0 else WHITE))
                    cell.margin_left = cell.margin_right = Inches(0.1)
                    cell.margin_top = cell.margin_bottom = Inches(0.08)
                    cell.vertical_anchor = MSO_ANCHOR.MIDDLE
                    _write(cell.text_frame, [{"text": val, "pt": pt, "bold": r_i == 0, "color": WHITE if r_i == 0 else INK}],
                           margins=(0.1, 0.08, 0.1, 0.08), anchor=MSO_ANCHOR.MIDDLE)
                    _borders(cell)

    # -- numbered steps with the role that does each, paginated
    def _steps(self, spec):
        items = spec["steps"]            # each: {n, text, role, then}
        tw = BODY_W - 0.85 - 2.7
        pt = 16 if any(text_h(i["text"], 18, tw) > 1.2 for i in items) else 18

        def height(i):
            return max(0.7, text_h(i["text"], pt, tw) + 0.3) + (text_h(i["then"], 13, tw) + 0.05 if i.get("then") else 0)

        pages, page, used = [], [], 0.0
        for i in items:
            if page and used + height(i) + 0.08 > BODY_H:
                pages.append(page)
                page, used = [], 0.0
            page.append(i)
            used += height(i) + 0.08
        pages.append(page)
        for k, chunk in enumerate(pages, start=1):
            title = spec["title"] if len(pages) == 1 else f"{spec['title']} ({k} of {len(pages)})"
            s = self.new(title, notes=spec.get("notes"))
            y = BODY_TOP + 0.05
            for i in chunk:
                h = height(i)
                shape(s, MX, y, BODY_W, h, fill=LIGHT if int(re.sub(r"\D", "", i["n"]) or 0) % 2 else WHITE, line=LIGHT, name=f"Step {i['n']}")
                shape(s, MX + 0.1, y + (h - 0.46) / 2, 0.62, 0.46, fill=NAVY, kind=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.3,
                      margins=(0, 0, 0, 0), anchor=MSO_ANCHOR.MIDDLE, paras=[{"text": i["n"], "pt": 14, "bold": True, "color": WHITE, "align": "c"}],
                      name=f"Number {i['n']}")
                paras = [{"text": i["text"], "pt": pt}]
                if i.get("then"):
                    paras.append({"text": i["then"], "pt": 13, "color": GREY})
                textbox(s, MX + 0.85, y, tw, h, paras, anchor=MSO_ANCHOR.MIDDLE, name=f"Text {i['n']}")
                textbox(s, W - MX - 2.6, y, 2.5, h, [{"text": i["role"], "pt": 13, "bold": True, "color": ACCENT, "align": "r"}],
                        anchor=MSO_ANCHOR.MIDDLE, name=f"Role {i['n']}")
                y += h + 0.08

    # -- a picture fitted to the body
    def _flow(self, spec):
        s = self.new(spec["title"], notes=spec.get("notes"))
        from PIL import Image
        w_px, h_px = Image.open(io.BytesIO(spec["png"])).size
        box_h = BODY_H - (0.45 if spec.get("caption") else 0)
        scale = min(BODY_W / w_px, box_h / h_px)
        w_in, h_in = w_px * scale, h_px * scale
        pic = s.shapes.add_picture(io.BytesIO(spec["png"]), Inches(MX + (BODY_W - w_in) / 2), Inches(BODY_TOP + 0.05), Inches(w_in), Inches(h_in))
        pic.name = "Flowchart"
        pic._element.nvPicPr.cNvPr.set("descr", spec.get("alt", spec["title"]))
        if spec.get("caption"):
            textbox(s, MX, BODY_TOP + 0.1 + h_in, BODY_W, 0.4, [{"text": spec["caption"], "pt": 12, "color": GREY}], name="Caption")

    # -- two panels side by side (do / do not, before / after, two roles)
    def _columns(self, spec):
        s = self.new(spec["title"], notes=spec.get("notes"))
        cols = spec["columns"]
        gap = 0.4
        cw = (BODY_W - gap * (len(cols) - 1)) / len(cols)
        tones = {"good": (GREEN, PALE_GREEN), "bad": (RED, PALE_RED), "neutral": (NAVY, LIGHT)}
        need = max(sum(text_h(t, 18 if len(c["items"]) < 6 else 16, cw - 0.7) + 0.12 for t in c["items"]) for c in cols) + 0.5
        panel_h = min(BODY_H - 0.65, max(need, 2.2))
        for i, col in enumerate(cols):
            strong, pale = tones[col.get("tone", "neutral")]
            x = MX + i * (cw + gap)
            shape(s, x, BODY_TOP + 0.05, cw, 0.55, fill=strong, paras=[{"text": col["heading"], "pt": 18, "bold": True, "color": WHITE}],
                  anchor=MSO_ANCHOR.MIDDLE, margins=(0.2, 0.05, 0.1, 0.05), name=f"Heading {i + 1}")
            card = shape(s, x, BODY_TOP + 0.6, cw, panel_h, fill=pale, name=f"Panel {i + 1}")
            box = textbox(s, x + 0.2, BODY_TOP + 0.8, cw - 0.4, panel_h - 0.4,
                          [{"text": t, "pt": 18 if len(col["items"]) < 6 else 16, "bullet": True, "after": 8} for t in col["items"]],
                          name=f"Items {i + 1}")
            for p in box.text_frame.paragraphs:
                _bullet(p, strong)

    # -- a case to discuss, with a trainer-only answer in the notes
    def _scenario(self, spec):
        s = self.new(spec["title"], notes=(spec.get("notes") or "") + ("\n\nSuggested answer: " + spec["answer"] if spec.get("answer") else ""))
        h1 = text_h(spec["situation"], 20, BODY_W - 0.5) + 0.7
        shape(s, MX, BODY_TOP + 0.05, BODY_W, h1, fill=LIGHT, name="Situation card")
        shape(s, MX, BODY_TOP + 0.05, 0.09, h1, fill=ACCENT, name="Situation bar")
        textbox(s, MX + 0.3, BODY_TOP + 0.18, BODY_W - 0.5, 0.3, [{"text": "THE SITUATION", "pt": 12, "bold": True, "color": ACCENT}], name="Label")
        textbox(s, MX + 0.3, BODY_TOP + 0.5, BODY_W - 0.5, h1 - 0.5, [{"text": spec["situation"], "pt": 20}], name="Situation")
        y = BODY_TOP + h1 + 0.35
        textbox(s, MX, y, BODY_W, 0.3, [{"text": "DISCUSS", "pt": 12, "bold": True, "color": ACCENT}], name="Label 2")
        box = textbox(s, MX, y + 0.35, BODY_W, BODY_BOTTOM - y - 0.35,
                      [{"text": q, "pt": 20, "bullet": True, "after": 8} for q in spec["questions"]], name="Questions")
        for p in box.text_frame.paragraphs:
            _bullet(p, ACCENT)

    # -- one multiple-choice question per slide
    def _quiz(self, spec):
        s = self.new(f"Question {spec['n']} of {spec['of']}", notes=spec.get("notes"), kicker="Check your understanding")
        qh = text_h(spec["q"], 24, BODY_W, True) + 0.1
        textbox(s, MX, BODY_TOP + 0.05, BODY_W, qh, [{"text": spec["q"], "pt": 24, "bold": True}], name="Question")
        y = BODY_TOP + qh + 0.3
        avail = BODY_BOTTOM - y
        n = len(spec["options"])
        gap = 0.15
        oh = min(0.95, (avail - gap * (n - 1)) / n)
        pt = 18 if all(text_h(o, 18, BODY_W - 1.4) <= oh - 0.2 for o in spec["options"]) else MIN_PT
        for i, opt in enumerate(spec["options"]):
            letter = "ABCD"[i]
            shape(s, MX, y, BODY_W, oh, fill=WHITE, line=RULE, kind=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.12, name=f"Option {letter}")
            shape(s, MX + 0.15, y + (oh - 0.5) / 2, 0.5, 0.5, fill=LIGHT, kind=MSO_SHAPE.OVAL, margins=(0, 0, 0, 0), anchor=MSO_ANCHOR.MIDDLE,
                  paras=[{"text": letter, "pt": 16, "bold": True, "color": NAVY, "align": "c"}], name=f"Letter {letter}")
            textbox(s, MX + 0.85, y, BODY_W - 1.1, oh, [{"text": opt, "pt": pt}], anchor=MSO_ANCHOR.MIDDLE, name=f"Text {letter}")
            y += oh + gap

    def _answers(self, spec):
        s = self.new(spec.get("title", "Answers (trainer only)"), notes=spec.get("notes"), hidden=True, kicker="Hidden slide: unhide to show")
        rows = spec["rows"]
        step = min(1.0, BODY_H / max(len(rows), 1))
        y = BODY_TOP
        for r in rows:
            shape(s, MX, y + 0.05, 0.5, 0.5, fill=GREEN, kind=MSO_SHAPE.OVAL, margins=(0, 0, 0, 0), anchor=MSO_ANCHOR.MIDDLE,
                  paras=[{"text": r["letter"], "pt": 16, "bold": True, "color": WHITE, "align": "c"}], name=f"Answer {r['n']}")
            textbox(s, MX + 0.7, y, BODY_W - 0.7, step, [{"text": f"**Q{r['n']}.** {r['why']}", "pt": 14}], anchor=MSO_ANCHOR.MIDDLE, name=f"Why {r['n']}")
            y += step

    # -- the record the trainer keeps
    def _record(self, spec):
        s = self.new(spec["title"], notes=spec.get("notes"))
        lines = spec.get("lines", [])
        y = BODY_TOP + 0.05
        for label, value in lines:
            textbox(s, MX, y, 2.3, 0.35, [{"text": label, "pt": 14, "bold": True, "color": GREY}], name=f"Label {label}")
            textbox(s, MX + 2.3, y, BODY_W - 2.3, 0.35, [{"text": value, "pt": 14}], name=f"Value {label}")
            y += 0.4
        header = ["Name", "Role", "Date", "Signature"]
        rows = [["", "", "", ""] for _ in range(spec.get("rows", 8))]
        avail = BODY_BOTTOM - (y + 0.15)
        rh = min(0.5, avail / (len(rows) + 1))
        gf = s.shapes.add_table(len(rows) + 1, 4, Inches(MX), Inches(y + 0.15), Inches(BODY_W), Inches(rh * (len(rows) + 1)))
        gf.name = "Attendance table"
        tbl = gf.table
        tblPr = tbl._tbl.tblPr
        sid = tblPr.find(qn("a:tableStyleId"))
        if sid is not None:
            tblPr.remove(sid)
        for i, f in enumerate((0.34, 0.26, 0.15, 0.25)):
            tbl.columns[i].width = Inches(BODY_W * f)
        for r_i in range(len(rows) + 1):
            tbl.rows[r_i].height = Inches(rh)
            for c_i in range(4):
                cell = tbl.cell(r_i, c_i)
                cell.fill.solid()
                cell.fill.fore_color.rgb = _rgb(NAVY if r_i == 0 else WHITE)
                cell.vertical_anchor = MSO_ANCHOR.MIDDLE
                _write(cell.text_frame, [{"text": header[c_i] if r_i == 0 else " ", "pt": 14, "bold": r_i == 0,
                                          "color": WHITE if r_i == 0 else INK}], margins=(0.1, 0.03, 0.1, 0.03), anchor=MSO_ANCHOR.MIDDLE)
                _borders(cell)

    def _sources(self, spec):
        rows = spec["rows"]
        pt = 14
        s = self.new(spec.get("title", "Sources"), notes=spec.get("notes"))
        paras = []
        for title, version in rows:
            paras.append({"text": f"**{title}**" + (f"  ·  {version}" if version else ""), "pt": pt, "after": 5})
        textbox(s, MX, BODY_TOP, BODY_W, BODY_H, paras, name="Sources")
        if spec.get("note"):
            shape(s, MX, BODY_BOTTOM - 0.75, BODY_W, 0.7, fill=LIGHT, paras=[{"text": spec["note"], "pt": 13, "color": GREY}],
                  anchor=MSO_ANCHOR.MIDDLE, margins=(0.2, 0.05, 0.2, 0.05), name="Note")


def _bullet(p, color: str) -> None:
    pPr = p._p.get_or_add_pPr()
    for tag in ("a:buNone", "a:buChar", "a:buAutoNum", "a:buClr", "a:buFont"):
        for old in pPr.findall(qn(tag)):
            pPr.remove(old)
    pPr.set("marL", "285750")
    pPr.set("indent", "-285750")
    clr = etree.SubElement(pPr, qn("a:buClr"))
    etree.SubElement(clr, qn("a:srgbClr")).set("val", color)
    etree.SubElement(pPr, qn("a:buFont")).set("typeface", "Arial")
    etree.SubElement(pPr, qn("a:buChar")).set("char", "•")


def _borders(cell) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    for side in ("a:lnL", "a:lnR", "a:lnT", "a:lnB"):
        for old in tcPr.findall(qn(side)):
            tcPr.remove(old)
    fills = [tcPr.find(qn("a:solidFill"))]
    for side in ("a:lnL", "a:lnR", "a:lnT", "a:lnB"):
        ln = etree.fromstring(f'<{side} xmlns:a="{NS_A}" w="9525"><a:solidFill><a:srgbClr val="{RULE}"/></a:solidFill></{side}>')
        if fills[0] is not None:
            fills[0].addprevious(ln)
        else:
            tcPr.append(ln)


def build(deck: dict) -> bytes:
    """The .pptx bytes of a deck."""
    return Builder(deck).build()
