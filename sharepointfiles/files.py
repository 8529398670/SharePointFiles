"""Open, download and upload single files by path or SharePoint URL, for use from other scripts.

    from sharepointfiles.files import open_pptx, save_pptx

    prs, ref = open_pptx("https://contoso.sharepoint.com/sites/Lab/Shared Documents/Talk.pptx")
    prs.slides[0].shapes.title.text = "New title"
    save_pptx(prs, ref)

open_docx/save_docx (python-docx) and open_xlsx/save_xlsx (openpyxl) work the same way.

A file can be named three ways:
    open_pptx("https://host/sites/x/Shared Documents/a/b.pptx")   # URL as shown in Properties
    open_pptx("CoNNECT", "a/b.pptx")                              # remote + path in that library
    open_pptx("CoNNECT:a/b.pptx")                                 # rclone-style

Uploads send the eTag read at open time, so a file changed by someone else in between is not
overwritten (FileChangedError); pass force=True to overwrite anyway.
"""
import base64
import io
import re
from urllib.parse import quote, unquote, urlsplit

from .auth import get_token
from .config import Config
from . import upload as upload_mod
from .errors import SPFError
from .graph import Graph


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


def is_sharing_link(url):
    """A link made by Share / Copy link (https://host/:p:/s/Site/Eab...?e=x), as opposed to the
    plain path of a file or folder."""
    parts = urlsplit(url)
    return bool(parts.query) or bool(re.match(r"^/:[a-z]:/", parts.path or "", re.I))


def share_id(url):
    """The id Graph's /shares/{id}/driveItem resolves, for a sharing link or a plain URL.

    A sharing link is encoded exactly as given: its ?e=... is part of it. A plain path URL is
    normalized first, so one pasted with or without %20s resolves the same."""
    url = url.strip()
    if not is_sharing_link(url):
        url = quote(unquote(url).rstrip("/"), safe=":/")
    return "u!" + base64.urlsafe_b64encode(url.encode()).decode().rstrip("=")


def match_remote(remotes, url):
    """(remote name, path inside it) for the remote whose library URL is a prefix of url, else
    None. remotes is {name: {web_url, ...}}, as in the config."""
    url = unquote(url).rstrip("/")
    for name, r in remotes.items():
        base = unquote(r.get("web_url", "")).rstrip("/")
        if base and url.lower().startswith(base.lower() + "/"):
            return name, url[len(base) + 1:]
    return None


def resolve(target, path=None, config=None, account=None):
    """Return an SPFile for a SharePoint URL, 'remote:path', or (remote, path)."""
    cfg = _config(config)
    if path is None and not target.startswith("http") and ":" in target:
        target, path = target.split(":", 1)

    if path is not None:  # remote + path
        r = cfg.get_remote(target)
        g = Graph(get_token(cfg, account or cfg.remote_account(target)))
        return SPFile(g, g.get(f"/drives/{r['drive_id']}/root:/{_item_path(path)}"))

    hit = match_remote(cfg.remotes, target)
    if hit:  # a remote whose library URL is a prefix of this one
        name, rel = hit
        g = Graph(get_token(cfg, account or cfg.remote_account(name)))
        return SPFile(g, g.get(f"/drives/{cfg.remotes[name]['drive_id']}/root:/{_item_path(rel)}"))

    # No remote covers it: ask Graph to resolve the URL directly.
    g = Graph(get_token(cfg, account))
    return SPFile(g, g.get(f"/shares/{share_id(target)}/driveItem"))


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
    """Replace the file's content. Raises FileChangedError if it changed since it was read.
    Content over 4 MB goes through an upload session (sharepointfiles.upload)."""
    try:
        item = upload_mod.replace(ref.graph, ref.drive_id, ref.item_id, [data], len(data),
                                  if_match=None if force else ref.etag, what=ref.name)
    except SPFError as refusal:
        if refusal.reason == "file_changed":
            raise FileChangedError(f"{ref.name} changed on SharePoint since it was opened; "
                                   f"reopen it, or save with force=True to overwrite") from None
        if refusal.reason == "file_locked":
            raise FileLockedError(f"{ref.name} is locked on SharePoint (open for editing elsewhere?)") from None
        raise
    ref.etag, ref.size = item.get("eTag"), int(item.get("size", 0))
    return ref


def _save(doc, ref, force):
    buf = io.BytesIO()
    doc.save(buf)
    return upload(ref, buf.getvalue(), force)


def open_pptx(target, path=None, config=None, account=None):
    """Download a .pptx and open it with python-pptx. Returns (Presentation, SPFile)."""
    from pptx import Presentation  # optional dependency: pip install python-pptx

    ref = resolve(target, path, config, account)
    return Presentation(io.BytesIO(download(ref))), ref


def save_pptx(prs, ref, force=False):
    """Upload a python-pptx Presentation back to the file it was opened from."""
    return _save(prs, ref, force)


def open_docx(target, path=None, config=None, account=None):
    """Download a .docx and open it with python-docx. Returns (Document, SPFile)."""
    from docx import Document  # optional dependency: pip install python-docx

    ref = resolve(target, path, config, account)
    return Document(io.BytesIO(download(ref))), ref


def save_docx(doc, ref, force=False):
    """Upload a python-docx Document back to the file it was opened from."""
    return _save(doc, ref, force)


def open_xlsx(target, path=None, config=None, account=None, **load_kwargs):
    """Download a .xlsx (or .xlsm) and open it with openpyxl. Returns (Workbook, SPFile).

    load_kwargs go to openpyxl.load_workbook. keep_vba defaults to True for .xlsm so macros
    survive the round trip. Do not pass data_only=True if the workbook will be saved: openpyxl
    would then write cached values in place of the formulas.
    """
    from openpyxl import load_workbook  # optional dependency: pip install openpyxl

    ref = resolve(target, path, config, account)
    load_kwargs.setdefault("keep_vba", ref.name.lower().endswith(".xlsm"))
    return load_workbook(io.BytesIO(download(ref)), **load_kwargs), ref


def save_xlsx(wb, ref, force=False):
    """Upload an openpyxl Workbook back to the file it was opened from."""
    return _save(wb, ref, force)
