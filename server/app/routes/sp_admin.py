"""Managing the Microsoft accounts everyone reads through, and each person's
remotes. Admins only. A remote route's user_id says whose remote it is;
without one it is the admin's own.

Remotes, the default account, deleting and checking accounts take API keys
and have MCP tools. What puts a Microsoft sign-in onto the server -- importing
a sharepointfiles config.yaml, signing in here, setting the app's client
secret -- needs an admin's own browser session (SESSION_ONLY): a key that
could do it could swap the account everyone reads through for another.
"""
from __future__ import annotations

from typing import Annotated, Literal

from msgspec import Meta
import app.sp  # noqa: F401  (first: puts the sharepointfiles package on the path)
from sharepointfiles.errors import SPFError
from sharepointfiles.auth import redirect_uri
from starlette.requests import Request

from app.apidocs import ADMIN, PATH, SESSION_ONLY, Reply, route
from app.apidocs import NoInput
from app.apidocs import Request as RequestType
from app.core.logs import KIND_ADMIN
from app.core.security import actor_from
from app.models import ms_accounts, ms_app, sp_remotes, sp_writes, users
from app.models import webhooks
from app.routes.helpers import Refused, get_store, refuse_key_born
from app.routes.logs import audit, webhook_actor
from app.routes.sharepoint import TAG, RemoteRow, remote_row
from app.routes.sp_helpers import get_sharepoint, remote_owner, sp_errors
from app.sp import importer, signin

AccountPath = Annotated[str, PATH, Meta(min_length=1, max_length=40, description="The Microsoft account's name.", extra={"error": "no such Microsoft account"})]
RemotePath = Annotated[str, PATH, Meta(min_length=1, max_length=60, description="The remote's name.", extra={"error": "no such remote"})]


RemoteOwner = Annotated[int, Meta(ge=0, description="Whose remote: an account's id. Default: your own.", extra={"error": "invalid user id"})]


class OkReply(Reply):
    ok: bool


def actor_id(request: Request) -> int:
    return actor_from(request).user.id


# --- remotes -------------------------------------------------------------------


class AddRemote(RequestType):
    name: Annotated[str, Meta(min_length=1, max_length=60, pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]*$", description="The remote's name: letters, digits, dots, dashes and underscores. Not me.", extra={"error": sp_remotes.NAME_RULE})]
    kind: Annotated[Literal["me", "drive", "site"], Meta(description="me: the account's own OneDrive. drive: any drive by drive_id. site: a library on a SharePoint site (host, site, library).", extra={"error": "kind must be me, drive or site"})]
    account: Annotated[str, Meta(max_length=40, description="The Microsoft account it reads through. Default: the default account.")] = ""
    drive_id: Annotated[str, Meta(max_length=200, description="For kind drive.")] = ""
    host: Annotated[str, Meta(max_length=253, description="For kind site: contoso.sharepoint.com.")] = ""
    site: Annotated[str, Meta(max_length=400, description="For kind site: sites/MyLab.")] = ""
    library: Annotated[str, Meta(max_length=200, description="For kind site: the library's name, when the site has several.")] = ""
    user_id: RemoteOwner = 0


class AddRemoteReply(Reply):
    remote: RemoteRow
    created: Annotated[bool, Meta(description="false when it replaced a remote of the same name.")]


@route(
    "POST /api/admin/sp/remotes", summary="Add a remote",
    tag=TAG, role=ADMIN, errors=(404, 409, 429),
    description="Name a drive so one person (user_id, default you) can read it as a target: an account's "
    "OneDrive, any drive by id, or a library on a SharePoint site. Only that person sees and uses it. Their "
    "remote of the same name is replaced.",
    mcp_note="With kind site and no library on a site with several, the answer lists them; call again with one. "
    "sp_list_libraries shows them too.",
    mcp="sp_add_remote",
)
def add_remote(request: Request, body: AddRemote) -> AddRemoteReply:
    if not sp_remotes.valid_name(body.name):
        raise Refused(400, sp_remotes.NAME_RULE)
    owner = remote_owner(request, body.user_id)
    sp = get_sharepoint(request)
    with sp_errors():
        account = sp.account_name(body.account)
        graph = sp.graph(account)
        if body.kind == "me":
            drive, source = graph.get("/me/drive"), "me"
        elif body.kind == "drive":
            if not body.drive_id:
                raise SPFError("kind drive needs drive_id", "bad_target")
            drive, source = graph.get(f"/drives/{body.drive_id}"), f"drive {body.drive_id}"
        else:
            if not body.host or not body.site:
                raise SPFError("kind site needs host and site", "bad_target")
            drive = graph.pick_library(body.host, body.site, body.library or None)
            source = " ".join(part for part in (body.host, body.site, body.library) if part)
        created = sp_remotes.save_remote(get_store(request), owner, body.name, account, drive, source, actor_id(request))
    remote = sp_remotes.get_remote(get_store(request), owner, body.name)
    audit(request, KIND_ADMIN, "remote added" if created else "remote replaced", {"remote": body.name, "user_id": owner, "account": account})
    return AddRemoteReply(remote=remote_row(remote), created=created)


class RemoteNamePath(RequestType):
    name: RemotePath


class RemoteRef(RemoteNamePath):
    user_id: RemoteOwner = 0


@route(
    "POST /api/admin/sp/remotes/{name}/delete", summary="Delete a remote",
    bulk=True,
    tag=TAG, role=ADMIN, errors=(404,),
    description="Stop naming a drive. Nothing on the drive changes. It can be put back for ten minutes.",
    mcp="sp_delete_remote", destructive=True,
)
def delete_remote(request: Request, body: RemoteRef) -> OkReply:
    owner = remote_owner(request, body.user_id)
    if not sp_remotes.delete_remote(get_store(request), owner, body.name, actor_id(request)):
        raise Refused(404, "no such remote")
    audit(request, KIND_ADMIN, "remote deleted", {"remote": body.name, "user_id": owner})
    return OkReply(ok=True)


@route(
    "POST /api/admin/sp/remotes/{name}/restore", summary="Put a deleted remote back",
    bulk=True,
    tag=TAG, role=ADMIN, errors=(403, 404, 409),
    description="Undo deleting a remote, within ten minutes of it.",
    mcp="sp_restore_remote",
)
def restore_remote(request: Request, body: RemoteRef) -> OkReply:
    owner = remote_owner(request, body.user_id)
    store = get_store(request)
    with sp_errors():
        if not sp_remotes.restore_remote(store, owner, body.name, actor_id(request), users.get_owner_id(store)):
            raise Refused(404, "no such remote")
    audit(request, KIND_ADMIN, "remote restored", {"remote": body.name, "user_id": owner})
    return OkReply(ok=True)


class SetWritable(RemoteNamePath):
    writable: Annotated[bool, Meta(description="true: the remote takes uploads while sharepoint.write_enabled is on. false: read-only again.")]
    user_id: RemoteOwner = 0


@route(
    "POST /api/admin/sp/remotes/{name}/writable", summary="Make a remote writable or read-only",
    tag=TAG, role=ADMIN, access=SESSION_ONLY, errors=(404,),
    description="Let users and admins upload into the remote's drive and replace files there (POST /api/sp/upload "
    "and /api/sp/replace, while sharepoint.write_enabled is on), or stop them. Only from an admin's own browser "
    "session: a key that could do it could widen what every key may write to. Adding the remote again makes it "
    "read-only.",
)
def set_writable(request: Request, body: SetWritable) -> RemoteRow:
    refuse_key_born(request)
    owner = remote_owner(request, body.user_id)
    store = get_store(request)
    if not sp_remotes.set_writable(store, owner, body.name, body.writable, actor_id(request)):
        raise Refused(404, "no such remote")
    audit(request, KIND_ADMIN, "remote made writable" if body.writable else "remote made read-only", {"remote": body.name, "user_id": owner})
    return remote_row(sp_remotes.get_remote(store, owner, body.name))


# --- accounts ------------------------------------------------------------------


class AccountNamePath(RequestType):
    name: AccountPath


@route(
    "POST /api/admin/sp/accounts/{name}/default", summary="Make a Microsoft account the default",
    tag=TAG, role=ADMIN, errors=(404,),
    description="The account used when a call names none and nothing else decides: me, a site's libraries, a "
    "new remote.",
    mcp="sp_set_default_account",
)
def set_default_account(request: Request, body: AccountNamePath) -> OkReply:
    if not ms_accounts.set_default(get_store(request), body.name):
        raise Refused(404, "no such Microsoft account")
    audit(request, KIND_ADMIN, "default Microsoft account set", {"account": body.name})
    return OkReply(ok=True)


@route(
    "POST /api/admin/sp/accounts/{name}/delete", summary="Delete a Microsoft account",
    bulk=True,
    tag=TAG, role=ADMIN, errors=(404, 409),
    description="Forget an account and its sign-in. Refused while a remote reads through it. It can be put back "
    "for ten minutes, after which its token is gone for good.",
    mcp="sp_delete_account", destructive=True,
)
def delete_account(request: Request, body: AccountNamePath) -> OkReply:
    sp = get_sharepoint(request)
    with sp_errors():
        if not ms_accounts.delete_account(get_store(request), body.name, actor_id(request)):
            raise Refused(404, "no such Microsoft account")
    sp.forget(body.name)
    audit(request, KIND_ADMIN, "Microsoft account deleted", {"account": body.name})
    return OkReply(ok=True)


@route(
    "POST /api/admin/sp/accounts/{name}/restore", summary="Put a deleted Microsoft account back",
    bulk=True,
    tag=TAG, role=ADMIN, errors=(403, 404, 409),
    description="Undo deleting a Microsoft account, within ten minutes of it.",
    mcp="sp_restore_account",
)
def restore_account(request: Request, body: AccountNamePath) -> OkReply:
    store = get_store(request)
    with sp_errors():
        if not ms_accounts.restore_account(store, body.name, actor_id(request), users.get_owner_id(store)):
            raise Refused(404, "no such Microsoft account")
    audit(request, KIND_ADMIN, "Microsoft account restored", {"account": body.name})
    return OkReply(ok=True)


class CheckAccountReply(Reply):
    ok: bool
    username: str


@route(
    "POST /api/admin/sp/accounts/{name}/check", summary="Check a Microsoft account's sign-in",
    tag=TAG, role=ADMIN, errors=(404, 409),
    description="Refresh the account's sign-in now. 409 says it no longer works and why.",
    mcp="sp_check_account",
)
def check_account(request: Request, body: AccountNamePath) -> CheckAccountReply:
    sp = get_sharepoint(request)
    with sp_errors():
        sp.access_token(body.name, force=True)
    account = ms_accounts.get_account(get_store(request), body.name)
    return CheckAccountReply(ok=True, username=account.username if account else "")


class AppStatusReply(Reply):
    client_id: str
    tenant: str
    scopes: str
    redirect_uri: str
    has_client_secret: Annotated[bool, Meta(description="Whether the client secret is set. It is never shown.")]
    write_enabled: Annotated[bool, Meta(description="sharepoint.write_enabled: whether writable remotes take uploads.")]
    write_scopes: Annotated[str, Meta(description="The scopes asked for when writing, and by a sign-in while writing is on.")]
    writes_on: Annotated[bool, Meta(description="The admins' switch for everyone (POST /api/admin/sp/writes). Writes need it and write_enabled both.")]


@route(
    "GET /api/admin/sp/app", summary="The Microsoft app",
    tag=TAG, role=ADMIN,
    description="The Microsoft app accounts sign in through: its id, tenant and scopes (sharepoint in "
    "config.yaml), and whether its client secret is set.",
    mcp="sp_app_status", read_only=True,
)
def app_status(request: Request, body: NoInput) -> AppStatusReply:
    cfg = get_sharepoint(request).settings.get().sharepoint
    return AppStatusReply(client_id=cfg.client_id, tenant=cfg.tenant, scopes=cfg.scopes,
                          redirect_uri=redirect_uri(cfg.redirect_port), has_client_secret=ms_app.has_secret(get_store(request)),
                          write_enabled=cfg.write_enabled, write_scopes=cfg.write_scopes,
                          writes_on=sp_writes.global_on(get_store(request)))


# --- putting sign-ins on the server (browser session only) ---------------------


class SetClientSecret(RequestType):
    client_secret: Annotated[str, Meta(min_length=1, max_length=ms_app.SECRET_MAX, description="For rclone's app: the output of rclone reveal on rclone's hidden secret.", extra={"error": "client_secret must be 1-512 characters"})]


@route(
    "POST /api/admin/sp/client-secret", summary="Set the Microsoft app's client secret",
    tag=TAG, role=ADMIN, access=SESSION_ONLY,
)
def set_client_secret(request: Request, body: SetClientSecret) -> OkReply:
    refuse_key_born(request)
    ms_app.set_secret(get_store(request), body.client_secret, actor_id(request))
    sp = get_sharepoint(request)
    with sp._guard:
        sp._tokens.clear()
    audit(request, KIND_ADMIN, "Microsoft client secret set")
    return OkReply(ok=True)


class ImportConfig(RequestType):
    text: Annotated[str, Meta(min_length=1, max_length=importer.TEXT_MAX, description="A sharepointfiles config/config.yaml, as text.", extra={"error": "text must be a config.yaml of at most 1 MB"})]
    replace_remotes: Annotated[bool, Meta(description="Replace a remote of the same name that reads another drive. Default: keep it.")] = False
    user_id: RemoteOwner = 0


class ImportedAccount(Reply):
    name: str
    username: str
    status: Literal["added", "updated", "skipped", "failed"]
    detail: str


class ImportedRemote(Reply):
    name: str
    account: str
    status: Literal["added", "updated", "skipped"]
    detail: str


class ImportReply(Reply):
    accounts: list[ImportedAccount]
    remotes: list[ImportedRemote]
    client_secret: Annotated[Literal["set", "kept", "missing"], Meta(description="set: taken from the config. kept: the server already had one.")]


@route(
    "POST /api/admin/sp/import", summary="Import a sharepointfiles config.yaml",
    tag=TAG, role=ADMIN, access=SESSION_ONLY, errors=(404, 409),
    description="Bring the accounts and remotes of a sharepointfiles CLI config.yaml over. Each account's "
    "sign-in is checked first, with this server's read-only scopes; only ones that work are saved. The remotes "
    "become user_id's own (default yours).",
)
def import_config(request: Request, body: ImportConfig) -> ImportReply:
    refuse_key_born(request)
    owner = remote_owner(request, body.user_id)
    sp = get_sharepoint(request)
    with sp_errors():
        result = importer.run(sp, body.text, actor_id(request), body.replace_remotes, owner)
    added = [a["name"] for a in result["accounts"] if a["status"] in ("added", "updated")]
    audit(request, KIND_ADMIN, "sharepointfiles config imported", {
        "accounts": added, "remotes": [r["name"] for r in result["remotes"] if r["status"] != "skipped"], "user_id": owner,
    })
    for name in added:
        request.app.state.webhooks.emit(get_store(request), webhooks.EVENT_MS_ACCOUNT_ADDED, {"account": name, "source": "import"}, actor=webhook_actor(request))
    return ImportReply(
        accounts=[ImportedAccount(**a) for a in result["accounts"]],
        remotes=[ImportedRemote(**r) for r in result["remotes"]],
        client_secret=result["client_secret"],
    )


class StartSignIn(RequestType):
    account: Annotated[str, Meta(min_length=1, max_length=40, pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]*$", description="The name to save it as. An existing name takes a new sign-in, as the same Microsoft user only.", extra={"error": ms_accounts.NAME_RULE})]


class StartSignInReply(Reply):
    authorize_url: Annotated[str, Meta(description="Open this, and sign in with Microsoft.")]
    redirect_uri: Annotated[str, Meta(description="Where Microsoft sends the browser afterwards. That page does not load: copy its address.")]
    expires_in_seconds: int


@route(
    "POST /api/admin/sp/signin/start", summary="Start a Microsoft sign-in",
    tag=TAG, role=ADMIN, access=SESSION_ONLY, errors=(409,),
    description="Sign a Microsoft account in on the server. Open authorize_url, sign in, and paste the address "
    "the browser ends on (http://localhost:53682/?code=...) to finish.",
)
def start_signin(request: Request, body: StartSignIn) -> StartSignInReply:
    refuse_key_born(request)
    sp = get_sharepoint(request)
    with sp_errors():
        url = signin.start(sp, body.account, actor_id(request))
    return StartSignInReply(authorize_url=url, redirect_uri=redirect_uri(sp.settings.get().sharepoint.redirect_port),
                            expires_in_seconds=signin.PENDING_SECONDS)


class FinishSignIn(RequestType):
    address: Annotated[str, Meta(min_length=1, max_length=8000, description="The whole address the browser ended on after signing in.", extra={"error": "address must be 1-8000 characters"})]


class FinishSignInReply(Reply):
    account: str
    username: str
    created: bool


@route(
    "POST /api/admin/sp/signin/finish", summary="Finish a Microsoft sign-in",
    tag=TAG, role=ADMIN, access=SESSION_ONLY, errors=(409,),
    description="Save the sign-in started by POST /api/admin/sp/signin/start, from the address the browser "
    "ended on.",
)
def finish_signin(request: Request, body: FinishSignIn) -> FinishSignInReply:
    refuse_key_born(request)
    sp = get_sharepoint(request)
    with sp_errors():
        name, username, created = signin.finish(sp, body.address)
    audit(request, KIND_ADMIN, "Microsoft account signed in", {"account": name, "created": created})
    request.app.state.webhooks.emit(get_store(request), webhooks.EVENT_MS_ACCOUNT_ADDED, {"account": name, "source": "sign-in"}, actor=webhook_actor(request))
    return FinishSignInReply(account=name, username=username, created=created)
