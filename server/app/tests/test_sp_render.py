"""sp_render: Microsoft's PDF of an Office file, kept by ctag, and its pages as
PNG or PDF. Graph's /content?format=pdf is faked with a small PDF written here
(page 1: 400x300 pt with a red square, page 2: 200x400 pt, page 3: 400x300 pt)."""
from __future__ import annotations

import base64
import io
import re
import struct
import zlib
from typing import Any
from unittest import mock

import requests

from app.models import ms_accounts
from app.routes import sp_render
from app.tests.route_support import RoutesTestCase
from app.tests.test_sp_pptx import CTAG, DRIVE, FOLDER, ITEM, FakeGraph


def build_pdf(sizes: list[tuple[int, int]]) -> bytes:
    objects: list[bytes] = [b"<< /Type /Catalog /Pages 2 0 R >>"]
    kids = " ".join(f"{3 + i} 0 R" for i in range(len(sizes)))
    objects.append(f"<< /Type /Pages /Kids [{kids}] /Count {len(sizes)} >>".encode())
    for i, (w, h) in enumerate(sizes):
        objects.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {w} {h}] /Contents {3 + len(sizes) + i} 0 R >>".encode())
    for i, (w, h) in enumerate(sizes):
        draw = b"1 0 0 rg 0 0 50 50 re f" if i == 0 else b"0 0 1 rg 0 0 20 20 re f"
        objects.append(b"<< /Length %d >>\nstream\n%s\nendstream" % (len(draw), draw))
    out, offsets = bytearray(b"%PDF-1.4\n"), []
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n%s\nendobj\n" % (number, body)
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    for offset in offsets:
        out += b"%010d 00000 n \n" % offset
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, xref)
    return bytes(out)


PDF = build_pdf([(400, 300), (200, 400), (400, 300)])


def decode_png(data: bytes) -> tuple[int, int, list[bytes]]:
    """Width, height and pixel rows (RGB) of a PNG made of filter-0 scanlines."""
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    pos, chunks = 8, {}
    while pos < len(data):
        length, kind = struct.unpack(">I4s", data[pos:pos + 8])
        body = data[pos + 8:pos + 8 + length]
        (crc,) = struct.unpack(">I", data[pos + 8 + length:pos + 12 + length])
        assert crc == zlib.crc32(kind + body), kind
        chunks.setdefault(kind, b"")
        chunks[kind] += body
        pos += 12 + length
    width, height, depth, color = struct.unpack(">IIBB", chunks[b"IHDR"][:10])
    assert (depth, color) == (8, 2)
    raw = zlib.decompress(chunks[b"IDAT"])
    line = width * 3 + 1
    rows = [raw[y * line:(y + 1) * line] for y in range(height)]
    assert all(row[0] == 0 for row in rows)
    return width, height, [row[1:] for row in rows]


class RenderGraph(FakeGraph):
    def __init__(self) -> None:
        super().__init__()
        self.s = self
        self.pdf_calls: list[str] = []
        self.pdf_status = 200
        self.pdf_body = PDF

    def get(self, url: str, **kwargs: Any) -> Any:
        if "/content?format=pdf" in url:
            self.pdf_calls.append(url)
            response = requests.Response()
            response.status_code = self.pdf_status
            response._content, response._content_consumed = self.pdf_body, True
            response.raw = io.BytesIO()
            return response
        return super().get(url)


class SharePointRenderTest(RoutesTestCase):
    def setUp(self) -> None:
        super().setUp()
        ms_accounts.save_login(self.store, "school", "refresh", "me@school.edu", None, "import")
        self.graph = RenderGraph()
        self.app.state.sharepoints.for_store(self.store).graph = lambda name: self.graph

    def render(self, **query: str) -> tuple[int, Any]:
        query = {"drive_id": DRIVE, "item_id": ITEM, "account": "school", **query}
        qs = "&".join(f"{k}={requests.utils.quote(v, safe='')}" for k, v in query.items())
        return self.call("GET", f"/api/sp/render?{qs}", key=self.user_key)

    def test_png_pages_are_real_pngs_of_the_asked_width(self) -> None:
        status, body = self.render(width="800")
        self.assertEqual(status, 200, body)
        self.assertEqual((body["page_count"], body["format"], body["ctag"], body["name"], body["kind"]),
                         (3, "png", CTAG, "New.pptx", "presentation"))
        self.assertFalse(body.get("truncated"))
        self.assertEqual([s["number"] for s in body["pages"]], [1, 2, 3])
        self.assertEqual([(s["width"], s["height"]) for s in body["pages"]], [(800, 600), (800, 1600), (800, 600)])
        width, height, rows = decode_png(base64.b64decode(body["pages"][0]["data_base64"]))
        self.assertEqual((width, height), (800, 600))
        self.assertEqual(len(base64.b64decode(body["pages"][0]["data_base64"])), body["pages"][0]["size"])
        self.assertEqual(rows[-1][3:6], b"\xff\x00\x00")      # red square at the bottom left, RGB order
        self.assertEqual(rows[0][-3:], b"\xff\xff\xff")       # white background elsewhere

    def test_pages_filter_and_default_width(self) -> None:
        status, body = self.render(pages="3,1,3")
        self.assertEqual(status, 200, body)
        self.assertEqual([(s["number"], s["width"]) for s in body["pages"]], [(3, 1280), (1, 1280)])
        status, body = self.render(pages="2-3")
        self.assertEqual([s["number"] for s in body["pages"]], [2, 3])
        for bad in ("4", "0", "x", "3-2"):
            self.assertEqual(self.render(pages=bad)[0], 400, bad)

    def test_width_bounds(self) -> None:
        self.assertEqual(self.render(width="100")[0], 400)
        self.assertEqual(self.render(width="4000")[0], 400)

    def test_pdf_format(self) -> None:
        status, body = self.render(format="pdf")
        self.assertEqual(status, 200, body)
        self.assertEqual(base64.b64decode(body["pdf_base64"]), PDF)
        self.assertEqual((body["pdf_size"], body["page_count"]), (len(PDF), 3))
        self.assertNotIn("pages", body)

    def test_big_pdf_is_refused_with_advice(self) -> None:
        with mock.patch.object(sp_render, "RENDER_MAX_BYTES", 100):
            status, body = self.render(format="pdf")
        self.assertEqual(status, 400, body)
        self.assertIn("pages", body["error"])

    def test_truncation_returns_what_fits_and_names_the_rest(self) -> None:
        _, whole = self.render(width="400")
        first, second = whole["pages"][0]["size"], whole["pages"][1]["size"]
        with mock.patch.object(sp_render, "RENDER_MAX_BYTES", first + second + 1):
            status, body = self.render(width="400")
        self.assertEqual(status, 200, body)
        self.assertTrue(body["truncated"])
        self.assertEqual([s["number"] for s in body["pages"]], [1, 2])
        self.assertEqual(body["next_pages"], [3])
        with mock.patch.object(sp_render, "RENDER_MAX_BYTES", first + 1):
            _, body = self.render(width="400", pages="1,2,3")
        self.assertEqual((len(body["pages"]), body["next_pages"]), (1, [2, 3]))
        with mock.patch.object(sp_render, "RENDER_MAX_BYTES", 10):
            self.assertEqual(self.render(width="400")[0], 400)

    def test_pdf_is_converted_once_per_ctag_and_cache_is_bounded(self) -> None:
        self.render(pages="1")
        self.render(pages="2")
        self.render(format="pdf")
        self.assertEqual(len(self.graph.pdf_calls), 1)
        self.assertIn(f"/drives/{DRIVE.replace('!', '!')}/items/{ITEM}/content?format=pdf", self.graph.pdf_calls[0])
        self.graph.items[ITEM]["cTag"] = '"c:{DECK},4"'
        self.render(pages="1")
        self.assertEqual(len(self.graph.pdf_calls), 2)
        directory = sp_render.cache_dir_for(self.cfg)
        self.assertEqual(len(list(directory.glob("*.pdf"))), 2)
        with mock.patch.object(sp_render, "CACHE_KEEP", 2):
            for n in range(5, 8):
                self.graph.items[ITEM]["cTag"] = f'"c:{{DECK}},{n}"'
                self.render(pages="1")
        self.assertEqual(len(list(directory.glob("*.pdf"))), 2)
        self.assertEqual(list(directory.glob(".*.tmp")), [])

    def test_if_none_match_short_circuits(self) -> None:
        status, body = self.render(if_none_match=CTAG)
        self.assertEqual(status, 200, body)
        self.assertTrue(body["unchanged"])
        self.assertNotIn("pages", body)
        self.assertEqual(self.graph.pdf_calls, [])

    def test_documents_and_spreadsheets_render_too(self) -> None:
        for name, kind in (("Notes.docx", "document"), ("Old.DOC", "document"), ("Budget.xlsx", "spreadsheet"),
                           ("Data.csv", "spreadsheet"), ("Talk.ppt", "presentation")):
            self.graph.items[ITEM]["name"] = name
            status, body = self.render(pages="2")
            self.assertEqual(status, 200, (name, body))
            self.assertEqual((body["kind"], body["page_count"], [p["number"] for p in body["pages"]]), (kind, 3, [2]))

    def test_refusals(self) -> None:
        for name in ("Photo.png", "Notes.txt", "Archive.zip", "README"):
            self.graph.items[ITEM]["name"] = name
            status, body = self.render()
            self.assertEqual(status, 400, (name, body))
            self.assertIn("convert to PDF", body["error"])
        self.assertEqual(self.graph.pdf_calls, [])
        self.assertEqual(self.render(item_id=FOLDER)[0], 400)
        self.graph.items[ITEM]["name"] = "New.pptx"
        self.graph.pdf_status = 415
        status, body = self.render()
        self.assertEqual(status, 400, body)
        self.assertIn("convert", body["error"])
        self.graph.pdf_status, self.graph.pdf_body = 200, b"<html>"
        self.assertEqual(self.render()[0], 400)
        self.graph.pdf_status = 404
        self.assertEqual(self.render()[0], 404)
