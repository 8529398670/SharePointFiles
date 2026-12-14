"""Writing to SharePoint and OneDrive: a new file into a folder, or new content
for an existing file. Nothing here edits inside a file, renames, moves or
deletes.

These must all hold before a write goes out (app/models/sp_writes.py):
- sharepoint.write_enabled is on (and files.enabled, where the bytes come
  from); otherwise these routes answer 404, like any switched-off feature.
- An admin has turned writes on for everyone here (POST /api/admin/sp/writes,
  from a browser session).
- The caller turned on their own account's writes (POST
  /api/account/sp-writes, from a browser session): a key or an MCP client
  cannot turn writing on for itself. An admin may switch it off for anyone
  they may act on.
- The destination's drive is a remote an admin marked writable, from a browser
  session (POST /api/admin/sp/remotes/{name}/writable): a key cannot widen
  what keys may write to. The write goes through that remote's own account.
- The caller is a user or an admin: a viewer's writes stop at ViewOnly.

The bytes never come in this request. They are one of the caller's own files,
sent first through /api/files (files_start_upload over MCP), the same pieces
and limits as any upload, and read from there a piece at a time. Replacing
needs the etag the caller last saw, so content someone else changed since is
never overwritten; SharePoint keeps the replaced version in its history.

Every handler is a plain function, so it runs in a worker thread: the Graph
calls are blocking.
"""
from __future__ import annotations

from typing import Annotated, Literal

from msgspec import Meta
from starlette.requests import Request
from starlette.responses import Response

import app.sp  # noqa: F401  (first: puts the sharepointfiles package on the path)
from sharepointfiles import upload
from sharepointfiles.errors import SPFError

from app.apidocs import ADMIN, SESSION_ONLY, Reply, route
from app.apidocs import Request as RequestType
from app.core.config import Config
from app.core.logs import KIND_ADMIN
from app.core.security import Guard, actor_from
from app.models import files as file_models
from app.models import sp_remotes, sp_writes, users
from app.routes.admin import UserIDPath
from app.routes.helpers import Refused, act_on_refusals, get_config, get_store, not_found, refuse_key_born
from app.routes.logs import audit
from app.routes.sharepoint import TAG, TARGET_HELP, ItemRow, own_hosts
from app.routes.sp_helpers import caller_id, get_sharepoint, sp_errors
from app.sp import targets
from app.sp.service import SharePoint

NO_SUCH_FILE = "no such file: send the bytes with files_start_upload (POST /api/files) first, and pass its id"


def sp_write_on(cfg: Config) -> bool:
    return cfg.sharepoint.write_enabled and cfg.files.enabled


class RequireSpWrite(Guard):
    """Makes the write routes answer 404 while sharepoint.write_enabled (or
    files.enabled) is off. Per request: both can be switched while the server
    runs."""

    statuses = (404,)

    def refuse(self, request: Request) -> Response | None:
        return None if sp_write_on(get_config(request)) else not_found("not found")


FileID = Annotated[str, Meta(min_length=1, max_length=100, description="Required. One of your own finished files on this server, from files_start_upload / files_finish_upload (POST /api/files): its bytes are what is written.", extra={"error": "file_id is required"})]
WriteAccount = Annotated[str, Meta(max_length=40, description="The Microsoft account to find the destination with. The write itself always goes through the writable remote's own account.", extra={"error": "account must be at most 40 characters"})]
DriveID = Annotated[str, Meta(max_length=200, description="With item_id, instead of a target: from sp_list_items or sp_get_item.", extra={"error": "drive_id must be at most 200 characters"})]
ItemID = Annotated[str, Meta(max_length=200, extra={"error": "item_id must be at most 200 characters"})]


class UploadFile(RequestType):
    file_id: FileID
    folder: Annotated[str, Meta(max_length=4000, description="The folder to put it in. " + TARGET_HELP + " Or leave it out and give drive_id and item_id of the folder.", extra={"error": "folder must be at most 4000 characters"})] = ""
    drive_id: DriveID = ""
    item_id: ItemID = ""
    name: Annotated[str, Meta(max_length=255, description="The new file's name. Default: the uploaded file's own name.", extra={"error": "name must be at most 255 characters"})] = ""
    conflict: Annotated[Literal["fail", "rename"], Meta(description="When the name is taken: fail (409, the default), or rename (SharePoint picks \"name 1.ext\"). To overwrite a file, use sp_replace with its etag.", extra={"error": "conflict must be fail or rename"})] = "fail"
    account: WriteAccount = ""


class ReplaceFile(RequestType):
    file_id: FileID
    if_match: Annotated[str, Meta(min_length=1, max_length=400, description="Required. The etag (or ctag) of the version being replaced, from sp_get_item or sp_list_items. If the file changed since, nothing is written and the answer is 409.", extra={"error": "if_match is required: the file's etag from sp_get_item"})]
    target: Annotated[str, Meta(max_length=4000, description="The file to replace. " + TARGET_HELP + " Or leave it out and give drive_id and item_id.", extra={"error": "target must be at most 4000 characters"})] = ""
    drive_id: DriveID = ""
    item_id: ItemID = ""
    account: WriteAccount = ""


GLOBAL_OFF = ("writing to SharePoint is switched off for everyone here: an admin turns it on at the top of "
              "the Remotes screen")
USER_OFF = ("your account is read-only for SharePoint: turn on Allow writes on your Account screen, from a "
            "browser (an API key or MCP client cannot turn it on)")


def check_writer(request: Request) -> None:
    """403 unless writes are on for everyone and for the calling account."""
    if not sp_writes.global_on(get_store(request)):
        raise Refused(403, GLOBAL_OFF)
    # The account as stored now, not as the request began: a switch flipped a
    # moment ago counts.
    user = users.get_user(get_store(request), actor_from(request).user.id)
    if user is None or not user.sp_writes:
        raise Refused(403, USER_OFF)


def own_file(request: Request, file_id: str) -> file_models.File:
    """The caller's own finished file, or 404 that does not say whether the id exists."""
    file = file_models.get_file(get_store(request), file_id)
    if file is None or file.deleted or file.user_id != actor_from(request).user.id:
        raise Refused(404, NO_SUCH_FILE)
    if file.state != file_models.READY:
        raise Refused(409, "that file has not finished uploading: call files_finish_upload first")
    return file


def destination(request: Request, target: str, drive_id: str, item_id: str, account: str, what: str) -> targets.Resolved:
    sp = get_sharepoint(request)
    if target.strip():
        return targets.resolve(sp, caller_id(request), target, account, own_hosts(request))
    if not (drive_id and item_id):
        raise Refused(400, f"give {what}, or drive_id and item_id")
    return targets.by_ids(sp, drive_id, item_id, account)


def writable_remote(request: Request, resolved: targets.Resolved) -> sp_remotes.Remote:
    remote = sp_remotes.writable_for(get_store(request), caller_id(request), resolved.drive_id)
    if remote is None:
        raise Refused(403, "that drive is read-only for you: only one of your own remotes that an admin "
                           "has marked writable (on the Remotes screen) takes writes")
    return remote


def forget_listings(sp: SharePoint, drive_id: str) -> None:
    """Drop cached recursive listings of the drive just written to."""
    with sp.walks_lock:
        for key in [key for key in sp.walks if key[1] == drive_id]:
            del sp.walks[key]


def send(request: Request, file: file_models.File, write) -> dict:
    """write(chunks, size) with the file's plain bytes, read a piece at a time."""
    try:
        reader = file_models.FileReader(get_store(request), file)
    except file_models.FileMissingError:
        raise Refused(409, "that file's bytes are missing on this server: upload it again") from None
    try:
        return write(iter(reader), file.size)
    finally:
        reader.close()


def item_reply(remote: sp_remotes.Remote, item: dict, drive_id: str) -> ItemRow:
    return ItemRow(**targets.row(remote.account, item, targets.item_path(item), drive_id))


@route(
    "POST /api/sp/upload", summary="Upload a new file",
    tag=TAG, feature="sp_write", errors=(403, 404, 409, 429),
    description="Put one of your files on this server into a SharePoint or OneDrive folder as a new file. Only "
    "into a remote an admin has marked writable, and only while sharepoint.write_enabled is on. A name already "
    "taken is a 409 unless conflict is rename; this never overwrites.",
    mcp_note="Send the bytes first: files_start_upload, its pieces, files_finish_upload; then pass that id as "
    "file_id. Needs writes on for everyone (an admin) and for your own account (Allow writes on your Account "
    "screen, in a browser); a 403 says which is off. The reply is the new item: keep its etag to replace it later with sp_replace.",
    mcp="sp_upload", enabled=sp_write_on,
)
def upload_file(request: Request, body: UploadFile) -> ItemRow:
    check_writer(request)
    file = own_file(request, body.file_id)
    name = body.name.strip() or file.name
    sp = get_sharepoint(request)
    with sp_errors():
        upload.check_name(name)
        folder = destination(request, body.folder, body.drive_id, body.item_id, body.account, "folder")
        if "folder" not in folder.item and folder.item.get("root") is None:
            raise Refused(400, "folder names a file, not a folder: to change a file's content, use sp_replace")
        remote = writable_remote(request, folder)
        graph = sp.write_graph(remote.account)
        drive_id = folder.drive_id
        item = send(request, file, lambda chunks, size: upload.create(
            graph, drive_id, folder.item["id"], name, chunks, size, body.conflict))
    forget_listings(sp, drive_id)
    reply = item_reply(remote, item, drive_id)
    audit(request, KIND_ADMIN, "SharePoint file uploaded", {
        "remote": remote.name, "path": reply.path, "item_id": reply.item_id, "size": reply.size, "file_id": file.id,
    })
    return reply


@route(
    "POST /api/sp/replace", summary="Replace a file's content",
    tag=TAG, feature="sp_write", errors=(403, 404, 409, 429),
    description="Write one of your files on this server over an existing SharePoint or OneDrive file, keeping its "
    "name, address and sharing. if_match must be the etag of the version being replaced: if the file changed "
    "since, nothing is written and the answer is 409. SharePoint keeps the old version in the file's version "
    "history. Only in a remote an admin has marked writable, and only while sharepoint.write_enabled is on.",
    mcp_note="Read the etag with sp_get_item right before, and send the bytes first: files_start_upload, its "
    "pieces, files_finish_upload. Needs writes on for everyone and for your own account, like sp_upload. On a 409 for a changed file, read it again before deciding to replace it.",
    mcp="sp_replace", destructive=True, enabled=sp_write_on,
)
def replace_file(request: Request, body: ReplaceFile) -> ItemRow:
    check_writer(request)
    file = own_file(request, body.file_id)
    sp = get_sharepoint(request)
    with sp_errors():
        found = destination(request, body.target, body.drive_id, body.item_id, body.account, "target")
        if "folder" in found.item or found.item.get("root") is not None:
            raise Refused(400, "target is a folder: to add a file to it, use sp_upload")
        remote = writable_remote(request, found)
        graph = sp.write_graph(remote.account)
        drive_id, name = found.drive_id, found.item.get("name", "the file")
        item = send(request, file, lambda chunks, size: upload.replace(
            graph, drive_id, found.item["id"], chunks, size, if_match=body.if_match, what=name))
    forget_listings(sp, drive_id)
    reply = item_reply(remote, item, drive_id)
    audit(request, KIND_ADMIN, "SharePoint file replaced", {
        "remote": remote.name, "path": reply.path, "item_id": reply.item_id, "size": reply.size, "file_id": file.id,
    })
    return reply


# --- the switches ----------------------------------------------------------------


class SetWrites(RequestType):
    on: Annotated[bool, Meta(description="true: writes on. false: read-only.", extra={"error": "on must be true or false"})]


class MyWritesReply(Reply):
    sp_writes: Annotated[bool, Meta(description="Whether your account may write to SharePoint now.")]


@route(
    "POST /api/account/sp-writes", summary="Let your account write to SharePoint",
    tag="Account", access=SESSION_ONLY, feature="sp_write",
    description="Turn your own account's SharePoint writes on or off. Off by default: while it is off, sp_upload "
    "and sp_replace refuse you, from the browser, an API key or MCP alike. Only from a browser session, so "
    "nothing holding one of your keys can turn it on.",
)
def set_my_writes(request: Request, body: SetWrites) -> MyWritesReply:
    refuse_key_born(request)
    user_id = actor_from(request).user.id
    if not sp_writes.set_user(get_store(request), user_id, body.on, user_id):
        raise Refused.internal("sp writes: the signed-in account has no record")
    audit(request, KIND_ADMIN, "own SharePoint writes turned on" if body.on else "own SharePoint writes turned off")
    return MyWritesReply(sp_writes=body.on)


class GlobalWritesReply(Reply):
    on: Annotated[bool, Meta(description="Whether SharePoint writes are on for everyone here.")]


@route(
    "POST /api/admin/sp/writes", summary="Turn SharePoint writes on or off for everyone",
    tag=TAG, role=ADMIN, access=SESSION_ONLY, feature="sp_write",
    description="The admins' switch for every account: while it is off, no one may write, whatever their own "
    "switch says. Off by default. sharepoint.write_enabled in config.yaml stays the ceiling: while that is off, "
    "this answers 404.",
)
def set_global_writes(request: Request, body: SetWrites) -> GlobalWritesReply:
    refuse_key_born(request)
    sp_writes.set_global(get_store(request), body.on, actor_from(request).user.id)
    audit(request, KIND_ADMIN, "SharePoint writes turned on for everyone" if body.on else
          "SharePoint writes turned off for everyone")
    return GlobalWritesReply(on=body.on)


class UserWritesOffReply(Reply):
    ok: bool


@route(
    "POST /api/admin/users/{user_id}/sp-writes-off", summary="Switch off someone's SharePoint writes",
    tag="Admin", role=ADMIN, errors=(404,), feature="sp_write",
    mcp_http="An admin's switch over another account, kept out of MCP: a client acts on its own account's files, not on who else may write.",
    description="Make an account read-only for SharePoint. Only its owner turns it back on, from their own "
    "Account screen. Only the owner does this to another admin.",
)
def user_writes_off(request: Request, body: UserIDPath) -> UserWritesOffReply:
    store, self_id = get_store(request), actor_from(request).user.id
    if users.get_user(store, body.user_id) is None:
        raise Refused(404, "no such user")
    with act_on_refusals("switch off the SharePoint writes of"):
        users.may_act_on(store, self_id, body.user_id)
    if not sp_writes.set_user(store, body.user_id, False, self_id):
        raise Refused(404, "no such user")
    audit(request, KIND_ADMIN, "user's SharePoint writes turned off", {"user_id": body.user_id})
    return UserWritesOffReply(ok=True)
