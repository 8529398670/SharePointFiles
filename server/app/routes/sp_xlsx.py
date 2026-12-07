"""Reading an Excel workbook: sp_read_xlsx. Its sheets, tables and named ranges,
or the cells of one sheet (values, formulas, comments, merged ranges) as a grid
or a Markdown table, read in place with HTTP range requests
(sharepointfiles/xlsx.py). Anyone signed in may read.
"""
from __future__ import annotations

import xml.etree.ElementTree as ET
import zipfile
from typing import Annotated, ClassVar, Literal

import msgspec
from msgspec import UNSET, Meta, UnsetType
import app.sp  # noqa: F401  (first: puts the sharepointfiles package on the path)
from sharepointfiles import xlsx
from sharepointfiles.errors import SPFError
from starlette.requests import Request

from app.apidocs import QUERY, Reply, route
from app.apidocs import Request as RequestType
from app.routes.helpers import DateTime
from app.routes.sharepoint import (
    TAG, AccountName, DriveID, FileTarget, IfNoneMatch, ItemID, item_meta, locate, same_ctag,
)
from app.routes.sp_helpers import sp_errors

CellValue = str | float | bool | None


class ReadXlsx(RequestType):
    target: FileTarget = ""
    drive_id: DriveID = ""
    item_id: ItemID = ""
    account: AccountName = ""
    detail: Annotated[Literal["values", "markdown", "sheets"], QUERY, Meta(description="values (the default): one sheet's cells as a grid, with formulas, comments and merged ranges. markdown: the same cells as a Markdown table headed by column letters and row numbers. sheets: only the workbook's sheets (used range, tables, hash), named ranges and properties: small, and the way to find what to read.")] = "values"  # type: ignore[assignment]
    sheet: Annotated[str, QUERY, Meta(max_length=200, description="The sheet to read, by name (case ignored) or by place from 1. Default: the first visible worksheet.", extra={"error": "sheet must be at most 200 characters"})] = ""
    range: Annotated[str, QUERY, Meta(max_length=40, description="The cells to read: A1:F50, a cell (B7), whole columns (B:D), whole rows (5:20) or to the sheet's end (A30:H). Default: the whole sheet, up to max_cells.", extra={"error": "range must be at most 40 characters"})] = ""
    max_cells: Annotated[int, QUERY, Meta(ge=1, le=50000, description="The most cells with something in them to return, 1 to 50000; default 5000. A range with no end stops at the first row past it, with truncated and next_range; a closed range holding more is refused.", extra={"error": "max_cells must be a whole number from 1 to 50000"})] = 5000
    if_none_match: IfNoneMatch = ""


class XlsxTable(Reply):
    api_name: ClassVar[str] = "XlsxTable"
    api_doc: ClassVar[str] = "An Excel table (Insert > Table) on a sheet."
    name: str
    range: Annotated[str, Meta(description="Its cells, header row included, such as A1:D40.")]
    columns: Annotated[list[str], Meta(description="Its column headers.")]


class XlsxSheet(Reply, omit_defaults=True):
    api_name: ClassVar[str] = "XlsxSheet"
    number: Annotated[int, Meta(description="Its place in the workbook, from 1: usable as sheet=.")]
    name: str
    state: Annotated[str, Meta(description="visible, hidden or veryHidden.")]
    kind: Annotated[str, Meta(description="worksheet, chart or dialog; only a worksheet has cells.")]
    hash: Annotated[str, Meta(description="16 hex characters that change when the sheet, its comments or tables change (from the zip's directory, so free). Excel keeps all sheets' text in one shared table, so a change to text anywhere changes every sheet's hash.")]
    dimension: Annotated[str, Meta(description="The used range Excel recorded, such as A1:H45; may be empty or stale for files not saved by Excel.")] | UnsetType = UNSET
    tables: list[XlsxTable] | UnsetType = UNSET


class XlsxName(Reply, omit_defaults=True):
    api_name: ClassVar[str] = "XlsxName"
    api_doc: ClassVar[str] = "A named range or constant (Formulas > Name Manager)."
    name: str
    refers_to: Annotated[str, Meta(description="Such as Sheet1!$A$1:$C$10.")]
    sheet: Annotated[str, Meta(description="The sheet it belongs to, when it is not workbook-wide.")] | UnsetType = UNSET


class XlsxComment(Reply):
    api_name: ClassVar[str] = "XlsxComment"
    author: str
    text: str


class XlsxProperties(Reply, omit_defaults=True):
    api_name: ClassVar[str] = "XlsxProperties"
    title: str | UnsetType = UNSET
    author: str | UnsetType = UNSET
    last_modified_by: str | UnsetType = UNSET
    modified: str | UnsetType = UNSET


class ReadXlsxReply(Reply, omit_defaults=True):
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
    sheets: list[XlsxSheet] | UnsetType = UNSET
    names: list[XlsxName] | UnsetType = UNSET
    properties: XlsxProperties | UnsetType = UNSET
    sheet: Annotated[str, Meta(description="The sheet read.")] | UnsetType = UNSET
    sheet_number: int | UnsetType = UNSET
    range: Annotated[str, Meta(description="The cells returned: from the range's start to its last cell with something in it. Empty when there was nothing.")] | UnsetType = UNSET
    rows: Annotated[list[list[CellValue]], Meta(description="With detail=values: a list per row of range, a value per column: text, a number, true or false, an ISO date or time for a number in a date format, an error such as #DIV/0!, or null for an empty cell. Values as Excel last saved them.")] | UnsetType = UNSET
    markdown: str | UnsetType = UNSET
    formulas: Annotated[dict[str, str], Meta(description="With detail=values: each formula by its cell, such as {\"C5\": \"=SUM(A1:A4)\"}; shared formulas written out for every cell.")] | UnsetType = UNSET
    comments: Annotated[dict[str, XlsxComment], Meta(description="Notes on the cells returned, by cell.")] | UnsetType = UNSET
    merged: Annotated[list[str], Meta(description="Merged ranges touching the cells returned, such as A1:C1. Only when the sheet was read to its end: left out when truncated or when a range ended early.")] | UnsetType = UNSET
    cell_count: Annotated[int, Meta(description="Cells with something in them returned.")] | UnsetType = UNSET
    truncated: Annotated[bool, Meta(description="True when max_cells stopped the read: ask for next_range next.")] = False
    next_range: Annotated[str, Meta(description="When truncated: the range to ask for next.")] | UnsetType = UNSET


@route(
    "GET /api/sp/xlsx", summary="Read an Excel workbook",
    tag=TAG, errors=(400, 404, 409, 429),
    description="The cells of one sheet of a .xlsx: values as a grid (text, numbers, true/false, dates as ISO "
    "text, errors), every formula by its cell (shared formulas written out), notes, and merged ranges; or as a "
    "Markdown table. detail=sheets lists the workbook's sheets (used range, hidden or not, Excel tables with "
    "their columns, a change hash), named ranges and properties without reading any cells. Values are the ones "
    "Excel saved: formulas are not recalculated, and number formats other than dates are not applied. Read in "
    "place with HTTP range requests: only the workbook's small parts, its shared text and the sheet asked for, "
    "which is left as soon as the range is read. A .xls or .xlsb cannot be read here: sp_render draws it.",
    mcp_note="Give target, or drive_id, item_id and account from sp_list_items. Start with detail=sheets to see "
    "the sheets and their used ranges, then read one with sheet= and range= (detail=markdown is the most "
    "compact to read). For a big sheet, follow next_range while truncated is true. Keep the ctag and pass it "
    "as if_none_match next time; the sheets' hashes tell which sheets changed.",
    mcp="sp_read_xlsx", read_only=True,
)
def read_xlsx(request: Request, body: ReadXlsx) -> ReadXlsxReply:
    with sp_errors():
        cell_range = body.range
        if cell_range.strip():
            xlsx.parse_range(cell_range)        # refuse a bad range before any reading
        resolved = locate(request, body.target, body.drive_id, body.item_id, body.account)
        item = resolved.item
        name = item.get("name", "")
        if "folder" in item or not name.lower().endswith(xlsx.EXTENSIONS):
            hint = ": sp_render draws it" if name.lower().endswith((".xls", ".xlsb")) else ""
            raise SPFError(f"{name or 'That'} is not a .xlsx{hint}", "not_xlsx")
        meta = dict(name=name, drive_id=resolved.drive_id, item_id=item["id"], account=resolved.account,
                    web_url=item.get("webUrl", ""), **item_meta(item))
        if same_ctag(item, body.if_none_match):
            return ReadXlsxReply(**meta, unchanged=True)
        try:
            if body.detail == "sheets":
                book = xlsx.read_overview(resolved.graph, resolved.drive_id, item["id"], item)
                return ReadXlsxReply(
                    **meta, sheets=msgspec.convert(book["sheets"], list[XlsxSheet]),
                    names=msgspec.convert(book["names"], list[XlsxName]),
                    properties=msgspec.convert(book["properties"], XlsxProperties))
            cells = xlsx.read_cells(resolved.graph, resolved.drive_id, item["id"], item, body.sheet, cell_range,
                                    body.max_cells)
        except (zipfile.BadZipFile, KeyError, ET.ParseError, ValueError):
            raise SPFError(f"{name} could not be read as an Excel workbook", "not_xlsx") from None
    common = dict(sheet=cells["sheet"], sheet_number=cells["sheet_number"], range=cells["range"],
                  cell_count=cells["cell_count"], truncated=cells.get("truncated", False))
    if "next_range" in cells:
        common["next_range"] = cells["next_range"]
    if body.detail == "markdown":
        return ReadXlsxReply(**meta, **common, markdown=xlsx.to_markdown(cells))
    extra = {}
    if "comments" in cells:
        extra["comments"] = {ref: XlsxComment(**c) for ref, c in cells["comments"].items()}
    if "merged" in cells:
        extra["merged"] = cells["merged"]
    return ReadXlsxReply(**meta, **common, rows=cells["rows"], formulas=cells["formulas"], **extra)
