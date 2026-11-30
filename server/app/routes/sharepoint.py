"""Reading SharePoint and OneDrive: the accounts and remotes this server holds,
listing files, and the text of .pptx slides. Anyone signed in may read, by a
browser or an API key, viewers included; managing accounts and remotes is
app/routes/sp_admin.py.

Every handler is a plain function, so it runs in a worker thread: the Graph
calls and the token refreshes behind them are blocking.
"""
from __future__ import annotations

import re
import zipfile
from typing import Annotated, ClassVar

from msgspec import Meta
import app.sp  # noqa: F401  (first: puts the sharepointfiles package on the path)
from sharepointfiles.errors import SPFError
from sharepointfiles.pptx import slide_texts
from starlette.requests import Request

from app.apidocs import QUERY, Reply, route
from app.apidocs import Request as RequestType
from app.models import ms_accounts, sp_remotes
from app.routes.helpers import DateTime, Page, Paged, Refused, cut_page, get_store
from app.routes.sp_helpers import get_sharepoint, sp_errors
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
    api_doc: ClassVar[str] = "A named drive: one SharePoint library or one OneDrive."
    name: str
    account: Annotated[str, Meta(description="The Microsoft account it reads through.")]
    drive_type: Annotated[str, Meta(description="documentLibrary, business or personal.")]
    drive_id: str
    drive_name: str
    web_url: str
    source: str


class ListRemotesReply(Paged):
    remotes: list[RemoteRow]


def remote_row(r: sp_remotes.Remote) -> RemoteRow:
    return RemoteRow(name=r.name, account=r.account, drive_type=r.drive_type, drive_id=r.drive_id,
                     drive_name=r.drive_name, web_url=r.web_url, source=r.source)


@route(
    "GET /api/sp/remotes", summary="List remotes",
    tag=TAG,
    description="The named drives (SharePoint libraries and OneDrives), a page at a time.",
    mcp_note="Use a name as target in sp_list_items, or name:path/in/it for something inside it.",
    mcp="sp_list_remotes", read_only=True,
)
def list_remotes(request: Request, body: Page) -> ListRemotesReply:
    page = cut_page([remote_row(r) for r in sp_remotes.list_remotes(get_store(request))], body)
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
        resolved = targets.resolve(sp, require_target(body.target), body.account)
        rows, truncated = targets.listing(sp, resolved, body.recursive, extensions(body.ext), body.files_only)
    page = cut_page([ItemRow(**r) for r in rows], body)
    here = ItemRow(**targets.row(resolved.account, resolved.item, resolved.path, resolved.drive_id))
    return ListItemsReply(items=page.pop("rows"), target=here, truncated=truncated, **page)


class GetItem(RequestType):
    target: Target = ""
    account: AccountName = ""


@route(
    "GET /api/sp/item", summary="Look up a file or folder",
    tag=TAG, errors=(404, 409, 429),
    description="One file or folder: where it is, its ids, size and when it changed. Turns a sharing link into "
    "the item it points at.",
    mcp="sp_get_item", read_only=True,
)
def get_item(request: Request, body: GetItem) -> ItemRow:
    sp = get_sharepoint(request)
    with sp_errors():
        resolved = targets.resolve(sp, require_target(body.target), body.account)
    return ItemRow(**targets.row(resolved.account, resolved.item, resolved.path, resolved.drive_id))


class ReadPptx(RequestType):
    target: Annotated[str, QUERY, Meta(max_length=4000, description=TARGET_HELP + " Or leave it out and give drive_id and item_id.", extra={"error": "target must be at most 4000 characters"})] = ""
    drive_id: Annotated[str, QUERY, Meta(max_length=200, description="With item_id, instead of target: from sp_list_items.", extra={"error": "drive_id must be at most 200 characters"})] = ""
    item_id: Annotated[str, QUERY, Meta(max_length=200, extra={"error": "item_id must be at most 200 characters"})] = ""
    account: AccountName = ""


class Slide(Reply):
    api_name: ClassVar[str] = "Slide"
    number: int
    paragraphs: Annotated[list[str], Meta(description="The slide's text, one paragraph each, empty ones left out.")]


class ReadPptxReply(Reply):
    name: str
    drive_id: str
    item_id: str
    account: str
    web_url: str
    slides: list[Slide]


@route(
    "GET /api/sp/pptx", summary="Read a presentation's slide text",
    tag=TAG, errors=(400, 404, 409, 429),
    description="The text on every slide of a .pptx, read in place with HTTP range requests: only the slides' "
    "XML is fetched, never the whole file.",
    mcp_note="Give target (a sharing link or any address works), or drive_id, item_id and account from "
    "sp_list_items.",
    mcp="sp_read_pptx", read_only=True,
)
def read_pptx(request: Request, body: ReadPptx) -> ReadPptxReply:
    sp = get_sharepoint(request)
    if not body.target and not (body.drive_id and body.item_id):
        raise Refused(400, "give target, or drive_id and item_id")
    with sp_errors():
        if body.target:
            resolved = targets.resolve(sp, body.target, body.account)
            graph, account, item = resolved.graph, resolved.account, resolved.item
            drive_id = resolved.drive_id
        else:
            account = sp.account_name(body.account)
            graph = sp.graph(account)
            drive_id = body.drive_id
            item = graph.get(f"/drives/{drive_id}/items/{body.item_id}?$select=id,name,webUrl,file,folder")
        if "folder" in item or not item.get("name", "").lower().endswith(PPTX_EXTENSIONS):
            raise SPFError(f"{item.get('name') or 'That'} is not a .pptx", "not_pptx")
        try:
            slides = [
                Slide(number=int(re.findall(r"\d+", name)[-1]), paragraphs=paragraphs)
                for name, paragraphs in slide_texts(graph, drive_id, item["id"])
            ]
        except zipfile.BadZipFile:
            raise SPFError(f"{item['name']} could not be read as a presentation", "not_pptx") from None
    return ReadPptxReply(name=item["name"], drive_id=drive_id, item_id=item["id"], account=account,
                         web_url=item.get("webUrl", ""), slides=slides)
