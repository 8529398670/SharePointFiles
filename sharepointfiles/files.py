"""Open, download and upload single files by path or SharePoint URL, for use from other scripts.

    from sharepointfiles.files import open_pptx, save_pptx

    prs, ref = open_pptx("https://contoso.sharepoint.com/sites/Lab/Shared Documents/Talk.pptx")
    prs.slides[0].shapes.title.text = "New title"
    save_pptx(prs, ref)

A file can be named three ways:
    open_pptx("https://host/sites/x/Shared Documents/a/b.pptx")   # URL as shown in Properties
    open_pptx("CoNNECT", "a/b.pptx")                              # remote + path in that library
    open_pptx("CoNNECT:a/b.pptx")                                 # rclone-style

Uploads send the eTag read at open time, so a file changed by someone else in between is not
overwritten (FileChangedError); pass force=True to overwrite anyway.
"""
import base64
import io
from urllib.parse import quote, unquote

from .auth import get_token
from .config import Config
from .graph import GRAPH, Graph


class FileChangedError(RuntimeError):
    """The file changed on SharePoint after it was opened."""


class FileLockedError(RuntimeError):
    """SharePoint refused the upload because the file is locked (open for editing elsewhere)."""


class SPFile:
    """A reference to one file on a drive, with the eTag it had when it was read."""

    def __init__(self, graph, item):
        self.graph = graph
        self.drive_id = item["parentReference"]["driveId"]
        self.item_id = item["id"]
        self.name = item["name"]
        self.size = int(item.get("size", 0))
        self.etag = item.get("eTag")
        self.web_url = item.get("webUrl", "")  # SharePoint gives a Doc.aspx viewer link here
        self.parent_path = item["parentReference"].get("path", "")  # /drives/<id>/root:/a/b

    def __repr__(self):
        return f"SPFile({self.name!r}, drive_id={self.drive_id!r}, item_id={self.item_id!r})"


def _config(config):
    return config if isinstance(config, Config) else Config(config)


def _item_path(path):
    return quote(path.strip("/"), safe="/")


def resolve(target, path=None, config=None, account=None):
    """Return an SPFile for a SharePoint URL, 'remote:path', or (remote, path)."""
    cfg = _config(config)
    if path is None and not target.startswith("http") and ":" in target:
        target, path = target.split(":", 1)

    if path is not None:  # remote + path
        r = cfg.get_remote(target)
        g = Graph(get_token(cfg, account or cfg.remote_account(target)))
        return SPFile(g, g.get(f"/drives/{r['drive_id']}/root:/{_item_path(path)}"))

    url = unquote(target).rstrip("/")
    for name, r in cfg.remotes.items():  # a remote whose library URL is a prefix of this one
        base = unquote(r.get("web_url", "")).rstrip("/")
        if base and url.lower().startswith(base.lower() + "/"):
            g = Graph(get_token(cfg, account or cfg.remote_account(name)))
            rel = url[len(base) + 1:]
            return SPFile(g, g.get(f"/drives/{r['drive_id']}/root:/{_item_path(rel)}"))

    # No remote covers it: ask Graph to resolve the URL directly.
    g = Graph(get_token(cfg, account))
    share_id = "u!" + base64.urlsafe_b64encode(quote(url, safe=":/").encode()).decode().rstrip("=")
    return SPFile(g, g.get(f"/shares/{share_id}/driveItem"))


def direct_url(ref):
    """Plain path URL of the file (https://host/sites/x/Shared%20Documents/a/b.pptx), as Office
    apps and the Properties dialog use it, rather than the Doc.aspx viewer link."""
    base = ref.graph.get(f"/drives/{ref.drive_id}?$select=webUrl")["webUrl"].rstrip("/")
    folder = unquote(ref.parent_path.split("root:", 1)[1]).strip("/") if "root:" in ref.parent_path else ""
    rel = f"{folder}/{ref.name}" if folder else ref.name
    return f"{base}/{quote(rel, safe='/')}"


def download(ref):
    """Whole file content as bytes. Refreshes ref.etag to the version downloaded."""
    item = ref.graph.get(f"/drives/{ref.drive_id}/items/{ref.item_id}")
    r = ref.graph.s.get(item["@microsoft.graph.downloadUrl"], timeout=300,
                        headers={"Authorization": None})  # pre-authenticated URL
    r.raise_for_status()
    ref.etag, ref.size = item.get("eTag"), int(item.get("size", 0))
    return r.content


def upload(ref, data, force=False):
    """Replace the file's content. Raises FileChangedError if it changed since it was read."""
    headers = {"Content-Type": "application/octet-stream"}
    if ref.etag and not force:
        headers["If-Match"] = ref.etag
    r = ref.graph.s.put(f"{GRAPH}/drives/{ref.drive_id}/items/{ref.item_id}/content",
                        data=data, headers=headers, timeout=300)
    if r.status_code == 412:
        raise FileChangedError(f"{ref.name} changed on SharePoint since it was opened; "
                               f"reopen it, or save with force=True to overwrite")
    if r.status_code == 423:
        raise FileLockedError(f"{ref.name} is locked on SharePoint (open for editing elsewhere?): "
                              f"{r.text[:300]}")
    r.raise_for_status()
    item = r.json()
    ref.etag, ref.size = item.get("eTag"), int(item.get("size", 0))
    return ref


def open_pptx(target, path=None, config=None, account=None):
    """Download a .pptx and open it with python-pptx. Returns (Presentation, SPFile)."""
    from pptx import Presentation  # optional dependency: pip install python-pptx

    ref = resolve(target, path, config, account)
    return Presentation(io.BytesIO(download(ref))), ref


def save_pptx(prs, ref, force=False):
    """Upload a python-pptx Presentation back to the file it was opened from."""
    buf = io.BytesIO()
    prs.save(buf)
    return upload(ref, buf.getvalue(), force)
