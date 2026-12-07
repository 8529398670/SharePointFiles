"""Reading a Word document: sp_read_docx. Its text as blocks in reading order
(paragraphs with style, heading level and list label; tables; text boxes), or as
Markdown, or an outline of its headings with a hash per section, read in place
with HTTP range requests (sharepointfiles/docx.py). Anyone signed in may read.
"""
from __future__ import annotations

import xml.etree.ElementTree as ET
import zipfile
from typing import Annotated, ClassVar, Literal

import msgspec
from msgspec import UNSET, Meta, UnsetType
import app.sp  # noqa: F401  (first: puts the sharepointfiles package on the path)
from sharepointfiles import docx
from sharepointfiles.errors import SPFError
from starlette.requests import Request

from app.apidocs import QUERY, Reply, route
from app.apidocs import Request as RequestType
from app.routes.helpers import DateTime
from app.routes.sharepoint import (
    TAG, AccountName, DriveID, FileTarget, IfNoneMatch, ItemID, item_meta, locate, same_ctag,
)
from app.routes.sp_helpers import sp_errors


class ReadDocx(RequestType):
    target: FileTarget = ""
    drive_id: DriveID = ""
    item_id: ItemID = ""
    account: AccountName = ""
    detail: Annotated[Literal["text", "markdown", "outline"], QUERY, Meta(description="text (the default): the blocks, with comments, footnotes, endnotes, headers and footers. markdown: the same document as one Markdown string (headings, lists, tables, bold, italic, links, pictures as their parts, footnotes). outline: only the headings, each with the blocks it heads, its word count and a hash: small, and the way to see what changed.")] = "text"  # type: ignore[assignment]
    blocks: Annotated[str, QUERY, Meta(max_length=2000, description="With text or markdown, only these blocks, by number from 1, comma-separated, ranges allowed: 1,3,10-20 or 40- (to the end). Take the ranges from an outline's sections. Default: every block.", extra={"error": "blocks must be at most 2000 characters"})] = ""
    if_none_match: IfNoneMatch = ""


class DocxImage(Reply, omit_defaults=True):
    api_name: ClassVar[str] = "DocxImage"
    api_doc: ClassVar[str] = "A picture or chart in the text."
    part: Annotated[str, Meta(description="The picture's part in the zip, such as word/media/image1.png: fetch it with sp_media.")] | UnsetType = UNSET
    url: Annotated[str, Meta(description="A linked picture's outside address, when it is not stored in the file.")] | UnsetType = UNSET
    chart: Annotated[str, Meta(description="A chart's part, such as word/charts/chart1.xml; sp_render shows it drawn.")] | UnsetType = UNSET
    alt: Annotated[str, Meta(description="Its alternative text.")] | UnsetType = UNSET
    width_px: Annotated[int, Meta(description="Its size on the page, in pixels at 96 per inch.")] | UnsetType = UNSET
    height_px: int | UnsetType = UNSET


class DocxNoteRef(Reply):
    api_name: ClassVar[str] = "DocxNoteRef"
    kind: Annotated[str, Meta(description="footnote or endnote.")]
    id: Annotated[int, Meta(description="Its id in footnotes or endnotes.")]


class DocxCell(Reply, omit_defaults=True):
    api_name: ClassVar[str] = "DocxCell"
    text: Annotated[str, Meta(description="The cell's paragraphs joined by newlines; list items keep their label.")]
    col_span: Annotated[int, Meta(description="Columns it spans, when more than one.")] | UnsetType = UNSET
    merged_above: Annotated[bool, Meta(description="True when it continues the cell above (a vertical merge): its text is empty.")] = False
    images: list[DocxImage] | UnsetType = UNSET
    comments: list[int] | UnsetType = UNSET


class DocxBlock(Reply, omit_defaults=True):
    api_name: ClassVar[str] = "DocxBlock"
    api_doc: ClassVar[str] = "A paragraph or a table, in reading order."
    number: Annotated[int, Meta(description="Its place in the document, from 1: use it in blocks=.")]
    type: Annotated[str, Meta(description="paragraph or table.")]
    text: Annotated[str, Meta(description="A paragraph's text: tabs as \\t, line breaks as \\n.")] | UnsetType = UNSET
    style: Annotated[str, Meta(description="Its style's name, such as Heading 2 or Quote; left out for Normal.")] | UnsetType = UNSET
    heading_level: Annotated[int, Meta(description="0 for a Title, 1 to 9 for a heading (its outline level).")] | UnsetType = UNSET
    list_kind: Annotated[str, Meta(description="In a list: bullet or number.")] | UnsetType = UNSET
    list_level: Annotated[int, Meta(description="In a list: its indent level, from 0.")] | UnsetType = UNSET
    list_label: Annotated[str, Meta(description="A numbered item's label as Word draws it, such as 2. or b) or 1.3; empty for a bullet.")] | UnsetType = UNSET
    list_id: Annotated[int, Meta(description="Which list it belongs to: items with the same list_id count together.")] | UnsetType = UNSET
    align: Annotated[str, Meta(description="center or right, when not left or justified.")] | UnsetType = UNSET
    text_box: Annotated[bool, Meta(description="True for text inside a text box or shape; it follows the paragraph it is anchored to.")] = False
    images: list[DocxImage] | UnsetType = UNSET
    comments: Annotated[list[int], Meta(description="Ids of the comments on it, from comments.")] | UnsetType = UNSET
    notes: Annotated[list[DocxNoteRef], Meta(description="The footnotes and endnotes it refers to.")] | UnsetType = UNSET
    rows: Annotated[list[list[DocxCell]], Meta(description="A table's rows of cells.")] | UnsetType = UNSET


class DocxNote(Reply, omit_defaults=True):
    api_name: ClassVar[str] = "DocxNote"
    api_doc: ClassVar[str] = "A comment, footnote or endnote."
    id: int
    text: str
    author: Annotated[str, Meta(description="A comment's author.")] | UnsetType = UNSET
    initials: str | UnsetType = UNSET
    date: Annotated[str, Meta(description="When a comment was made.")] | UnsetType = UNSET


class DocxHeader(Reply):
    api_name: ClassVar[str] = "DocxHeader"
    type: Annotated[str, Meta(description="header or footer.")]
    kind: Annotated[str, Meta(description="default, first (the first page's) or even (even pages').")]
    part: str
    text: str


class DocxSection(Reply, omit_defaults=True):
    api_name: ClassVar[str] = "DocxSection"
    api_doc: ClassVar[str] = "A heading and the blocks under it, up to the next heading of any level."
    number: Annotated[int, Meta(description="The heading's block number; 0 for the text before the first heading.")]
    text: Annotated[str, Meta(description="The heading's text.")]
    blocks: Annotated[str, Meta(description="The range of blocks it covers, such as 12-30: pass it as blocks=.")]
    words: int
    hash: Annotated[str, Meta(description="16 hex characters that change when any of its blocks does. Keep it and compare next time to know which sections to read again.")]
    level: Annotated[int, Meta(description="0 for a Title, 1 to 9 for a heading.")] | UnsetType = UNSET


class DocxProperties(Reply, omit_defaults=True):
    api_name: ClassVar[str] = "DocxProperties"
    title: str | UnsetType = UNSET
    subject: str | UnsetType = UNSET
    author: str | UnsetType = UNSET
    last_modified_by: str | UnsetType = UNSET
    created: str | UnsetType = UNSET
    modified: str | UnsetType = UNSET
    pages: Annotated[int, Meta(description="As Word last counted them when saving.")] | UnsetType = UNSET
    words: int | UnsetType = UNSET


class DocxFont(Reply):
    api_name: ClassVar[str] = "DocxEmbeddedFont"
    name: str
    parts: Annotated[dict[str, str], Meta(description="regular, bold, italic, bold_italic: each one's part (word/fonts/font1.odttf), for sp_media with fonts=ttf.")]


class ReadDocxReply(Reply, omit_defaults=True):
    name: str
    drive_id: str
    item_id: str
    account: str
    web_url: str
    size: Annotated[int, Meta(description="Bytes.")]
    modified: DateTime | None
    etag: str
    ctag: Annotated[str, Meta(description="Changes whenever the content changes: pass it back as if_none_match.")]
    unchanged: Annotated[bool, Meta(description="True when if_none_match was the current ctag; then nothing is read or sent.")] = False
    block_count: Annotated[int, Meta(description="Blocks in the whole document.")] | UnsetType = UNSET
    hash: Annotated[str, Meta(description="16 hex characters that change when any block does.")] | UnsetType = UNSET
    properties: DocxProperties | UnsetType = UNSET
    blocks: list[DocxBlock] | UnsetType = UNSET
    markdown: str | UnsetType = UNSET
    sections: list[DocxSection] | UnsetType = UNSET
    comments: list[DocxNote] | UnsetType = UNSET
    footnotes: list[DocxNote] | UnsetType = UNSET
    endnotes: list[DocxNote] | UnsetType = UNSET
    headers: Annotated[list[DocxHeader], Meta(description="Headers and footers, each once.")] | UnsetType = UNSET
    embedded_fonts: list[DocxFont] | UnsetType = UNSET


@route(
    "GET /api/sp/docx", summary="Read a Word document",
    tag=TAG, errors=(400, 404, 409, 429),
    description="The text of a .docx in reading order, as blocks: paragraphs (with their style, heading level, "
    "list label as Word numbers it, pictures, comment and note references) and tables (every cell, with spans "
    "and merges), text boxes after the paragraph they sit in; plus comments with their authors, footnotes, "
    "endnotes, headers and footers, document properties and embedded fonts. detail=markdown gives the same as "
    "one Markdown string. detail=outline gives only the headings, each with the range of blocks it heads, its "
    "word count and a hash. Tracked changes read as accepted; field codes are left out and their results kept. "
    "Read in place with HTTP range requests: only the XML parts are fetched, never pictures or the whole file. "
    "A .doc (Word 97-2003) cannot be read here: sp_render draws it.",
    mcp_note="Give target, or drive_id, item_id and account from sp_list_items. For a long document, ask "
    "detail=outline first, then read the sections you need with blocks=12-30 (detail=markdown is the most "
    "compact to read). Keep each section's hash and the ctag: next time pass the ctag as if_none_match, and "
    "if the file changed compare hashes to reread only changed sections. Picture bytes: sp_media with the "
    "parts named here. To see the pages as Word lays them out, sp_render.",
    mcp="sp_read_docx", read_only=True,
)
def read_docx(request: Request, body: ReadDocx) -> ReadDocxReply:
    with sp_errors():
        resolved = locate(request, body.target, body.drive_id, body.item_id, body.account)
        item = resolved.item
        name = item.get("name", "")
        if "folder" in item or not name.lower().endswith(docx.EXTENSIONS):
            hint = ": sp_render draws a .doc" if name.lower().endswith(".doc") else ""
            raise SPFError(f"{name or 'That'} is not a .docx{hint}", "not_docx")
        meta = dict(name=name, drive_id=resolved.drive_id, item_id=item["id"], account=resolved.account,
                    web_url=item.get("webUrl", ""), **item_meta(item))
        if same_ctag(item, body.if_none_match):
            return ReadDocxReply(**meta, unchanged=True)
        try:
            doc = docx.read_document(resolved.graph, resolved.drive_id, item["id"], item)
        except (zipfile.BadZipFile, KeyError, ET.ParseError):
            raise SPFError(f"{name} could not be read as a Word document", "not_docx") from None
        everything = doc["blocks"]
        common = dict(block_count=len(everything), hash=docx.document_hash(everything),
                      properties=msgspec.convert(doc["properties"], DocxProperties))
        if body.detail == "outline":
            return ReadDocxReply(**meta, **common, sections=msgspec.convert(docx.outline(everything), list[DocxSection]))
        chosen = everything
        if body.blocks.strip():
            wanted = docx.parse_blocks(body.blocks, len(everything))
            chosen = [b for b in everything if b["number"] in wanted]
        if body.detail == "markdown":
            # Footnotes go with the blocks that cite them.
            cited = {(n["kind"], n["id"]) for b in chosen for n in b.get("notes", [])}
            notes = {key: [n for n in doc[key] if (key[:-1], n["id"]) in cited] for key in ("footnotes", "endnotes")}
            return ReadDocxReply(**meta, **common, markdown=docx.to_markdown(notes, chosen))
        return ReadDocxReply(
            **meta, **common,
            blocks=msgspec.convert([docx.public(b) for b in chosen], list[DocxBlock]),
            comments=msgspec.convert(doc["comments"], list[DocxNote]),
            footnotes=msgspec.convert(doc["footnotes"], list[DocxNote]),
            endnotes=msgspec.convert(doc["endnotes"], list[DocxNote]),
            headers=msgspec.convert(doc["headers"], list[DocxHeader]),
            embedded_fonts=msgspec.convert(doc["embedded_fonts"], list[DocxFont]),
        )
