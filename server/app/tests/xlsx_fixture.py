"""A small .xlsx built by hand with zipfile, for the SharePoint tests.

Sheets: Data (cells below, a note on B2, an Excel table "Sales" on A1:C4, A6:B6
merged), Hidden (hidden, one cell), Chart1 (a chart sheet). Names: Rates
(workbook-wide), Local (on Data), and a hidden filter name that is left out.

Data, as Excel would show it:

      A          B      C              D                     E
  1   Region     Q1     Total          When
  2   North      10     =B2*2 (20)     DATE1 (a date)        =$B$2+B2 (20)
  3   South      7.25   =B3*2 (14.5)   DATE1.5 (a time too)  =$B$2+B3 (17.25)
  4   Inline     TRUE   =B4*2 #DIV/0!  =A4&"!" (Inline!)
  5
  6   Biggest           3

C2:C4 and E2:E3 are shared formulas; row 6's cells carry no addresses; E2 and
E3 are in a format with a quoted "d" that is not a date; "Biggest" is rich
text with a phonetic guide that is left out."""
from __future__ import annotations

import io
import zipfile

NS = ('xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
      'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"')
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
DATE1 = 46000


def rels(*items: tuple[str, str, str]) -> str:
    body = "".join(f'<Relationship Id="{rid}" Type="{REL}/{kind}" Target="{target}"/>' for rid, kind, target in items)
    return f'<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">{body}</Relationships>'


WORKBOOK = f"""<?xml version="1.0"?><workbook {NS}><workbookPr/><sheets>
<sheet name="Data" sheetId="1" r:id="rId1"/><sheet name="Hidden" sheetId="2" state="hidden" r:id="rId2"/>
<sheet name="Chart1" sheetId="3" r:id="rId3"/></sheets><definedNames>
<definedName name="_xlnm._FilterDatabase" localSheetId="0" hidden="1">Data!$A$1:$C$4</definedName>
<definedName name="Local" localSheetId="0">Data!$B$2</definedName>
<definedName name="Rates">Data!$E$1:$E$3</definedName></definedNames></workbook>"""

STYLES = f"""<?xml version="1.0"?><styleSheet {NS}><numFmts count="2">
<numFmt numFmtId="164" formatCode="yyyy-mm-dd hh:mm"/><numFmt numFmtId="165" formatCode="0.00&quot; d&quot;"/></numFmts>
<cellXfs count="4"><xf numFmtId="0"/><xf numFmtId="14"/><xf numFmtId="164"/><xf numFmtId="165"/></cellXfs></styleSheet>"""

STRINGS = f"""<?xml version="1.0"?><sst {NS} count="6" uniqueCount="6"><si><t>Region</t></si><si><t>Q1</t></si>
<si><t>Total</t></si><si><t>North</t></si><si><t>South</t></si>
<si><r><rPr><b/></rPr><t>Big</t></r><r><t>gest</t></r><rPh sb="0" eb="1"><t>ビッグ</t></rPh></si></sst>"""

SHEET1 = f"""<?xml version="1.0"?><worksheet {NS}><dimension ref="A1:E6"/><sheetData>
<row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c><c r="C1" t="s"><v>2</v></c>
  <c r="D1" t="inlineStr"><is><t>When</t></is></c></row>
<row r="2"><c r="A2" t="s"><v>3</v></c><c r="B2"><v>10</v></c><c r="C2"><f t="shared" ref="C2:C4" si="0">B2*2</f><v>20</v></c>
  <c r="D2" s="1"><v>{DATE1}</v></c><c r="E2" s="3"><f t="shared" ref="E2:E3" si="1">$B$2+B2</f><v>20</v></c></row>
<row r="3"><c r="A3" t="s"><v>4</v></c><c r="B3"><v>7.25</v></c><c r="C3"><f t="shared" si="0"/><v>14.5</v></c>
  <c r="D3" s="2"><v>{DATE1}.5</v></c><c r="E3" s="3"><f t="shared" si="1"/><v>17.25</v></c></row>
<row r="4"><c r="A4" t="inlineStr"><is><t>Inline</t></is></c><c r="B4" t="b"><v>1</v></c>
  <c r="C4" t="e"><f t="shared" si="0"/><v>#DIV/0!</v></c><c r="D4" t="str"><f>A4&amp;"!"</f><v>Inline!</v></c>
  <c r="E4" s="1"/></row>
<row r="6"><c t="s"><v>5</v></c><c s="1"/><c><v>3</v></c></row>
</sheetData><mergeCells count="1"><mergeCell ref="A6:B6"/></mergeCells></worksheet>"""

SHEET2 = f'<?xml version="1.0"?><worksheet {NS}><dimension ref="A1"/><sheetData><row r="1"><c r="A1" t="inlineStr"><is><t>secret</t></is></c></row></sheetData></worksheet>'
CHARTSHEET = f'<?xml version="1.0"?><chartsheet {NS}/>'
COMMENTS = (f'<?xml version="1.0"?><comments {NS}><authors><author>Ann</author></authors><commentList>'
            '<comment ref="B2" authorId="0"><text><r><t>Ann:</t></r><r><t xml:space="preserve"> Check this</t></r></text></comment>'
            '</commentList></comments>')
TABLE = (f'<?xml version="1.0"?><table {NS} id="1" name="Table1" displayName="Sales" ref="A1:C4">'
         '<tableColumns count="3"><tableColumn id="1" name="Region"/><tableColumn id="2" name="Q1"/>'
         '<tableColumn id="3" name="Total"/></tableColumns></table>')
CORE = ('<?xml version="1.0"?><cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
        'xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>Sales 2026</dc:title><dc:creator>Ann</dc:creator>'
        '</cp:coreProperties>')


def build(sheet1: str = SHEET1, strings: str = STRINGS) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", '<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"/>')
        z.writestr("_rels/.rels", rels(("rId1", "officeDocument", "xl/workbook.xml")))
        z.writestr("docProps/core.xml", CORE)
        z.writestr("xl/workbook.xml", WORKBOOK)
        z.writestr("xl/_rels/workbook.xml.rels", rels(
            ("rId1", "worksheet", "worksheets/sheet1.xml"), ("rId2", "worksheet", "worksheets/sheet2.xml"),
            ("rId3", "chartsheet", "chartsheets/sheet1.xml"), ("rId4", "styles", "styles.xml"),
            ("rId5", "sharedStrings", "sharedStrings.xml")))
        z.writestr("xl/styles.xml", STYLES)
        z.writestr("xl/sharedStrings.xml", strings)
        z.writestr("xl/worksheets/sheet1.xml", sheet1)
        z.writestr("xl/worksheets/_rels/sheet1.xml.rels", rels(
            ("rId1", "comments", "../comments1.xml"), ("rId2", "table", "../tables/table1.xml")))
        z.writestr("xl/worksheets/sheet2.xml", SHEET2)
        z.writestr("xl/chartsheets/sheet1.xml", CHARTSHEET)
        z.writestr("xl/comments1.xml", COMMENTS)
        z.writestr("xl/tables/table1.xml", TABLE)
    return out.getvalue()
