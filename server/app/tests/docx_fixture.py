"""A small .docx built by hand with zipfile, for the SharePoint tests. Its body,
block by block:

  1  Title "Annual report"
  2  Heading 1 "Introduction"
  3  "This is important and strong, see the site.": bold run, a run in the
     Strong character style, an external hyperlink, footnote 1, comment 0
  4  numbered "First" (1.)          5  "Sub a" (a))     6  "Sub b" (b))
  7  numbered "Second" (2.)         8  bullet "Point"
  9  a table: header row, a cell spanning two columns, a vertical merge
 10  Heading 2 "Details"
 11  tracked changes (one insertion kept, one deletion dropped), a PAGE field
     (code dropped, result kept) and a HYPERLINK field
 12  a picture (word/media/image1.png, alt "A chart") with a text box
     (mc:AlternateContent, whose VML fallback repeats the text box)
 13  the text box's paragraph "Boxed"
 14  details_text

plus a default header, footnote 1, comment 0 by Ann, core and app properties,
and an embedded obfuscated font (word/fonts/font1.odttf, key FONT_KEY)."""
from __future__ import annotations

import io
import zipfile

NS = ('xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
      'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
      'xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" '
      'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
      'xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture" '
      'xmlns:wps="http://schemas.microsoft.com/office/word/2010/wordprocessingShape" '
      'xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006" '
      'xmlns:v="urn:schemas-microsoft-com:vml"')
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PNG = (b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15\xc4\x89"
       b"\x00\x00\x00\rIDATx\x9cc\xf8\x0f\x00\x00\x01\x01\x00\x05\x18\xd8N\x00\x00\x00\x00IEND\xaeB`\x82") * 400
FONT_KEY = "{0A1B2C3D-4E5F-6071-8293-A4B5C6D7E8F9}"
TTF = b"\x00\x01\x00\x00" + bytes(range(28)) + b"the rest of a font, left as it is"


def obfuscate(data: bytes, guid: str) -> bytes:
    key = bytes.fromhex(guid.strip("{}").replace("-", ""))[::-1]
    return bytes(b ^ key[i % 16] for i, b in enumerate(data[:32])) + data[32:]


def rels(*items: tuple[str, str, str] | tuple[str, str, str, str]) -> str:
    body = ""
    for rid, kind, target, *mode in items:
        extra = ' TargetMode="External"' if mode else ""
        body += f'<Relationship Id="{rid}" Type="{REL}/{kind}" Target="{target}"{extra}/>'
    return f'<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">{body}</Relationships>'


def p(text: str = "", style: str = "", num: tuple[int, int] | None = None, inner: str = "") -> str:
    ppr = ""
    if style or num:
        ppr = "<w:pPr>" + (f'<w:pStyle w:val="{style}"/>' if style else "")
        if num:
            ppr += f'<w:numPr><w:ilvl w:val="{num[1]}"/><w:numId w:val="{num[0]}"/></w:numPr>'
        ppr += "</w:pPr>"
    run = f'<w:r><w:t xml:space="preserve">{text}</w:t></w:r>' if text else ""
    return f"<w:p>{ppr}{run}{inner}</w:p>"


def r(text: str, props: str = "") -> str:
    return f'<w:r>{"<w:rPr>" + props + "</w:rPr>" if props else ""}<w:t xml:space="preserve">{text}</w:t></w:r>'


STYLES = f"""<?xml version="1.0"?><w:styles {NS}>
<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style>
<w:style w:type="paragraph" w:styleId="Title"><w:name w:val="Title"/><w:basedOn w:val="Normal"/></w:style>
<w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="heading 1"/><w:basedOn w:val="Normal"/>
  <w:pPr><w:outlineLvl w:val="0"/></w:pPr><w:rPr><w:b/></w:rPr></w:style>
<w:style w:type="paragraph" w:styleId="Heading2"><w:name w:val="heading 2"/><w:basedOn w:val="Heading1"/>
  <w:pPr><w:outlineLvl w:val="1"/></w:pPr></w:style>
<w:style w:type="paragraph" w:styleId="ListBullet"><w:name w:val="List Bullet"/>
  <w:pPr><w:numPr><w:numId w:val="1"/></w:numPr></w:pPr></w:style>
<w:style w:type="character" w:styleId="Strong"><w:name w:val="Strong"/><w:rPr><w:b/></w:rPr></w:style>
<w:style w:type="table" w:styleId="TableGrid"><w:name w:val="Table Grid"/></w:style>
</w:styles>"""

NUMBERING = f"""<?xml version="1.0"?><w:numbering {NS}>
<w:abstractNum w:abstractNumId="0"><w:lvl w:ilvl="0"><w:numFmt w:val="bullet"/><w:lvlText w:val="•"/></w:lvl></w:abstractNum>
<w:abstractNum w:abstractNumId="1">
  <w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="decimal"/><w:lvlText w:val="%1."/></w:lvl>
  <w:lvl w:ilvl="1"><w:start w:val="1"/><w:numFmt w:val="lowerLetter"/><w:lvlText w:val="%2)"/></w:lvl>
</w:abstractNum>
<w:num w:numId="1"><w:abstractNumId w:val="0"/></w:num>
<w:num w:numId="2"><w:abstractNumId w:val="1"/></w:num>
</w:numbering>"""

PICTURE = """<w:r><w:drawing><wp:inline><wp:extent cx="1905000" cy="952500"/><wp:docPr id="1" name="Picture 1" descr="A chart"/>
<a:graphic><a:graphicData><pic:pic><pic:blipFill><a:blip r:embed="rId5"/></pic:blipFill></pic:pic></a:graphicData></a:graphic>
</wp:inline></w:drawing></w:r>"""
TEXT_BOX = """<w:r><mc:AlternateContent><mc:Choice Requires="wps"><w:drawing><wp:anchor><wp:extent cx="100" cy="100"/>
<wp:docPr id="2" name="Text Box 2"/><a:graphic><a:graphicData><wps:wsp><wps:txbx><w:txbxContent>
<w:p><w:r><w:t>Boxed</w:t></w:r></w:p></w:txbxContent></wps:txbx></wps:wsp></a:graphicData></a:graphic>
</wp:anchor></w:drawing></mc:Choice><mc:Fallback><w:pict><v:shape><v:textbox><w:txbxContent>
<w:p><w:r><w:t>Boxed</w:t></w:r></w:p></w:txbxContent></v:textbox></v:shape></w:pict></mc:Fallback></mc:AlternateContent></w:r>"""


def cell(text: str, props: str = "") -> str:
    return f'<w:tc>{"<w:tcPr>" + props + "</w:tcPr>" if props else ""}{p(text)}</w:tc>'


def document(details_text: str) -> str:
    north = cell("North", '<w:vMerge w:val="restart"/>')
    both = cell("Both quarters", '<w:gridSpan w:val="2"/>')
    table = ('<w:tbl><w:tblPr><w:tblStyle w:val="TableGrid"/></w:tblPr>'
             + "<w:tr>" + cell("Region") + cell("Q1") + cell("Q2") + "</w:tr>"
             + "<w:tr>" + north + both + "</w:tr>"
             + "<w:tr>" + cell("", "<w:vMerge/>") + cell("") + cell("12") + "</w:tr></w:tbl>")
    intro = ('<w:commentRangeStart w:id="0"/>' + r("This is ") + r("important", "<w:b/>") + r(" and ")
             + r("strong", '<w:rStyle w:val="Strong"/>') + r(", see ")
             + '<w:hyperlink r:id="rId6">' + r("the site") + "</w:hyperlink>" + r(".")
             + '<w:r><w:rPr><w:vertAlign w:val="superscript"/></w:rPr><w:footnoteReference w:id="1"/></w:r>'
             + '<w:commentRangeEnd w:id="0"/><w:r><w:commentReference w:id="0"/></w:r>')
    changes = (r("Kept ") + '<w:ins w:id="5" w:author="Ann">' + r("added ") + "</w:ins>"
               + '<w:del w:id="6" w:author="Ann"><w:r><w:delText>gone </w:delText></w:r></w:del>'
               + r("page ") + '<w:r><w:fldChar w:fldCharType="begin"/></w:r><w:r><w:instrText> PAGE </w:instrText></w:r>'
               + '<w:r><w:fldChar w:fldCharType="separate"/></w:r>' + r("3")
               + '<w:r><w:fldChar w:fldCharType="end"/></w:r>' + r(" at ")
               + '<w:r><w:fldChar w:fldCharType="begin"/></w:r>'
               + '<w:r><w:instrText xml:space="preserve"> HYPERLINK "https://example.com/x" </w:instrText></w:r>'
               + '<w:r><w:fldChar w:fldCharType="separate"/></w:r>' + r("example")
               + '<w:r><w:fldChar w:fldCharType="end"/></w:r>')
    body = (p("Annual report", "Title") + p("Introduction", "Heading1") + p(inner=intro)
            + p("First", num=(2, 0)) + p("Sub a", num=(2, 1)) + p("Sub b", num=(2, 1)) + p("Second", num=(2, 0))
            + p("Point", "ListBullet") + table + p("Details", "Heading2") + p(inner=changes)
            + p("Figure:", inner=PICTURE + TEXT_BOX) + p(details_text)
            + '<w:sectPr><w:headerReference w:type="default" r:id="rId7"/></w:sectPr>')
    return f'<?xml version="1.0"?><w:document {NS}><w:body>{body}</w:body></w:document>'


FOOTNOTES = f"""<?xml version="1.0"?><w:footnotes {NS}>
<w:footnote w:type="separator" w:id="-1"><w:p><w:r><w:separator/></w:r></w:p></w:footnote>
<w:footnote w:id="1"><w:p><w:r><w:t>A note.</w:t></w:r></w:p></w:footnote></w:footnotes>"""
COMMENTS = f"""<?xml version="1.0"?><w:comments {NS}>
<w:comment w:id="0" w:author="Ann" w:initials="AB" w:date="2026-12-01T10:00:00Z"><w:p><w:r><w:t>Check this</w:t></w:r></w:p></w:comment>
</w:comments>"""
HEADER = f'<?xml version="1.0"?><w:hdr {NS}>{p("Confidential")}</w:hdr>'
FONT_TABLE = (f'<?xml version="1.0"?><w:fonts {NS}><w:font w:name="Lato"><w:embedRegular r:id="rId1" '
              f'w:fontKey="{FONT_KEY}"/></w:font><w:font w:name="Calibri"/></w:fonts>')
CORE = ('<?xml version="1.0"?><cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
        'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/">'
        '<dc:title>Annual report 2026</dc:title><dc:creator>Ann</dc:creator><cp:lastModifiedBy>Bo</cp:lastModifiedBy>'
        '</cp:coreProperties>')
APP = ('<?xml version="1.0"?><Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties">'
       '<Pages>2</Pages><Words>40</Words></Properties>')


def build(details_text: str = "The end.") -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", '<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"/>')
        z.writestr("_rels/.rels", rels(("rId1", "officeDocument", "word/document.xml")))
        z.writestr("docProps/core.xml", CORE)
        z.writestr("docProps/app.xml", APP)
        z.writestr("word/document.xml", document(details_text))
        z.writestr("word/_rels/document.xml.rels", rels(
            ("rId1", "styles", "styles.xml"), ("rId2", "numbering", "numbering.xml"),
            ("rId3", "footnotes", "footnotes.xml"), ("rId4", "comments", "comments.xml"),
            ("rId5", "image", "media/image1.png"), ("rId6", "hyperlink", "https://example.com/site", "External"),
            ("rId7", "header", "header1.xml"), ("rId8", "fontTable", "fontTable.xml")))
        z.writestr("word/styles.xml", STYLES)
        z.writestr("word/numbering.xml", NUMBERING)
        z.writestr("word/footnotes.xml", FOOTNOTES)
        z.writestr("word/comments.xml", COMMENTS)
        z.writestr("word/header1.xml", HEADER)
        z.writestr("word/fontTable.xml", FONT_TABLE)
        z.writestr("word/_rels/fontTable.xml.rels", rels(("rId1", "font", "fonts/font1.odttf")))
        z.writestr("word/fonts/font1.odttf", obfuscate(TTF, FONT_KEY))
        z.writestr("word/media/image1.png", PNG, compress_type=zipfile.ZIP_STORED)
    return out.getvalue()
