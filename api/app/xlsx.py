"""A small .xlsx writer: text, numbers and live formulas (with their values cached, so a viewer that
does not recalculate still shows the numbers), a fixed set of styles, column widths and frozen panes.

Enough for the statement of work workbook; no third-party dependency."""

import io
import re
import zipfile
from dataclasses import dataclass, field
from xml.sax.saxutils import escape

# style names -> index into cellXfs below
STYLE = {name: i for i, name in enumerate([
    "default", "title", "note", "header", "group", "text", "wrap", "money", "hours", "percent",
    "input_money", "input_hours", "input_text", "total", "total_money", "total_hours", "total_percent",
    "label", "warn", "input_percent", "kpi_money", "kpi_percent", "kpi_text", "kpi_label",
])}

_STYLES_XML = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
<numFmts count="3"><numFmt numFmtId="164" formatCode="#,##0"/><numFmt numFmtId="165" formatCode="0.0#"/><numFmt numFmtId="166" formatCode="0.0%"/></numFmts>
<fonts count="8">
<font><sz val="10"/><name val="Calibri"/></font>
<font><b/><sz val="14"/><color rgb="FF0E2A1B"/><name val="Calibri"/></font>
<font><i/><sz val="9"/><color rgb="FF535D48"/><name val="Calibri"/></font>
<font><b/><sz val="10"/><color rgb="FFFAE35F"/><name val="Calibri"/></font>
<font><b/><sz val="10"/><color rgb="FF0E2A1B"/><name val="Calibri"/></font>
<font><b/><sz val="10"/><color rgb="FFB91C1C"/><name val="Calibri"/></font>
<font><b/><sz val="16"/><color rgb="FF0E2A1B"/><name val="Calibri"/></font>
<font><sz val="9"/><color rgb="FF535D48"/><name val="Calibri"/></font>
</fonts>
<fills count="6">
<fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill>
<fill><patternFill patternType="solid"><fgColor rgb="FF001405"/></patternFill></fill>
<fill><patternFill patternType="solid"><fgColor rgb="FFE6EED8"/></patternFill></fill>
<fill><patternFill patternType="solid"><fgColor rgb="FFFFF6C8"/></patternFill></fill>
<fill><patternFill patternType="solid"><fgColor rgb="FFF2F6E8"/></patternFill></fill>
</fills>
<borders count="3">
<border><left/><right/><top/><bottom/><diagonal/></border>
<border><left/><right/><top/><bottom style="thin"><color rgb="FFD5DDC4"/></bottom><diagonal/></border>
<border><left/><right/><top style="thin"><color rgb="FF5F7F55"/></top><bottom style="thin"><color rgb="FF5F7F55"/></bottom><diagonal/></border>
</borders>
<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>
<cellXfs count="24">
<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>
<xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1"/>
<xf numFmtId="0" fontId="2" fillId="0" borderId="0" xfId="0" applyFont="1"/>
<xf numFmtId="0" fontId="3" fillId="2" borderId="0" xfId="0" applyFont="1" applyFill="1" applyAlignment="1"><alignment wrapText="1" vertical="center"/></xf>
<xf numFmtId="0" fontId="4" fillId="3" borderId="0" xfId="0" applyFont="1" applyFill="1"/>
<xf numFmtId="0" fontId="0" fillId="0" borderId="1" xfId="0" applyBorder="1" applyAlignment="1"><alignment vertical="top"/></xf>
<xf numFmtId="0" fontId="0" fillId="0" borderId="1" xfId="0" applyBorder="1" applyAlignment="1"><alignment wrapText="1" vertical="top"/></xf>
<xf numFmtId="164" fontId="0" fillId="0" borderId="1" xfId="0" applyNumberFormat="1" applyBorder="1" applyAlignment="1"><alignment vertical="top"/></xf>
<xf numFmtId="165" fontId="0" fillId="0" borderId="1" xfId="0" applyNumberFormat="1" applyBorder="1" applyAlignment="1"><alignment vertical="top"/></xf>
<xf numFmtId="166" fontId="0" fillId="0" borderId="1" xfId="0" applyNumberFormat="1" applyBorder="1" applyAlignment="1"><alignment vertical="top"/></xf>
<xf numFmtId="164" fontId="0" fillId="4" borderId="1" xfId="0" applyNumberFormat="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment vertical="top"/></xf>
<xf numFmtId="165" fontId="0" fillId="4" borderId="1" xfId="0" applyNumberFormat="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment vertical="top"/></xf>
<xf numFmtId="0" fontId="0" fillId="4" borderId="1" xfId="0" applyFill="1" applyBorder="1" applyAlignment="1"><alignment wrapText="1" vertical="top"/></xf>
<xf numFmtId="0" fontId="4" fillId="5" borderId="2" xfId="0" applyFont="1" applyFill="1" applyBorder="1"/>
<xf numFmtId="164" fontId="4" fillId="5" borderId="2" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" applyBorder="1"/>
<xf numFmtId="165" fontId="4" fillId="5" borderId="2" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" applyBorder="1"/>
<xf numFmtId="166" fontId="4" fillId="5" borderId="2" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" applyBorder="1"/>
<xf numFmtId="0" fontId="4" fillId="0" borderId="0" xfId="0" applyFont="1"/>
<xf numFmtId="0" fontId="5" fillId="0" borderId="0" xfId="0" applyFont="1"/>
<xf numFmtId="166" fontId="0" fillId="4" borderId="1" xfId="0" applyNumberFormat="1" applyFill="1" applyBorder="1"/>
<xf numFmtId="164" fontId="6" fillId="0" borderId="0" xfId="0" applyNumberFormat="1" applyFont="1"/>
<xf numFmtId="166" fontId="6" fillId="0" borderId="0" xfId="0" applyNumberFormat="1" applyFont="1"/>
<xf numFmtId="0" fontId="6" fillId="0" borderId="0" xfId="0" applyFont="1"/>
<xf numFmtId="0" fontId="7" fillId="0" borderId="0" xfId="0" applyFont="1"/>
</cellXfs>
<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>
<dxfs count="1"><dxf><font><b/><color rgb="FFB91C1C"/></font><fill><patternFill patternType="solid"><bgColor rgb="FFFEE2E2"/></patternFill></fill></dxf></dxfs>
</styleSheet>"""


def col(n: int) -> str:
    """1 -> A, 27 -> AA."""
    s = ""
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


@dataclass
class F:
    """A formula with the value it evaluates to (cached for viewers that do not recalculate)."""
    formula: str
    value: float | str | None = None


@dataclass
class Sheet:
    name: str
    widths: dict[int, float] = field(default_factory=dict)
    freeze: str | None = None          # top-left cell of the scrolling area, e.g. "B7"
    rows: dict[int, dict[int, tuple]] = field(default_factory=dict)
    heights: dict[int, float] = field(default_factory=dict)
    grid: bool = True                  # show gridlines
    tab: str | None = None             # tab colour, "RRGGBB"
    outline: dict[int, int] = field(default_factory=dict)   # row -> outline level (rows that collapse)
    hidden_cols: set[int] = field(default_factory=set)
    validations: list[tuple[str, list[str]]] = field(default_factory=list)   # (range, allowed values)
    highlights: list[tuple[str, str]] = field(default_factory=list)          # (range, formula): red when true
    print_titles: str | None = None    # rows repeated on every printed page, e.g. "$6:$6"

    def put(self, row: int, column: int, value, style: str = "default") -> str:
        self.rows.setdefault(row, {})[column] = (value, STYLE[style])
        return f"{col(column)}{row}"

    def ref(self, row: int, column: int, absolute: bool = False) -> str:
        return f"${col(column)}${row}" if absolute else f"{col(column)}{row}"

    def xml(self) -> str:
        out = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
               '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">']
        out.append("<sheetPr>" + (f'<tabColor rgb="FF{self.tab}"/>' if self.tab else "")
                   + '<outlinePr summaryBelow="1"/><pageSetUpPr fitToPage="1"/></sheetPr>')
        out.append(f'<sheetViews><sheetView workbookViewId="0" zoomScale="110"{"" if self.grid else " showGridLines=\"0\""}>')
        if self.freeze:
            m = re.match(r"([A-Z]+)(\d+)", self.freeze)
            letters, number = m.group(1), int(m.group(2))
            x = sum((ord(ch) - 64) * 26 ** i for i, ch in enumerate(reversed(letters))) - 1
            y = number - 1
            out.append(f'<pane xSplit="{x}" ySplit="{y}" topLeftCell="{self.freeze}" activePane="bottomRight" state="frozen"/>')
        level = f' outlineLevelRow="{max(self.outline.values())}"' if self.outline else ""
        out.append(f'</sheetView></sheetViews><sheetFormatPr defaultRowHeight="15"{level}/>')
        cols = dict(self.widths) | {c: self.widths.get(c, 8) for c in self.hidden_cols}
        if cols:
            out.append("<cols>" + "".join(f'<col min="{c}" max="{c}" width="{w}" customWidth="1"'
                                         f'{" hidden=\"1\"" if c in self.hidden_cols else ""}/>'
                                         for c, w in sorted(cols.items())) + "</cols>")
        out.append("<sheetData>")
        for r in sorted(self.rows):
            height = f' ht="{self.heights[r]}" customHeight="1"' if r in self.heights else ""
            level = f' outlineLevel="{self.outline[r]}"' if r in self.outline else ""
            out.append(f'<row r="{r}"{height}{level}>')
            for c in sorted(self.rows[r]):
                value, style = self.rows[r][c]
                ref = f"{col(c)}{r}"
                if isinstance(value, F):
                    cached = value.value
                    if isinstance(cached, str):
                        out.append(f'<c r="{ref}" s="{style}" t="str"><f>{escape(value.formula)}</f><v>{escape(cached)}</v></c>')
                    else:
                        v = "" if cached is None else f"<v>{_num(cached)}</v>"
                        out.append(f'<c r="{ref}" s="{style}"><f>{escape(value.formula)}</f>{v}</c>')
                elif isinstance(value, bool):
                    out.append(f'<c r="{ref}" s="{style}" t="inlineStr"><is><t>{"Yes" if value else "No"}</t></is></c>')
                elif isinstance(value, (int, float)):
                    out.append(f'<c r="{ref}" s="{style}"><v>{_num(value)}</v></c>')
                elif value is None or value == "":
                    out.append(f'<c r="{ref}" s="{style}"/>')
                else:
                    out.append(f'<c r="{ref}" s="{style}" t="inlineStr"><is><t xml:space="preserve">{escape(str(value))}</t></is></c>')
            out.append("</row>")
        out.append("</sheetData>")
        for i, (sqref, formula) in enumerate(self.highlights, 1):
            out.append(f'<conditionalFormatting sqref="{sqref}"><cfRule type="expression" dxfId="0" priority="{i}">'
                       f"<formula>{escape(formula)}</formula></cfRule></conditionalFormatting>")
        if self.validations:
            out.append(f'<dataValidations count="{len(self.validations)}">' + "".join(
                f'<dataValidation type="list" allowBlank="1" showErrorMessage="1" sqref="{sqref}">'
                f'<formula1>"{escape(",".join(values))}"</formula1></dataValidation>' for sqref, values in self.validations)
                + "</dataValidations>")
        out.append('<pageMargins left="0.5" right="0.5" top="0.6" bottom="0.6" header="0.3" footer="0.3"/>')
        out.append('<pageSetup orientation="landscape" fitToWidth="1" fitToHeight="0"/>')
        out.append("</worksheet>")
        return "".join(out)


def _num(v: float) -> str:
    return str(int(v)) if float(v).is_integer() else repr(round(float(v), 6))


CURRENCY_FORMAT = {"USD": '"$"#,##0', "EUR": '"€"#,##0', "GBP": '"£"#,##0', "CHF": '#,##0 "CHF"'}


def workbook(sheets: list[Sheet], *, title: str, author: str, currency: str = "USD") -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                   '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                   '<Default Extension="xml" ContentType="application/xml"/>'
                   '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
                   '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
                   '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>'
                   + "".join(f'<Override PartName="/xl/worksheets/sheet{i}.xml" '
                             'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
                             for i in range(1, len(sheets) + 1))
                   + "</Types>")
        z.writestr("_rels/.rels",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
                   '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>'
                   "</Relationships>")
        z.writestr("docProps/core.xml",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
                   'xmlns:dc="http://purl.org/dc/elements/1.1/">'
                   f"<dc:title>{escape(title)}</dc:title><dc:creator>{escape(author)}</dc:creator></cp:coreProperties>")
        z.writestr("xl/workbook.xml",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
                   'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>'
                   + "".join(f'<sheet name="{escape(s.name)}" sheetId="{i}" r:id="rId{i}"/>' for i, s in enumerate(sheets, 1))
                   + "</sheets>"
                   + ("<definedNames>" + "".join(
                       f'<definedName name="_xlnm.Print_Titles" localSheetId="{i}">\'{escape(s.name)}\'!{s.print_titles}</definedName>'
                       for i, s in enumerate(sheets) if s.print_titles) + "</definedNames>"
                      if any(s.print_titles for s in sheets) else "")
                   + '<calcPr calcId="191029" fullCalcOnLoad="1"/></workbook>')
        z.writestr("xl/_rels/workbook.xml.rels",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   + "".join(f'<Relationship Id="rId{i}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
                             f'Target="worksheets/sheet{i}.xml"/>' for i in range(1, len(sheets) + 1))
                   + f'<Relationship Id="rId{len(sheets) + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
                   "</Relationships>")
        money = escape(CURRENCY_FORMAT.get(currency, "#,##0"), {'"': "&quot;"})
        z.writestr("xl/styles.xml", _STYLES_XML.replace('formatCode="#,##0"', f'formatCode="{money}"'))
        for i, s in enumerate(sheets, 1):
            z.writestr(f"xl/worksheets/sheet{i}.xml", s.xml())
    return buf.getvalue()
