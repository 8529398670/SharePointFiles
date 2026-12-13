"""Reading SharePoint and OneDrive: the accounts and remotes this server holds,
listing files, a file's download address, and .pptx slides (their text, or
their whole layout), and the pictures and fonts in an Office file. Anyone signed in may read, by a
browser or an API key, viewers included; managing accounts and remotes is
app/routes/sp_admin.py.

Every handler is a plain function, so it runs in a worker thread: the Graph
calls and the token refreshes behind them are blocking.
"""
from __future__ import annotations

import base64
import mimetypes
import re
import struct
import xml.etree.ElementTree as ET
import zipfile
from typing import Annotated, Any, ClassVar, Literal

import msgspec
from msgspec import UNSET, Meta, UnsetType
import app.sp  # noqa: F401  (first: puts the sharepointfiles package on the path)
from sharepointfiles import docx, eot
from sharepointfiles.errors import SPFError
from sharepointfiles.pptx import parse_slides, read_parts, slide_texts
from sharepointfiles.pptx_layout import deck_index, deck_layout
from starlette.requests import Request

from app.apidocs import QUERY, Reply, route
from app.apidocs import Request as RequestType
from app.models import ms_accounts, sp_remotes
from app.routes.helpers import DateTime, Page, Paged, Refused, cut_page, get_store
from app.routes.sp_helpers import caller_id, get_sharepoint, remote_owner, sp_errors
from app.sp import targets

TAG = "SharePoint"
PPTX_EXTENSIONS = (".pptx", ".pptm", ".ppsx", ".potx")

TARGET_HELP = ("What to read: me (an account's OneDrive), a remote's name, remote:path/in/it, or an https:// "
               "SharePoint or OneDrive address -- a file or folder's own address, a Doc.aspx link, or a sharing link.")
Target = Annotated[str, QUERY, Meta(max_length=4000, description="Required. " + TARGET_HELP, extra={"error": "target must be at most 4000 characters"})]
AccountName = Annotated[str, QUERY, Meta(max_length=40, description="The Microsoft account to read with. Default: the remote's own, or for an address the first account that can open it, or the default account.", extra={"error": "account must be at most 40 characters"})]


class MSAccountRow(Reply):
    api_name: ClassVar[str] = "MSAccount"
    api_doc: ClassVar[str] = "A Microsoft account this server reads through. Never its token."
    name: str
    username: Annotated[str, Meta(description="The Microsoft user it signed in as, when known.")]
    default: bool
    remotes: Annotated[int, Meta(description="Remotes that read through it.")]
    source: Annotated[str, Meta(description="import or sign-in.")]
    created_at: DateTime | None
    last_ok_at: Annotated[DateTime | None, Meta(description="When its sign-in last worked.")]
    last_error: Annotated[str, Meta(description="Why its sign-in last failed, or empty.")]


class ListMSAccountsReply(Paged):
    accounts: list[MSAccountRow]


@route(
    "GET /api/sp/accounts", summary="List Microsoft accounts",
    tag=TAG,
    description="The Microsoft accounts this server reads SharePoint and OneDrive through, a page at a time, "
    "and whether each one's sign-in still works.",
    mcp_note="Pass a name as account to the other sp_ tools to read through that account.",
    mcp="sp_list_accounts", read_only=True,
)
def list_accounts(request: Request, body: Page) -> ListMSAccountsReply:
    store = get_store(request)
    default = ms_accounts.default_name(store)
    rows = [
        MSAccountRow(
            name=a.name, username=a.username, default=a.name == default, remotes=len(ms_accounts.remotes_using(store, a.name)),
            source=a.source, created_at=a.created_at, last_ok_at=a.last_ok_at, last_error=a.last_error,
        )
        for a in ms_accounts.list_accounts(store)
    ]
    page = cut_page(rows, body)
    return ListMSAccountsReply(accounts=page.pop("rows"), **page)


class RemoteRow(Reply):
    api_name: ClassVar[str] = "Remote"
    api_doc: ClassVar[str] = "A named drive, one SharePoint library or one OneDrive, that belongs to one person."
    user_id: Annotated[int, Meta(description="The account whose remote it is.")]
    name: str
    account: Annotated[str, Meta(description="The Microsoft account it reads through.")]
    drive_type: Annotated[str, Meta(description="documentLibrary, business or personal.")]
    drive_id: str
    drive_name: str
    web_url: str
    source: str
    writable: Annotated[bool, Meta(description="Whether it takes uploads (sp_upload, sp_replace) while sharepoint.write_enabled is on. Only an admin's browser session changes it.")]


class ListRemotesReply(Paged):
    remotes: list[RemoteRow]


def remote_row(r: sp_remotes.Remote) -> RemoteRow:
    return RemoteRow(user_id=r.user_id, name=r.name, account=r.account, drive_type=r.drive_type, drive_id=r.drive_id,
                     drive_name=r.drive_name, web_url=r.web_url, source=r.source, writable=r.writable)


class ListRemotes(Page):
    user_id: Annotated[int, QUERY, Meta(ge=0, description="Admins only: whose remotes to list. Default: your own.", extra={"error": "invalid user id"})] = 0


@route(
    "GET /api/sp/remotes", summary="List remotes",
    tag=TAG, errors=(403,),
    description="Your own named drives (SharePoint libraries and OneDrives), a page at a time. Each person has "
    "their own remotes; an admin may list another person's with user_id.",
    mcp_note="Use a name as target in sp_list_items, or name:path/in/it for something inside it.",
    mcp="sp_list_remotes", read_only=True,
)
def list_remotes(request: Request, body: ListRemotes) -> ListRemotesReply:
    page = cut_page([remote_row(r) for r in sp_remotes.list_remotes(get_store(request), remote_owner(request, body.user_id))], body)
    return ListRemotesReply(remotes=page.pop("rows"), **page)


class ListLibraries(RequestType):
    host: Annotated[str, QUERY, Meta(max_length=253, pattern=r"^[A-Za-z0-9.-]*$", description="Required. The SharePoint host: contoso.sharepoint.com.", extra={"error": "host must be a host name such as contoso.sharepoint.com"})] = ""
    site: Annotated[str, QUERY, Meta(max_length=400, description="Required. The site's path: sites/MyLab.", extra={"error": "site must be a path such as sites/MyLab"})] = ""
    account: AccountName = ""


class LibraryRow(Reply):
    api_name: ClassVar[str] = "Library"
    drive_id: str
    name: str
    drive_type: str
    web_url: str


class ListLibrariesReply(Reply):
    libraries: list[LibraryRow]


@route(
    "GET /api/sp/libraries", summary="List a site's libraries",
    tag=TAG, errors=(404, 409, 429),
    description="The document libraries of one SharePoint site.",
    mcp_note="A library's web_url works as target in sp_list_items; an admin can save one as a remote.",
    mcp="sp_list_libraries", read_only=True,
)
def list_libraries(request: Request, body: ListLibraries) -> ListLibrariesReply:
    if not body.host or not body.site.strip("/"):
        raise Refused(400, "host and site are both required")
    sp = get_sharepoint(request)
    with sp_errors():
        graph = sp.graph(sp.account_name(body.account))
        drives = graph.drives(body.host, body.site)
    return ListLibrariesReply(libraries=[
        LibraryRow(drive_id=d["id"], name=d.get("name", ""), drive_type=d.get("driveType", ""), web_url=d.get("webUrl", ""))
        for d in drives
    ])


class ItemRow(Reply):
    api_name: ClassVar[str] = "Item"
    api_doc: ClassVar[str] = "A file or folder on a drive."
    path: Annotated[str, Meta(description="Its path inside its drive.")]
    name: str
    folder: bool
    size: Annotated[int, Meta(description="Bytes; a folder's is everything in it.")]
    modified: DateTime | None
    drive_id: str
    item_id: str
    web_url: str
    file_url: Annotated[str, Meta(description="Its plain address (https://host/sites/x/Shared%20Documents/a/b.pptx), as the Office desktop apps open it, where web_url may be a Doc.aspx viewer link. Empty where Microsoft gives none.")]
    account: Annotated[str, Meta(description="The Microsoft account that read it: pass it back as account with drive_id and item_id.")]
    etag: Annotated[str, Meta(description="Changes when the item or its metadata changes.")]
    ctag: Annotated[str, Meta(description="Changes when the file's content changes: pass it as if_none_match to sp_read_pptx or sp_download_url.")]


class ListItems(Page):
    target: Target = ""
    account: AccountName = ""
    recursive: Annotated[bool, QUERY, Meta(description="Everything below the folder, not just what is in it. Stops at sharepoint.walk_max_items.")] = False
    ext: Annotated[str, QUERY, Meta(max_length=200, pattern=r"^[A-Za-z0-9.,]*$", description="Only files ending in one of these, comma-separated: .pptx or pptx,docx. Leaves folders out.", extra={"error": "ext must be extensions such as .pptx,.docx"})] = ""
    files_only: Annotated[bool, QUERY, Meta(description="Leave folders out.")] = False


class ListItemsReply(Paged):
    items: list[ItemRow]
    target: Annotated[ItemRow, Meta(description="What target named.")]
    truncated: Annotated[bool, Meta(description="Whether a recursive listing stopped at its limit before the end.")]


def require_target(target: str) -> str:
    if not target.strip():
        raise Refused(400, "target is required")
    return target


def extensions(text: str) -> tuple[str, ...]:
    return tuple("." + part.strip().lstrip(".").lower() for part in text.split(",") if part.strip().lstrip("."))


@route(
    "GET /api/sp/items", summary="List files",
    tag=TAG, errors=(404, 409, 429),
    description="What is in a folder, a library or a OneDrive, or everything below it with recursive, a page at "
    "a time. A file target lists just that file.",
    mcp_note="For a .pptx, pass its web_url (or drive_id, item_id and account) to sp_read_pptx. next is the "
    "offset of the following page, or null on the last one.",
    mcp="sp_list_items", read_only=True,
)
def list_items(request: Request, body: ListItems) -> ListItemsReply:
    sp = get_sharepoint(request)
    with sp_errors():
        resolved = targets.resolve(sp, caller_id(request), require_target(body.target), body.account, own_hosts(request))
        rows, truncated = targets.listing(sp, resolved, body.recursive, extensions(body.ext), body.files_only)
    page = cut_page([ItemRow(**r) for r in rows], body)
    here = ItemRow(**targets.row(resolved.account, resolved.item, resolved.path, resolved.drive_id))
    return ListItemsReply(items=page.pop("rows"), target=here, truncated=truncated, **page)


class GetItem(RequestType):
    target: Target = ""
    account: AccountName = ""


def own_hosts(request: Request) -> tuple[str, ...]:
    """The host this request reached the server at: a link to this server's
    own routes on it is taken apart rather than sent to Microsoft."""
    return (request.url.hostname or "",)


@route(
    "GET /api/sp/item", summary="Look up a file or folder",
    tag=TAG, errors=(404, 409, 429),
    description="One file or folder: where it is, its ids, size, when it changed, and its etag and ctag. Turns a "
    "sharing link into the item it points at.",
    mcp_note="ctag changes whenever the file's content changes: keep it, and pass it as if_none_match to "
    "sp_read_pptx or sp_download_url to learn in one call whether the file changed.",
    mcp="sp_get_item", read_only=True,
)
def get_item(request: Request, body: GetItem) -> ItemRow:
    sp = get_sharepoint(request)
    with sp_errors():
        resolved = targets.resolve(sp, caller_id(request), require_target(body.target), body.account, own_hosts(request))
    return ItemRow(**targets.row(resolved.account, resolved.item, resolved.path, resolved.drive_id))


FILE_TARGET_HELP = TARGET_HELP + (" This server's own /api/sp/pptx?drive_id=...&item_id=... link works too. Or leave "
                                  "target out and give drive_id and item_id.")
FileTarget = Annotated[str, QUERY, Meta(max_length=4000, description=FILE_TARGET_HELP, extra={"error": "target must be at most 4000 characters"})]
DriveID = Annotated[str, QUERY, Meta(max_length=200, description="With item_id, instead of target: from sp_list_items or sp_get_item.", extra={"error": "drive_id must be at most 200 characters"})]
ItemID = Annotated[str, QUERY, Meta(max_length=200, extra={"error": "item_id must be at most 200 characters"})]
IfNoneMatch = Annotated[str, QUERY, Meta(max_length=400, description="A ctag kept from an earlier reply. When the file's ctag is still this one, the reply is just its metadata and unchanged: true, and nothing else is read.", extra={"error": "if_none_match must be at most 400 characters"})]


def locate(request: Request, target: str, drive_id: str, item_id: str, account: str) -> targets.Resolved:
    """The file a request names, by target or by drive_id and item_id. Run
    inside sp_errors()."""
    sp = get_sharepoint(request)
    if target:
        return targets.resolve(sp, caller_id(request), target, account, own_hosts(request))
    if not (drive_id and item_id):
        raise Refused(400, "give target, or drive_id and item_id")
    return targets.by_ids(sp, drive_id, item_id, account)


def same_ctag(item: dict[str, Any], kept: str) -> bool:
    current = item.get("cTag") or ""
    return bool(kept and current) and kept.strip().strip('"') == current.strip('"')


def file_only(item: dict[str, Any]) -> None:
    if "folder" in item or item.get("root") is not None:
        raise SPFError(f"{item.get('name') or 'That'} is a folder: name a file", "is_folder")


class DownloadFile(RequestType):
    target: FileTarget = ""
    drive_id: DriveID = ""
    item_id: ItemID = ""
    account: AccountName = ""
    if_none_match: IfNoneMatch = ""


class DownloadReply(Reply, omit_defaults=True):
    name: str
    drive_id: str
    item_id: str
    account: str
    size: Annotated[int, Meta(description="Bytes.")]
    modified: DateTime | None
    etag: str
    ctag: Annotated[str, Meta(description="Changes whenever the content changes: pass it back as if_none_match.")]
    mime_type: str
    unchanged: Annotated[bool, Meta(description="True when if_none_match was the current ctag; then there is no download_url.")] = False
    download_url: Annotated[str, Meta(description="A short-lived, pre-authenticated address: a plain GET with no headers returns the whole file. Anyone holding it can download the file until it expires, so never share or log it.")] | UnsetType = UNSET
    expires_in_seconds: Annotated[int, Meta(description="About how long download_url works; approximate, set by Microsoft.")] | UnsetType = UNSET


DOWNLOAD_URL_SECONDS = 3600


def item_meta(item: dict[str, Any]) -> dict[str, Any]:
    return {"size": int(item.get("size") or 0), "modified": item.get("lastModifiedDateTime"),
            "etag": item.get("eTag", ""), "ctag": item.get("cTag", "")}


@route(
    "GET /api/sp/download", summary="Get a file's download address",
    tag=TAG, errors=(400, 404, 409, 429),
    description="Any file's metadata and a short-lived, pre-authenticated address that returns its whole content "
    "to a plain GET with no headers (curl -o file URL). The address works for anyone who holds it until it "
    "expires, in about an hour (approximate), so it must not be shared or logged. Folders are refused.",
    mcp_note="To copy a presentation's pictures and embedded fonts, either download the whole file and unzip "
    "ppt/media/* and ppt/fonts/*, or ask sp_media for the parts sp_read_pptx with detail=layout names. "
    "Pass a kept ctag as if_none_match to skip the address when nothing changed.",
    mcp="sp_download_url", read_only=True,
)
def download_url(request: Request, body: DownloadFile) -> DownloadReply:
    with sp_errors():
        resolved = locate(request, body.target, body.drive_id, body.item_id, body.account)
        item = resolved.item
        file_only(item)
        meta = dict(name=item.get("name", ""), drive_id=resolved.drive_id, item_id=item["id"], account=resolved.account,
                    mime_type=(item.get("file") or {}).get("mimeType", ""), **item_meta(item))
        if same_ctag(item, body.if_none_match):
            return DownloadReply(**meta, unchanged=True)
        if "@microsoft.graph.downloadUrl" not in item:
            item = resolved.graph.get(f"/drives/{resolved.drive_id}/items/{item['id']}")
            meta.update(item_meta(item))
        url = item.get("@microsoft.graph.downloadUrl")
        if not url:
            raise SPFError(f"Microsoft gave no download address for {item.get('name', 'that file')}", "graph_error")
    return DownloadReply(**meta, download_url=url, expires_in_seconds=DOWNLOAD_URL_SECONDS)


class ReadPptx(RequestType):
    target: FileTarget = ""
    drive_id: DriveID = ""
    item_id: ItemID = ""
    account: AccountName = ""
    detail: Annotated[Literal["text", "layout", "index"], QUERY, Meta(description="text (the default): each slide's paragraphs. layout: also the slide size, theme, embedded fonts, and per slide its layout, background, notes and every shape's position, fill, line, text runs with resolved fonts and colors, tables and pictures. index: only each slide's number, id, part, title, hash and hidden, plus slide_size and theme_hash: small, and the way to see what changed.")] = "text"  # type: ignore[assignment]
    slides: Annotated[str, QUERY, Meta(max_length=2000, description="With detail=text or layout, read only these slides, comma-separated: id:256 is the slide with that id (stable when slides are moved), a bare number such as 3 is the slide's place in the deck, from 1. Such as 3,id:257. Only their parts are fetched. A slide the deck lacks is refused. Default: every slide.", extra={"error": "slides must be at most 2000 characters"})] = ""
    if_none_match: IfNoneMatch = ""


# --- detail=layout: what each part of a slide looks like ------------------------------------

Color = Annotated[str | None, Meta(description="#RRGGBB, scheme colors resolved through the theme; null when it could not be.")]


class Box(Reply):
    api_name: ClassVar[str] = "PptxBox"
    api_doc: ClassVar[str] = "Position and size: x, y, width, height in EMU (914400 to the inch), and the same in px on a slide 1920 px wide."
    x: int
    y: int
    width: int
    height: int
    x_px: float
    y_px: float
    width_px: float
    height_px: float


class GradientStop(Reply):
    api_name: ClassVar[str] = "PptxGradientStop"
    position: Annotated[float, Meta(description="Percent along the gradient.")]
    color: Color


class Fill(Reply, omit_defaults=True):
    api_name: ClassVar[str] = "PptxFill"
    type: Annotated[str, Meta(description="solid, gradient, picture, pattern, none or group.")]
    color: Color | UnsetType = UNSET
    alpha: Annotated[float, Meta(description="Opacity 0..1, when not opaque.")] | UnsetType = UNSET
    stops: list[GradientStop] | UnsetType = UNSET
    angle: Annotated[float, Meta(description="A linear gradient's angle in degrees.")] | UnsetType = UNSET
    image_part: Annotated[str, Meta(description="A picture fill's part in the zip: fetch it with sp_media.")] | UnsetType = UNSET
    hash: Annotated[str, Meta(description="The picture's crc32 and byte size from the zip's directory, such as 1a2b3c4d-52114: equal hashes are the same picture.")] | UnsetType = UNSET
    background: Annotated[str | None, Meta(description="A pattern's background color.")] | UnsetType = UNSET
    theme_style: Annotated[int, Meta(description="A background from the theme's fill styles: its index.")] | UnsetType = UNSET
    source: Annotated[str, Meta(description="A background's: slide, layout or master, whichever set it.")] | UnsetType = UNSET


class Line(Reply, omit_defaults=True):
    api_name: ClassVar[str] = "PptxLine"
    type: Annotated[str, Meta(description="solid or none.")]
    color: Color | UnsetType = UNSET
    width_pt: float | UnsetType = UNSET
    dash: str | UnsetType = UNSET


class Spacing(Reply, omit_defaults=True):
    api_name: ClassVar[str] = "PptxSpacing"
    api_doc: ClassVar[str] = "One of percent (of the line) or pt."
    percent: float | UnsetType = UNSET
    pt: float | UnsetType = UNSET


class Bullet(Reply, omit_defaults=True):
    api_name: ClassVar[str] = "PptxBullet"
    type: Annotated[str, Meta(description="char, number or picture.")]
    char: str | UnsetType = UNSET
    scheme: Annotated[str, Meta(description="A numbered bullet's style, such as arabicPeriod.")] | UnsetType = UNSET
    start: int | UnsetType = UNSET
    font: str | UnsetType = UNSET
    color: Color | UnsetType = UNSET


class Run(Reply, omit_defaults=True):
    api_name: ClassVar[str] = "PptxRun"
    api_doc: ClassVar[str] = "A stretch of text in one style, every value resolved through the placeholder, layout, master and theme."
    text: Annotated[str, Meta(description="A line break is a run whose text is a newline.")]
    font: Annotated[str, Meta(description="The latin typeface, theme fonts (+mj-lt, +mn-lt) resolved.")] | UnsetType = UNSET
    font_east_asian: str | UnsetType = UNSET
    font_complex: str | UnsetType = UNSET
    size_pt: float | UnsetType = UNSET
    bold: bool = False
    italic: bool = False
    underline: bool = False
    strike: bool = False
    baseline: Annotated[float, Meta(description="Percent raised (positive) or lowered: 30 is superscript.")] | UnsetType = UNSET
    script: Annotated[str, Meta(description="super or sub, when baseline is set.")] | UnsetType = UNSET
    color: Color | UnsetType = UNSET
    hyperlink: Annotated[str, Meta(description="The link's address, or the slide part it jumps to.")] | UnsetType = UNSET
    field: Annotated[str, Meta(description="A field's kind, such as slidenum: its text is what was last shown.")] | UnsetType = UNSET


class Paragraph(Reply, omit_defaults=True):
    api_name: ClassVar[str] = "PptxParagraph"
    text: str
    alignment: Annotated[str, Meta(description="left, center, right, justify or distributed.")]
    level: Annotated[int, Meta(description="Indent level, from 0.")]
    runs: list[Run]
    bullet: Bullet | UnsetType = UNSET
    line_spacing: Spacing | UnsetType = UNSET
    space_before: Spacing | UnsetType = UNSET
    space_after: Spacing | UnsetType = UNSET
    indent_left: Annotated[int, Meta(description="EMU.")] | UnsetType = UNSET


class TextFrame(Reply, omit_defaults=True):
    api_name: ClassVar[str] = "PptxTextFrame"
    anchor: Annotated[str, Meta(description="Vertical placement: top, middle or bottom.")]
    insets: Annotated[list[int], Meta(description="Left, top, right, bottom margins in EMU.")]
    wrap: bool
    vertical: Annotated[str, Meta(description="Text direction when not horizontal, such as vert270.")] | UnsetType = UNSET
    autofit: Annotated[str, Meta(description="normAutofit (shrink text), spAutoFit (grow shape) or noAutofit.")] | UnsetType = UNSET


class TableCell(Reply, omit_defaults=True):
    api_name: ClassVar[str] = "PptxTableCell"
    api_doc: ClassVar[str] = "Every cell of a row is here, empty ones and those covered by a merge included, so a cell's place is its column."
    text: str
    paragraphs: list[Paragraph]
    grid_span: Annotated[int, Meta(description="Columns it spans.")]
    row_span: Annotated[int, Meta(description="Rows it spans.")]
    merged: Annotated[bool, Meta(description="Covered by a neighbour's span.")] = False
    fill: Fill | UnsetType = UNSET


class TableRow(Reply):
    api_name: ClassVar[str] = "PptxTableRow"
    height: Annotated[int, Meta(description="EMU.")]
    cells: list[TableCell]


class Table(Reply, omit_defaults=True):
    api_name: ClassVar[str] = "PptxTable"
    column_widths: Annotated[list[int], Meta(description="EMU.")]
    rows: list[TableRow]
    style_id: Annotated[str, Meta(description="The table style's GUID.")] | UnsetType = UNSET
    flags: Annotated[list[str], Meta(description="Which of firstRow, firstCol, lastRow, lastCol, bandRow, bandCol the style applies.")] | UnsetType = UNSET


class Crop(Reply):
    api_name: ClassVar[str] = "PptxCrop"
    api_doc: ClassVar[str] = "Percent cut from each edge of the picture."
    left: float
    top: float
    right: float
    bottom: float


class ShapePath(Reply):
    api_name: ClassVar[str] = "PptxShapePath"
    api_doc: ClassVar[str] = "One part of a shape's outline, given separately when parts are drawn differently."
    d: Annotated[str, Meta(description="SVG path data, in px in the shape's own box.")]
    fill: Annotated[str, Meta(description="norm (the shape's fill), none (outline only), or lighten, lightenLess, darken, darkenLess: the fill made lighter or darker, as on a can's lid or a cube's sides.")]
    stroke: Annotated[bool, Meta(description="False when this part is filled but has no outline.")]


class TextRect(Reply):
    api_name: ClassVar[str] = "PptxTextRect"
    api_doc: ClassVar[str] = "Where a shape's text goes inside its box, in px from the box's top-left (before the text frame's insets)."
    left: float
    top: float
    right: float
    bottom: float


class Shape(Reply, omit_defaults=True):
    api_name: ClassVar[str] = "PptxShape"
    api_doc: ClassVar[str] = "One thing on a slide. Shapes are listed back to front (z-order)."
    id: int
    name: str
    kind: Annotated[str, Meta(description="text, picture, table, group, connector, chart or other.")]
    box: Box
    alt_text: str | UnsetType = UNSET
    placeholder: Annotated[str, Meta(description="Its placeholder type (title, body, ctrTitle, subTitle, dt, ftr, sldNum...), when it is one.")] | UnsetType = UNSET
    geometry: Annotated[str, Meta(description="Preset shape such as rect, roundRect, ellipse; or custom.")] | UnsetType = UNSET
    adjust: Annotated[dict[str, float], Meta(description="The shape's own adjust values (a:avLst), such as roundRect's adj (corner radius, 100000 = the shorter side) or a callout's adj1 and adj2 (its tail's tip). Presets not given here use their defaults; path_svg already applies both.")] | UnsetType = UNSET
    path_svg: Annotated[str, Meta(description="The exact outline as SVG path data, from the ECMA-376 preset definition or the shape's custom geometry with its adjust values. In px in the shape's own box: origin at the box's top-left, before rotation and flips, which apply about the box's centre.")] | UnsetType = UNSET
    paths: Annotated[list[ShapePath], Meta(description="path_svg split into its parts, given only when some part is unfilled, unstroked, or shaded lighter or darker (a can's lid, a cube's sides).")] | UnsetType = UNSET
    text_rect: TextRect | UnsetType = UNSET
    rotation: Annotated[float, Meta(description="Degrees clockwise.")] | UnsetType = UNSET
    flip_h: bool | UnsetType = UNSET
    flip_v: bool | UnsetType = UNSET
    fill: Fill | UnsetType = UNSET
    line: Line | UnsetType = UNSET
    text_frame: TextFrame | UnsetType = UNSET
    paragraphs: list[Paragraph] | UnsetType = UNSET
    table: Table | UnsetType = UNSET
    image_part: Annotated[str, Meta(description="A picture's part in the zip, such as ppt/media/image3.png: fetch it with sp_media.")] | UnsetType = UNSET
    image_url: Annotated[str, Meta(description="A linked (not embedded) picture's address.")] | UnsetType = UNSET
    content_type: str | UnsetType = UNSET
    size: Annotated[int, Meta(description="A picture's bytes.")] | UnsetType = UNSET
    hash: Annotated[str, Meta(description="The picture's crc32 and byte size, such as 1a2b3c4d-52114: equal hashes are the same picture.")] | UnsetType = UNSET
    crop: Crop | UnsetType = UNSET
    chart_part: str | UnsetType = UNSET
    graphic_type: Annotated[str, Meta(description="What another graphic frame holds, such as diagram (SmartArt).")] | UnsetType = UNSET
    children: Annotated[list[Shape], Meta(description="A group's shapes, positioned on the slide.")] | UnsetType = UNSET


class SlideSize(Reply):
    api_name: ClassVar[str] = "PptxSlideSize"
    width: Annotated[int, Meta(description="EMU.")]
    height: Annotated[int, Meta(description="EMU.")]
    width_px: Annotated[float, Meta(description="Always 1920: every _px value is on a slide this wide.")]
    height_px: float


class FontSet(Reply):
    api_name: ClassVar[str] = "PptxFontSet"
    latin: str
    ea: Annotated[str, Meta(description="East Asian.")]
    cs: Annotated[str, Meta(description="Complex script.")]


class ThemeFonts(Reply):
    api_name: ClassVar[str] = "PptxThemeFonts"
    major: Annotated[FontSet, Meta(description="Headings (+mj-...).")]
    minor: Annotated[FontSet, Meta(description="Body text (+mn-...).")]


class Theme(Reply):
    api_name: ClassVar[str] = "PptxTheme"
    fonts: ThemeFonts
    colors: Annotated[dict[str, str | None], Meta(description="The 12 scheme colors as #RRGGBB: dk1, lt1, dk2, lt2, accent1..accent6, hlink, folHlink.")]


class EmbeddedFont(Reply):
    api_name: ClassVar[str] = "PptxEmbeddedFont"
    typeface: str
    parts: Annotated[dict[str, str], Meta(description="regular, bold, italic, bold_italic: each one's part (ppt/fonts/font1.fntdata), for sp_media.")]


class Slide(Reply, omit_defaults=True):
    api_name: ClassVar[str] = "Slide"
    number: Annotated[int, Meta(description="With detail=text, the number in its part's name; with detail=layout or index, its place in the deck, from 1.")]
    id: Annotated[int, Meta(description="The slide's id from presentation.xml: it stays the same when slides are moved or renumbered (0 for a slide the deck does not list). Use it as slides=id:N.")]
    paragraphs: Annotated[list[str], Meta(description="The slide's text, one paragraph each, empty ones left out; a table gives one entry per cell, empty cells kept as \"\".")] | UnsetType = UNSET
    part: Annotated[str, Meta(description="Its part in the zip, such as ppt/slides/slide3.xml.")] | UnsetType = UNSET
    title: Annotated[str, Meta(description="With detail=index, the text of its title placeholder, or empty.")] | UnsetType = UNSET
    hash: Annotated[str, Meta(description="With detail=layout or index, 16 hex characters that change when the slide's XML, layout, master, theme, notes or any picture, chart or media it uses changes (from the zip's directory, so free). Keep it and compare next time to know which slides to read again.")] | UnsetType = UNSET
    layout: Annotated[str, Meta(description="Its slide layout's name.")] | UnsetType = UNSET
    hidden: bool | UnsetType = UNSET
    background: Fill | UnsetType = UNSET
    notes: Annotated[str, Meta(description="The speaker notes' text.")] | UnsetType = UNSET
    shapes: list[Shape] | UnsetType = UNSET


class ReadPptxReply(Reply, omit_defaults=True):
    name: str
    drive_id: str
    item_id: str
    account: str
    web_url: str
    size: Annotated[int, Meta(description="Bytes.")]
    modified: DateTime | None
    etag: str
    ctag: Annotated[str, Meta(description="Changes whenever the content changes: pass it back as if_none_match.")]
    unchanged: Annotated[bool, Meta(description="True when if_none_match was the current ctag; then no slides are read or sent.")] = False
    slides: list[Slide] | UnsetType = UNSET
    slide_size: SlideSize | UnsetType = UNSET
    theme: Annotated[Theme, Meta(description="The first slide master's theme.")] | UnsetType = UNSET
    theme_hash: Annotated[str, Meta(description="With detail=layout or index, 16 hex characters that change when the deck's look does: presentation.xml, its masters, themes and embedded fonts.")] | UnsetType = UNSET
    embedded_fonts: list[EmbeddedFont] | UnsetType = UNSET


@route(
    "GET /api/sp/pptx", summary="Read a presentation",
    tag=TAG, errors=(400, 404, 409, 429),
    description="The text on every slide of a .pptx, or with detail=layout everything needed to redraw it: slide "
    "size, theme fonts and colors, embedded fonts, and per slide its layout, background, notes and shapes in "
    "z-order with positions, fills, lines, text runs (fonts, sizes, colors, superscript), tables (every cell "
    "kept) and pictures. Read in place with HTTP range requests: only the XML parts are fetched, never media "
    "or the whole file. Every slide has a stable id; detail=index lists each slide's id, title and hash "
    "cheaply, and slides= limits text or layout to some slides.",
    mcp_note="Give target (a sharing link, any address, or this server's own /api/sp/pptx link works), or "
    "drive_id, item_id and account from sp_list_items. Keep ctag and pass it as if_none_match next time to "
    "learn in one call whether the deck changed. To follow a deck over time, call detail=index first and "
    "compare each slide's hash (and theme_hash) with the last time, then fetch only the changed slides with "
    "slides=id:256,id:257 (or deck places such as 3,4). Picture hashes tell unchanged pictures. Picture and "
    "font bytes: sp_media with the parts named here.",
    mcp="sp_read_pptx", read_only=True,
)
def read_pptx(request: Request, body: ReadPptx) -> ReadPptxReply:
    with sp_errors():
        only = parse_slides(body.slides) if body.slides.strip() and body.detail != "index" else None
        resolved = locate(request, body.target, body.drive_id, body.item_id, body.account)
        item = resolved.item
        if "folder" in item or not item.get("name", "").lower().endswith(PPTX_EXTENSIONS):
            raise SPFError(f"{item.get('name') or 'That'} is not a .pptx", "not_pptx")
        meta = dict(name=item["name"], drive_id=resolved.drive_id, item_id=item["id"], account=resolved.account,
                    web_url=item.get("webUrl", ""), **item_meta(item))
        if same_ctag(item, body.if_none_match):
            return ReadPptxReply(**meta, unchanged=True)
        try:
            if body.detail == "index":
                deck = deck_index(resolved.graph, resolved.drive_id, item["id"], item)
                return ReadPptxReply(
                    **meta, slides=[msgspec.convert(s, Slide) for s in deck["slides"]],
                    slide_size=msgspec.convert(deck["slide_size"], SlideSize), theme_hash=deck["theme_hash"])
            if body.detail == "layout":
                deck = deck_layout(resolved.graph, resolved.drive_id, item["id"], item, only)
                return ReadPptxReply(
                    **meta, slides=[msgspec.convert(s, Slide) for s in deck["slides"]],
                    slide_size=msgspec.convert(deck["slide_size"], SlideSize), theme=msgspec.convert(deck["theme"], Theme),
                    theme_hash=deck["theme_hash"],
                    embedded_fonts=[msgspec.convert(f, EmbeddedFont) for f in deck["embedded_fonts"]],
                )
            slides = [
                Slide(number=int(re.findall(r"\d+", name)[-1]), id=slide_id, paragraphs=paragraphs)
                for name, paragraphs, slide_id in slide_texts(resolved.graph, resolved.drive_id, item["id"], item, only)
            ]
        except (zipfile.BadZipFile, KeyError, ET.ParseError):
            raise SPFError(f"{item['name']} could not be read as a presentation", "not_pptx") from None
    return ReadPptxReply(**meta, slides=slides)


MEDIA_MAX_BYTES = 4 * 1024 * 1024
MEDIA_MAX_PARTS = 50


class Media(RequestType):
    target: FileTarget = ""
    drive_id: DriveID = ""
    item_id: ItemID = ""
    account: AccountName = ""
    parts: Annotated[str, QUERY, Meta(max_length=4000, description="Required. The parts to fetch, comma-separated, as sp_read_pptx with detail=layout or sp_read_docx names them: ppt/media/image3.png,ppt/fonts/font1.fntdata or word/media/image1.png (or xl/media/... in a workbook). At most 50, and 4 MB together.", extra={"error": "parts must be at most 4000 characters"})] = ""
    fonts: Annotated[Literal["raw", "ttf"], QUERY, Meta(description="raw (the default): font parts as stored, usually compressed Embedded OpenType that browsers cannot load. ttf: each font part unpacked to a plain TrueType font (font/ttf) a browser's @font-face or any OS can use.")] = "raw"  # type: ignore[assignment]


class MediaPart(Reply):
    api_name: ClassVar[str] = "MediaPart"
    part: str
    content_type: str
    size: Annotated[int, Meta(description="Bytes.")]
    data_base64: Annotated[str, Meta(description="The part's bytes, base64.")]
    decoded_from: Annotated[str, Meta(description="With fonts=ttf, what the part was before: eot, eot-mtx (compressed), odttf (obfuscated) or ttf (already plain).")] | UnsetType = UNSET
    decode_error: Annotated[str, Meta(description="With fonts=ttf, why this font part could not be unpacked; the part is then sent as stored.")] | UnsetType = UNSET


class MediaReply(Reply):
    name: str
    etag: str
    ctag: str
    total_bytes: int
    parts: list[MediaPart]


@route(
    "GET /api/sp/media", summary="Read pictures and fonts from a presentation or document",
    tag=TAG, errors=(400, 404, 409, 429),
    description="The bytes of some parts of a .pptx or .docx (pictures, embedded fonts; any zip entry of an "
    "Office file), base64 in the reply, read in place with HTTP range requests: only those zip entries are "
    "fetched. At most 4 MB together per call; more is refused, saying each part's size. With fonts=ttf, "
    "embedded fonts come back as plain TrueType.",
    mcp_note="Take the parts from sp_read_pptx with detail=layout (image_part, background image_part, "
    "embedded_fonts parts) or from sp_read_docx (images' part, embedded_fonts parts). Pass fonts=ttf for fonts "
    "a browser can load. For more than 4 MB, ask in several calls, or use sp_download_url and unzip the file "
    "yourself.",
    mcp="sp_media", read_only=True,
)
def media(request: Request, body: Media) -> MediaReply:
    wanted = list(dict.fromkeys(p.strip().lstrip("/") for p in body.parts.split(",") if p.strip()))
    if not wanted:
        raise Refused(400, "parts is required: such as ppt/media/image1.png or word/media/image1.png")
    if len(wanted) > MEDIA_MAX_PARTS:
        raise Refused(400, f"at most {MEDIA_MAX_PARTS} parts per call")
    with sp_errors():
        resolved = locate(request, body.target, body.drive_id, body.item_id, body.account)
        item = resolved.item
        file_only(item)
        try:
            found = read_parts(resolved.graph, resolved.drive_id, item["id"], wanted, MEDIA_MAX_BYTES, item)
            keys: dict[str, str] = {}
            if body.fonts == "ttf" and any(name.startswith("word/fonts/") for name, _ in found):
                keys = docx.read_font_keys(resolved.graph, resolved.drive_id, item["id"], item)
        except (zipfile.BadZipFile, KeyError, ET.ParseError):
            raise SPFError(f"{item['name']} could not be read as a zip (an Office file)", "not_zip") from None
    return MediaReply(
        name=item.get("name", ""), etag=item.get("eTag", ""), ctag=item.get("cTag", ""),
        total_bytes=sum(len(data) for _, data in found),
        parts=[media_part(name, data, body.fonts == "ttf", keys.get(name, "")) for name, data in found],
    )


FONT_PART = re.compile(r"(ppt|word)/fonts/[^/]+\.(fntdata|odttf|ttf|otf|eot)$", re.IGNORECASE)


def media_part(name: str, data: bytes, as_ttf: bool, font_key: str = "") -> MediaPart:
    """One part for the reply; with as_ttf, an embedded font is unpacked to plain TrueType.
    font_key: a Word font's fontKey GUID, which unscrambles it (a PowerPoint font's is in its name)."""
    content_type = mimetypes.guess_type(name)[0] or "application/octet-stream"
    extra: dict[str, str] = {}
    if as_ttf and FONT_PART.match(name):
        try:
            was = font_kind(data)
            data, content_type = eot.to_ttf(data, f"{font_key}.odttf" if font_key else name), "font/ttf"
            extra["decoded_from"] = was
        except (eot.FontError, struct.error, IndexError) as e:
            extra["decode_error"] = str(e) or type(e).__name__
    return MediaPart(part=name, content_type=content_type, size=len(data),
                     data_base64=base64.b64encode(data).decode(), **extra)


def font_kind(data: bytes) -> str:
    if data[:4] in eot.SFNT_SIGNATURES:
        return "ttf"
    if eot.is_eot(data):
        return "eot-mtx" if eot.eot_info(data)["compressed"] else "eot"
    return "odttf"
