"""A picture of an Office file: sp_render. Microsoft converts the presentation,
document or spreadsheet to a PDF (Graph's /content?format=pdf), the PDF is kept
on disk beside the server's data for as long as the file's ctag stays the same,
and the pages are returned as that PDF or rasterised to PNG here. Anyone signed in may read. The Graph
call and the rasterising block, so the handler is a plain function and runs in a
worker thread.
"""
from __future__ import annotations

import base64
import hashlib
import os
import struct
import tempfile
import threading
import zlib
from pathlib import Path
from typing import Annotated, ClassVar, Literal
from urllib.parse import quote

from msgspec import UNSET, Meta, UnsetType
import app.sp  # noqa: F401  (first: puts the sharepointfiles package on the path)
import pypdfium2
from sharepointfiles.errors import SPFError
from sharepointfiles.graph import GRAPH
from starlette.requests import Request

from app.apidocs import QUERY, Reply, route
from app.apidocs import Request as RequestType
from app.core.config import Config
from app.routes.helpers import DateTime, Refused, get_config
from app.routes.sharepoint import (
    TAG, AccountName, DriveID, FileTarget, IfNoneMatch, ItemID, file_only, item_meta, locate, same_ctag,
)
from app.routes.sp_helpers import sp_errors

# Most bytes of PDF or PNG in one reply, as sp_pptx_media's limit.
RENDER_MAX_BYTES = 4 * 1024 * 1024
# The converted PDFs kept on disk; the least recently used is dropped past this.
CACHE_KEEP = 10
# Microsoft takes 30 to 60 seconds to convert a big deck: (connect, read) seconds.
CONVERT_TIMEOUT = (15, 180)
# A converted PDF larger than this is not downloaded at all.
PDF_MAX_BYTES = 200 * 1024 * 1024
# What Graph's format=pdf converts, by kind: what the reply calls a page.
RENDER_KINDS = {
    **dict.fromkeys((".pptx", ".pptm", ".ppt", ".ppsx", ".ppsxm", ".pps", ".potx", ".potm", ".pot", ".odp"), "presentation"),
    **dict.fromkeys((".docx", ".doc", ".odt", ".rtf"), "document"),
    **dict.fromkeys((".xlsx", ".xls", ".ods", ".csv"), "spreadsheet"),
}
# Graph's answers to "I will not convert that".
NOT_CONVERTIBLE = {400, 406, 415, 422, 501}

# pdfium is not thread-safe: one rasteriser at a time.
PDFIUM_LOCK = threading.Lock()
_fill_locks: dict[str, threading.Lock] = {}
_fill_locks_guard = threading.Lock()


class Render(RequestType):
    target: FileTarget = ""
    drive_id: DriveID = ""
    item_id: ItemID = ""
    account: AccountName = ""
    format: Annotated[Literal["pdf", "png"], QUERY, Meta(description="png (the default): each requested page as a PNG image. pdf: the whole file as one PDF, when it is at most 4 MB.")] = "png"  # type: ignore[assignment]
    pages: Annotated[str, QUERY, Meta(max_length=1000, description="With format=png: which pages (a presentation's slides), 1-based, comma-separated, ranges allowed: 1,3,5-7. Empty: all of them. Ignored for pdf.", extra={"error": "pages must be at most 1000 characters"})] = ""
    width: Annotated[int, QUERY, Meta(ge=200, le=3840, description="With format=png: the width of each image in pixels, 200 to 3840. Default 1280.", extra={"error": "width must be a whole number from 200 to 3840"})] = 1280
    if_none_match: IfNoneMatch = ""


class RenderedPage(Reply):
    api_name: ClassVar[str] = "RenderedPage"
    api_doc: ClassVar[str] = "One page of the PDF (a presentation's slide) as a PNG image."
    number: Annotated[int, Meta(description="The page's 1-based position in the PDF.")]
    width: Annotated[int, Meta(description="Pixels.")]
    height: Annotated[int, Meta(description="Pixels.")]
    size: Annotated[int, Meta(description="Bytes of the PNG.")]
    data_base64: Annotated[str, Meta(description="The PNG, base64.")]


class RenderReply(Reply, omit_defaults=True):
    name: str
    drive_id: str
    item_id: str
    account: str
    kind: Annotated[str, Meta(description="presentation, document or spreadsheet, from the file's extension.")]
    size: Annotated[int, Meta(description="Bytes of the file.")]
    modified: DateTime | None
    etag: str
    ctag: Annotated[str, Meta(description="Changes whenever the content changes: pass it back as if_none_match.")]
    unchanged: Annotated[bool, Meta(description="True when if_none_match was the current ctag; then nothing is converted or sent.")] = False
    page_count: Annotated[int, Meta(description="Pages in Microsoft's PDF: a presentation's slides, a document's pages, a spreadsheet's printed pages.")] | UnsetType = UNSET
    format: Annotated[str, Meta(description="pdf or png, as asked.")] | UnsetType = UNSET
    pdf_size: Annotated[int, Meta(description="With format=pdf: bytes of the PDF.")] | UnsetType = UNSET
    pdf_base64: Annotated[str, Meta(description="With format=pdf: the PDF, base64.")] | UnsetType = UNSET
    pages: Annotated[list[RenderedPage], Meta(description="With format=png: the images, in the order asked.")] | UnsetType = UNSET
    truncated: Annotated[bool, Meta(description="True when the images would have passed 4 MB together: only the first ones are here, and next_pages names the rest.")] = False
    next_pages: Annotated[list[int], Meta(description="When truncated: the pages not returned, to ask for in the next call.")] | UnsetType = UNSET


# --- the cache ---------------------------------------------------------------------------------


def cache_dir_for(cfg: Config) -> Path:
    return Path(cfg.app_dir) / "cache" / "sp-render"


def cache_path(directory: Path, drive_id: str, item_id: str, version: str) -> Path:
    key = hashlib.sha256(f"{drive_id}\0{item_id}\0{version}".encode()).hexdigest()[:40]
    return directory / f"{key}.pdf"


def evict(directory: Path) -> None:
    """Keep the CACHE_KEEP most recently used PDFs, and sweep temporary files
    an earlier crash left."""
    for stale in directory.glob(".*.tmp"):
        stale.unlink(missing_ok=True)
    kept = sorted(directory.glob("*.pdf"), key=lambda p: p.stat().st_mtime, reverse=True)
    for old in kept[CACHE_KEEP:]:
        old.unlink(missing_ok=True)


def convert(resolved, item_id: str) -> bytes:
    """Microsoft's PDF of the file. Graph answers 302 to a pre-authenticated
    address; requests follows it and, as it leaves graph.microsoft.com, drops
    the Authorization header."""
    url = f"{GRAPH}/drives/{quote(resolved.drive_id, safe='!')}/items/{quote(item_id, safe='!')}/content?format=pdf"
    response = resolved.graph.s.get(url, timeout=CONVERT_TIMEOUT, allow_redirects=True, stream=True)
    try:
        if response.status_code in NOT_CONVERTIBLE:
            raise SPFError(f"Microsoft would not convert {resolved.item.get('name', 'that file')} to PDF "
                           f"(it answered {response.status_code})", "not_convertible")
        response.raise_for_status()
        chunks, total = [], 0
        for chunk in response.iter_content(1024 * 1024):
            total += len(chunk)
            if total > PDF_MAX_BYTES:
                raise SPFError("the converted PDF is too large to handle", "not_convertible")
            chunks.append(chunk)
    finally:
        response.close()
    data = b"".join(chunks)
    if not data.startswith(b"%PDF"):
        raise SPFError("Microsoft did not return a PDF for that file", "not_convertible")
    return data


def converted_pdf(request: Request, resolved, item: dict, fetch=convert) -> Path:
    """The path of the file's PDF on disk, converted now unless a PDF of this
    ctag is kept. Written to a temporary file and moved into place, so a
    reader never sees half of one."""
    version = item.get("cTag") or item.get("eTag") or ""
    directory = cache_dir_for(get_config(request))
    directory.mkdir(parents=True, exist_ok=True)
    # Without a ctag or etag there is nothing to key on: use a one-off name.
    path = cache_path(directory, resolved.drive_id, item["id"], version or os.urandom(8).hex())
    with _fill_locks_guard:
        lock = _fill_locks.setdefault(path.name, threading.Lock())
    with lock:
        if path.is_file():
            os.utime(path)
            return path
        data = fetch(resolved, item["id"])
        handle, temporary = tempfile.mkstemp(dir=directory, prefix=".pdf-", suffix=".tmp")
        try:
            with os.fdopen(handle, "wb") as out:
                out.write(data)
            os.replace(temporary, path)
        except BaseException:
            Path(temporary).unlink(missing_ok=True)
            raise
        evict(directory)
    return path


# --- PNG -----------------------------------------------------------------------------------------


def png_chunk(kind: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


def encode_png(width: int, height: int, rows: bytes, stride: int) -> bytes:
    """An 8-bit RGB PNG from rows of packed RGB pixels, stride bytes apart:
    every scanline filter type 0 (none)."""
    line = width * 3
    raw = bytearray()
    for y in range(height):
        raw += b"\0"
        raw += rows[y * stride:y * stride + line]
    return (b"\x89PNG\r\n\x1a\n"
            + png_chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + png_chunk(b"IDAT", zlib.compress(bytes(raw), 6))
            + png_chunk(b"IEND", b""))


def rasterise(page: pypdfium2.PdfPage, width: int) -> tuple[int, int, bytes]:
    """The page as a PNG `width` pixels wide, on white."""
    points_wide, _ = page.get_size()
    bitmap = page.render(scale=width / points_wide, fill_color=(255, 255, 255, 255), rev_byteorder=True,
                         may_draw_forms=False)
    try:
        if bitmap.format != pypdfium2.raw.FPDFBitmap_BGR:
            raise SPFError("unexpected pixel format from the rasteriser", "not_convertible")
        return bitmap.width, bitmap.height, encode_png(bitmap.width, bitmap.height, bytes(bitmap.buffer), bitmap.stride)
    finally:
        bitmap.close()


def parse_pages(text: str, count: int) -> list[int]:
    """1,3,5-7 as page numbers, in the order given, each once; empty is all."""
    if not text.strip():
        return list(range(1, count + 1))
    wanted: list[int] = []
    for part in (p.strip() for p in text.split(",")):
        if not part:
            continue
        low, dash, high = part.partition("-")
        try:
            first, last = int(low), int(high) if dash else int(low)
        except ValueError:
            raise Refused(400, f"pages must be numbers such as 1,3,5-7, not {part!r}") from None
        if first < 1 or last < first or last > count:
            raise Refused(400, f"page {part} is out of range: the PDF has {count} pages")
        wanted += [n for n in range(first, last + 1) if n not in wanted]
    if not wanted:
        raise Refused(400, "pages names no page")
    return wanted


@route(
    "GET /api/sp/render", summary="Render a presentation, document or spreadsheet",
    tag=TAG, errors=(400, 404, 409, 429),
    description="A true picture of an Office file: Microsoft converts it to a PDF, and its pages come back as PNG "
    "images (the default, each width pixels wide, 1280 unless asked) or as that PDF. Works for presentations "
    "(.pptx, .ppt, .ppsx, .potx, .odp and the like: one page per slide), documents (.docx, .doc, .odt, .rtf) "
    "and spreadsheets (.xlsx, .xls, .ods, .csv: the sheets as Excel would print them, so a wide sheet may "
    "span several pages and a print area limits what is drawn). Fonts, pictures, charts and effects are "
    "drawn as Office draws them, which the text and layout of sp_read_pptx cannot promise. The first call "
    "for a file takes up to a minute while Microsoft converts it; the PDF is then kept on the server until "
    "the file changes, so asking for other pages is quick. A reply carries at most 4 MB of images: when more "
    "was asked for, the first pages are returned with truncated: true and next_pages naming the rest. Page "
    "numbers are the PDF's; if Microsoft leaves a presentation's hidden slides out, page_count is smaller "
    "than the deck's slide count and the numbers skip them.",
    mcp_note="Give target, or drive_id, item_id and account from sp_list_items. Use pages=1,2 to look at a few "
    "pages (slides, for a deck), and ask again with next_pages when truncated is true. format=pdf returns the "
    "whole file as one PDF only up to 4 MB; for a larger one use png with pages. Pass a kept ctag as "
    "if_none_match to learn in one call whether the file changed.",
    mcp="sp_render", read_only=True,
)
def render(request: Request, body: Render) -> RenderReply:
    with sp_errors():
        resolved = locate(request, body.target, body.drive_id, body.item_id, body.account)
        item = resolved.item
        file_only(item)
        name = item.get("name", "")
        kind = RENDER_KINDS.get(Path(name.lower()).suffix)
        if kind is None:
            raise SPFError(f"{name or 'That'} is not a presentation, document or spreadsheet Microsoft can "
                           "convert to PDF", "not_renderable")
        meta = dict(name=item["name"], drive_id=resolved.drive_id, item_id=item["id"], account=resolved.account,
                    kind=kind, **item_meta(item))
        if same_ctag(item, body.if_none_match):
            return RenderReply(**meta, unchanged=True)
        path = converted_pdf(request, resolved, item)
        if body.format == "pdf":
            size = path.stat().st_size
            if size > RENDER_MAX_BYTES:
                raise Refused(400, f"the PDF is {size} bytes, more than the {RENDER_MAX_BYTES} a reply may carry: "
                                   "ask for format=png with pages=, a few pages at a time")
            with PDFIUM_LOCK:
                count = pdf_page_count(path)
            return RenderReply(**meta, page_count=count, format="pdf", pdf_size=size,
                                   pdf_base64=base64.b64encode(path.read_bytes()).decode())
        with PDFIUM_LOCK:
            return render_png(path, meta, body)


def pdf_page_count(path: Path) -> int:
    try:
        document = pypdfium2.PdfDocument(path)
    except pypdfium2.PdfiumError:
        path.unlink(missing_ok=True)
        raise SPFError("Microsoft's PDF could not be read; try again", "not_convertible") from None
    try:
        return len(document)
    finally:
        document.close()


def render_png(path: Path, meta: dict, body: Render) -> RenderReply:
    try:
        document = pypdfium2.PdfDocument(path)
    except pypdfium2.PdfiumError:
        path.unlink(missing_ok=True)
        raise SPFError("Microsoft's PDF could not be read; try again", "not_convertible") from None
    try:
        count = len(document)
        wanted = parse_pages(body.pages, count)
        images: list[RenderedPage] = []
        total = 0
        for position, number in enumerate(wanted):
            page = document[number - 1]
            try:
                width, height, png = rasterise(page, body.width)
            finally:
                page.close()
            if total + len(png) > RENDER_MAX_BYTES:
                if not images:
                    raise Refused(400, f"page {number} alone is {len(png)} bytes as a PNG, more than the "
                                       f"{RENDER_MAX_BYTES} a reply may carry: ask for a smaller width")
                return RenderReply(**meta, page_count=count, format="png", pages=images, truncated=True,
                                   next_pages=wanted[position:])
            total += len(png)
            images.append(RenderedPage(number=number, width=width, height=height, size=len(png),
                                        data_base64=base64.b64encode(png).decode()))
        return RenderReply(**meta, page_count=count, format="png", pages=images)
    except pypdfium2.PdfiumError:
        path.unlink(missing_ok=True)
        raise SPFError("Microsoft's PDF could not be drawn; try again", "not_convertible") from None
    finally:
        document.close()
