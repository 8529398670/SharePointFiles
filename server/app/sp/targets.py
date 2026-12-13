"""What a caller names, turned into a drive item and the account that reads it.

A target is one of:
  me                 the account's own OneDrive (account, or the default)
  <remote>           one of the caller's own remotes, at its top
  <remote>:<path>    a file or folder inside one of the caller's remotes
  https://...        a SharePoint or OneDrive address: a file or folder's own
                     path, a Doc.aspx link, or a sharing link (Share / Copy link);
                     or this server's own /api/sp/pptx?drive_id=...&item_id=...
                     (or /api/sp/item, /api/sp/download...) on a host it answers
                     on, whose ids are used directly

An address under one of the caller's remotes goes through that remote's
account. Any other is resolved by Graph's /shares, trying the account asked
for, then the accounts of the caller's remotes on the same host, then the default, then the rest: the
first that may open it wins. Matching remotes and encoding the address are the
sharepointfiles package's (files.match_remote, files.share_id).
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any
from urllib.parse import parse_qsl, quote, unquote, urlsplit

import requests
from sharepointfiles.errors import SPFError
from sharepointfiles.files import match_remote, share_id
from sharepointfiles.graph import Graph

from app.models import ms_accounts, sp_remotes
from app.sp.service import SharePoint

# What every listed item carries; webUrl and parentReference on top of the
# walk's own fields.
ITEM_SELECT = "id,name,size,folder,file,lastModifiedDateTime,webUrl,webDavUrl,parentReference,eTag,cTag"
# This server's own routes whose links name a drive item: their ids are used as they are.
OWN_PATHS = ("/api/sp/pptx", "/api/sp/item", "/api/sp/items", "/api/sp/download", "/api/sp/media", "/api/sp/render", "/api/sp/docx", "/api/sp/xlsx")


@dataclass
class Resolved:
    graph: Graph
    account: str
    remote: str
    item: dict[str, Any]
    path: str  # the item's path inside its drive, "" for the top

    @property
    def drive_id(self) -> str:
        return self.item.get("parentReference", {}).get("driveId") or self.item["_drive_id"]


def is_url(target: str) -> bool:
    return target.lower().startswith(("https://", "http://"))


def item_path(item: dict[str, Any]) -> str:
    """An item's path in its drive, from parentReference.path
    (/drives/<id>/root:/a/b); "" for the drive's top. An item shared from a
    folder the caller cannot see has no parent path: then just its name."""
    if item.get("root") is not None:
        return ""
    parent = item.get("parentReference", {}).get("path", "")
    if "root:" in parent:
        folder = unquote(parent.split("root:", 1)[1]).strip("/")
        return f"/{folder}/{item['name']}" if folder else f"/{item['name']}"
    return f"/{item.get('name', '')}"


def graph_refusal(error: requests.HTTPError, what: str) -> SPFError:
    """A Graph error as a refusal the routes can send."""
    status = error.response.status_code if error.response is not None else 0
    if status in (401, 403, 404):
        return SPFError(f"{what}: not found, or this Microsoft account may not open it", "not_found")
    if status == 429 or status >= 500:
        return SPFError(f"SharePoint is busy (it answered {status}); try again in a minute", "throttled")
    if status == 400:
        detail = ""
        try:
            detail = error.response.json().get("error", {}).get("message", "")
        except ValueError:
            pass
        return SPFError(f"{what}: Microsoft Graph refused it{': ' + detail if detail else ''}", "bad_target")
    return SPFError(f"{what}: Microsoft Graph answered {status}", "graph_error")


def _drive_top(graph: Graph, drive_id: str) -> dict[str, Any]:
    item = graph.get(f"/drives/{drive_id}/root?$select={ITEM_SELECT},root")
    item.setdefault("_drive_id", drive_id)
    return item


def _by_path(graph: Graph, drive_id: str, path: str) -> dict[str, Any]:
    path = path.strip("/")
    if not path:
        return _drive_top(graph, drive_id)
    return graph.get(f"/drives/{drive_id}/root:/{quote(path, safe='/')}?$select={ITEM_SELECT}")


def _url_accounts(sp: SharePoint, user_id: int, url: str, asked: str) -> list[str]:
    """Which accounts to try an address with, best first."""
    if asked:
        return [asked]
    host = (urlsplit(url).hostname or "").lower()
    names = [a.name for a in ms_accounts.list_accounts(sp.store)]
    same_host = [r.account for r in sp_remotes.list_remotes(sp.store, user_id) if (urlsplit(r.web_url).hostname or "").lower() == host]
    default = ms_accounts.default_name(sp.store)
    order: list[str] = []
    for name in [*same_host, default, *names]:
        if name and name in names and name not in order:
            order.append(name)
    return order


def by_ids(sp: SharePoint, drive_id: str, item_id: str, account: str = "") -> Resolved:
    """An item named by its drive and item ids. The whole item comes back, its
    @microsoft.graph.downloadUrl included."""
    acct = sp.account_name(account)
    graph = sp.graph(acct)
    try:
        item = graph.get(f"/drives/{quote(drive_id, safe='!')}/items/{quote(item_id, safe='!')}")
    except requests.HTTPError as error:
        raise graph_refusal(error, f"drive_id {drive_id}, item_id {item_id}") from None
    item.setdefault("_drive_id", drive_id)
    return Resolved(graph, acct, "", item, item_path(item))


def own_link(sp: SharePoint, target: str, hosts: tuple[str, ...] = ()) -> dict[str, str] | None:
    """The query of a link to this server's own SharePoint routes
    (https://<this server>/api/sp/pptx?drive_id=...&item_id=...&account=...),
    on server.public_url's host or one the request came in on; else None."""
    parts = urlsplit(target)
    if parts.path.rstrip("/") not in OWN_PATHS:
        return None
    known = {h.lower() for h in hosts if h}
    known.add((urlsplit(sp.settings.get().url).hostname or "").lower())
    if (parts.hostname or "").lower() not in known - {""}:
        return None
    return dict(parse_qsl(parts.query))


def short(url: str) -> str:
    """An address as an error names it: no query (a sharing link's or a
    pre-authenticated one's), capped."""
    head = url.split("?", 1)[0]
    return head if len(head) <= 120 else head[:117] + "..."


def resolve(sp: SharePoint, user_id: int, target: str, account: str = "", hosts: tuple[str, ...] = ()) -> Resolved:
    """user_id: whose remotes a name means. hosts: names this server was reached at, besides server.public_url's,
    whose own links (see own_link) are taken apart rather than sent to Graph."""
    target = target.strip()
    if not target:
        raise SPFError("target is empty", "bad_target")
    store = sp.store

    if not is_url(target):
        name, _, path = target.partition(":")
        if name == "me" and not path:
            acct = sp.account_name(account)
            graph = sp.graph(acct)
            try:
                drive = graph.get("/me/drive?$select=id")
                return Resolved(graph, acct, "", _drive_top(graph, drive["id"]), "")
            except requests.HTTPError as error:
                raise graph_refusal(error, "me") from None
        remote = sp_remotes.get_remote(store, user_id, name)
        if remote is None:
            raise SPFError(f"No remote named {name}. A target is me, a remote, remote:path, or an https:// "
                           f"SharePoint/OneDrive address", "no_remote")
        acct = account or remote.account
        graph = sp.graph(acct)
        try:
            item = _by_path(graph, remote.drive_id, path)
        except requests.HTTPError as error:
            raise graph_refusal(error, target) from None
        item.setdefault("_drive_id", remote.drive_id)
        return Resolved(graph, acct, remote.name, item, "/" + path.strip("/") if path.strip("/") else "")

    link = own_link(sp, target, hosts)
    if link is not None:
        acct = account or link.get("account", "")
        if link.get("drive_id") and link.get("item_id"):
            return by_ids(sp, link["drive_id"], link["item_id"], acct)
        if link.get("target") and link["target"].strip() != target:
            return resolve(sp, user_id, link["target"], acct)
        raise SPFError(f"{short(target)} is this server's own address but names no drive_id and item_id: "
                       f"pass drive_id and item_id (from sp_list_items or sp_get_item) instead", "bad_target")

    hit = match_remote(sp_remotes.by_name(store, user_id), target)
    if hit:
        name, rel = hit
        return resolve(sp, user_id, f"{name}:{rel}", account)

    tried: list[str] = []
    last: SPFError | None = None
    for acct in _url_accounts(sp, user_id, target, account):
        try:
            graph = sp.graph(acct)
            item = graph.get(f"/shares/{share_id(target)}/driveItem?$select={ITEM_SELECT}")
        except SPFError as refusal:
            last = refusal
            tried.append(acct)
            continue
        except requests.HTTPError as error:
            last = graph_refusal(error, "that address")
            tried.append(acct)
            if last.reason in ("not_found",):
                continue
            raise last from None
        return Resolved(graph, acct, "", item, item_path(item))
    if not tried:
        raise SPFError("No Microsoft accounts yet: an admin adds one on the Microsoft accounts screen", "no_account")
    if last is not None and last.reason not in ("not_found", "refresh_failed"):
        raise last
    raise SPFError(f"No Microsoft account here can open {short(target)}: tried Graph's /shares with "
                   f"{', '.join(tried)}, and each was refused. If you can list the file, pass drive_id and item_id (from sp_list_items "
                   f"or sp_get_item) with account instead", "not_found")


def row(resolved_account: str, item: dict[str, Any], path: str, drive_id: str = "") -> dict[str, Any]:
    """One item as the API lists it."""
    return {
        "path": path or "/",
        "name": item.get("name", ""),
        "folder": "folder" in item,
        "size": int(item.get("size") or 0),
        "modified": item.get("lastModifiedDateTime"),
        "drive_id": drive_id or item.get("parentReference", {}).get("driveId") or item.get("_drive_id", ""),
        "item_id": item["id"],
        "web_url": item.get("webUrl", ""),
        "file_url": item.get("webDavUrl", ""),
        "account": resolved_account,
        "etag": item.get("eTag", ""),
        "ctag": item.get("cTag", ""),
    }


def listing(sp: SharePoint, resolved: Resolved, recursive: bool, exts: tuple[str, ...], files_only: bool) -> tuple[list[dict[str, Any]], bool]:
    """The rows under a resolved target, and whether a recursive walk stopped
    at sharepoint.walk_max_items. A file target lists itself."""
    item, graph, drive_id = resolved.item, resolved.graph, resolved.drive_id
    base = resolved.path.rstrip("/")

    def keep(it: dict[str, Any]) -> bool:
        if "folder" in it:
            return not files_only and not exts
        return not exts or it.get("name", "").lower().endswith(exts)

    if "folder" not in item and item.get("root") is None:
        return ([row(resolved.account, item, resolved.path, drive_id)] if keep(item) else []), False

    cfg = sp.settings.get().sharepoint
    key = (resolved.account, drive_id, item["id"], recursive, exts, files_only)
    if recursive and cfg.walk_cache_seconds:
        with sp.walks_lock:
            now = time.time()
            for old in [k for k, (at, _) in sp.walks.items() if now - at > cfg.walk_cache_seconds]:
                del sp.walks[old]
            if key in sp.walks:
                return sp.walks[key][1]

    rows: list[dict[str, Any]] = []
    truncated = False
    try:
        if recursive:
            seen = 0
            for path, it in graph.walk(drive_id, item["id"], base, select=ITEM_SELECT):
                seen += 1
                if seen > cfg.walk_max_items:
                    truncated = True
                    break
                if keep(it):
                    rows.append(row(resolved.account, it, path, drive_id))
        else:
            for it in graph.children(drive_id, item["id"], select=ITEM_SELECT):
                if keep(it):
                    rows.append(row(resolved.account, it, f"{base}/{it['name']}", drive_id))
    except requests.HTTPError as error:
        raise graph_refusal(error, "listing") from None
    rows.sort(key=lambda r: (not r["folder"], r["path"].lower()) if not recursive else r["path"].lower())
    result = (rows, truncated)
    if recursive and cfg.walk_cache_seconds:
        with sp.walks_lock:
            sp.walks[key] = (time.time(), result)
    return result
