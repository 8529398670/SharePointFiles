"""sp_read_docx (text, markdown, outline, blocks=) and sp_media on a Word
document. Graph and the range reads are faked; the .docx is
app/tests/docx_fixture.py."""
from __future__ import annotations

import base64
import io
import zipfile
from typing import Any
from unittest import mock

import requests

from app.models import ms_accounts
from app.tests import docx_fixture
from app.tests.route_support import RoutesTestCase
from app.tests.test_sp_pptx import DOWNLOAD, DRIVE, FOLDER, ITEM, FakeGraph

CTAG = '"c:{DOC},1"'


class FakeDocRange:
    """Range reads of DOWNLOAD, answered from self.data."""

    def __init__(self, data: bytes) -> None:
        self.data = data
        self.ranges: list[tuple[int, int]] = []

    def Session(self) -> FakeDocRange:  # noqa: N802 -- the name requests uses
        return self

    def get(self, url: str, headers: dict[str, str], timeout: int) -> Any:
        assert url == DOWNLOAD, url
        start, end = map(int, headers["Range"].removeprefix("bytes=").split("-"))
        self.ranges.append((start, end))
        response = requests.Response()
        response.status_code = 206
        response._content = self.data[start:end + 1]
        return response


class SharePointDocxTest(RoutesTestCase):
    def setUp(self) -> None:
        super().setUp()
        ms_accounts.save_login(self.store, "school", "refresh", "me@school.edu", None, "import")
        self.graph = FakeGraph()
        self.use(docx_fixture.build())
        self.app.state.sharepoints.for_store(self.store).graph = lambda name: self.graph
        patcher = mock.patch("sharepointfiles.pptx.requests", self.fetch)
        patcher.start()
        self.addCleanup(patcher.stop)

    def use(self, data: bytes, name: str = "Report.docx") -> None:
        if not hasattr(self, "fetch"):
            self.fetch = FakeDocRange(data)
        self.fetch.data = data
        self.graph.items[ITEM].update(name=name, size=len(data), cTag=CTAG)

    def read(self, **query: str) -> tuple[int, Any]:
        query = {"drive_id": DRIVE, "item_id": ITEM, "account": "school", **query}
        qs = "&".join(f"{k}={requests.utils.quote(v, safe='')}" for k, v in query.items())
        return self.call("GET", f"/api/sp/docx?{qs}", key=self.user_key)

    def test_blocks_in_reading_order(self) -> None:
        status, body = self.read()
        self.assertEqual(status, 200, body)
        blocks = body["blocks"]
        self.assertEqual((body["block_count"], len(blocks), body["ctag"]), (14, 14, CTAG))
        self.assertEqual([b["number"] for b in blocks], list(range(1, 15)))
        self.assertEqual([(b.get("heading_level"), b.get("text")) for b in blocks if "heading_level" in b],
                         [(0, "Annual report"), (1, "Introduction"), (2, "Details")])
        intro = blocks[2]
        self.assertEqual(intro["text"], "This is important and strong, see the site.")
        self.assertEqual((intro["comments"], intro["notes"]), ([0], [{"kind": "footnote", "id": 1}]))
        self.assertNotIn("style", intro)          # Normal is left out
        self.assertEqual([(b["text"], b["list_kind"], b["list_level"], b["list_label"]) for b in blocks[3:8]], [
            ("First", "number", 0, "1."), ("Sub a", "number", 1, "a)"), ("Sub b", "number", 1, "b)"),
            ("Second", "number", 0, "2."), ("Point", "bullet", 0, "")])
        self.assertEqual(blocks[7]["style"], "List Bullet")   # its list comes from the style
        table = blocks[8]
        self.assertEqual((table["type"], table["style"]), ("table", "Table Grid"))
        self.assertEqual(table["rows"], [
            [{"text": "Region"}, {"text": "Q1"}, {"text": "Q2"}],
            [{"text": "North"}, {"text": "Both quarters", "col_span": 2}],
            [{"text": "", "merged_above": True}, {"text": ""}, {"text": "12"}]])
        # Tracked changes accepted; field codes dropped, their results kept.
        self.assertEqual(blocks[10]["text"], "Kept added page 3 at example")
        self.assertEqual(blocks[11]["images"], [
            {"part": "word/media/image1.png", "alt": "A chart", "width_px": 200, "height_px": 100}])
        # The text box follows its paragraph, once: the VML fallback is not read again.
        self.assertEqual((blocks[12]["text"], blocks[12]["text_box"]), ("Boxed", True))
        self.assertEqual(sum(b.get("text") == "Boxed" for b in blocks), 1)

    def test_notes_comments_headers_and_properties(self) -> None:
        _, body = self.read()
        self.assertEqual(body["footnotes"], [{"id": 1, "text": "A note."}])
        self.assertEqual(body["endnotes"], [])
        self.assertEqual(body["comments"], [
            {"id": 0, "text": "Check this", "author": "Ann", "initials": "AB", "date": "2026-12-01T10:00:00Z"}])
        self.assertEqual(body["headers"], [
            {"type": "header", "kind": "default", "part": "word/header1.xml", "text": "Confidential"}])
        self.assertEqual(body["properties"], {"title": "Annual report 2026", "author": "Ann",
                                              "last_modified_by": "Bo", "pages": 2, "words": 40})
        self.assertEqual(body["embedded_fonts"], [{"name": "Lato", "parts": {"regular": "word/fonts/font1.odttf"}}])

    def test_pictures_are_not_fetched(self) -> None:
        self.read()
        info = zipfile.ZipFile(io.BytesIO(self.fetch.data)).getinfo("word/media/image1.png")
        start = info.header_offset + 30 + len(info.filename)
        end = start + info.compress_size
        for a, b in self.fetch.ranges:
            self.assertFalse(a <= start + 1000 and b >= end - 1000, f"range {a}-{b} covers the picture's bytes")

    def test_markdown(self) -> None:
        status, body = self.read(detail="markdown")
        self.assertEqual(status, 200, body)
        md = body["markdown"]
        self.assertNotIn("blocks", body)
        for line in ("# Annual report", "# Introduction", "## Details",
                     "This is **important** and **strong**, see [the site](https://example.com/site).[^f1]",
                     "1. First\n   a) Sub a\n   b) Sub b\n2. Second\n- Point",
                     "| Region | Q1 | Q2 |\n|---|---|---|\n| North | Both quarters |  |\n|  |  | 12 |",
                     "Kept added page 3 at [example](https://example.com/x)",
                     "![A chart](word/media/image1.png)", "> Boxed", "[^f1]: A note."):
            self.assertIn(line, md)
        # Only the footnotes the chosen blocks cite.
        _, body = self.read(detail="markdown", blocks="10-")
        self.assertTrue(body["markdown"].startswith("## Details"))
        self.assertNotIn("[^f1]", body["markdown"])

    def test_outline_and_section_hashes(self) -> None:
        status, body = self.read(detail="outline")
        self.assertEqual(status, 200, body)
        self.assertNotIn("blocks", body)
        sections = body["sections"]
        self.assertEqual([(s["number"], s.get("level"), s["text"], s["blocks"]) for s in sections],
                         [(1, 0, "Annual report", "1-1"), (2, 1, "Introduction", "2-9"), (10, 2, "Details", "10-14")])
        self.use(docx_fixture.build("A different end."))
        _, again = self.read(detail="outline")
        changed = [a["text"] for a, b in zip(sections, again["sections"]) if a["hash"] != b["hash"]]
        self.assertEqual(changed, ["Details"])
        self.assertNotEqual(body["hash"], again["hash"])

    def test_blocks_selector(self) -> None:
        _, body = self.read(blocks="2-4,9")
        self.assertEqual([b["number"] for b in body["blocks"]], [2, 3, 4, 9])
        self.assertEqual(body["block_count"], 14)
        _, body = self.read(blocks="13-")
        self.assertEqual([b["number"] for b in body["blocks"]], [13, 14])
        for bad in ("x", "4-2", "0", "1,,2"):
            self.assertEqual(self.read(blocks=bad)[0], 400, bad)

    def test_if_none_match_and_refusals(self) -> None:
        status, body = self.read(if_none_match=CTAG)
        self.assertEqual((status, body["unchanged"]), (200, True))
        self.assertNotIn("blocks", body)
        self.assertEqual(self.fetch.ranges, [])
        self.graph.items[ITEM]["name"] = "Old.doc"
        status, body = self.read()
        self.assertEqual(status, 400)
        self.assertIn("sp_render", body["error"])
        self.graph.items[ITEM]["name"] = "Talk.pptx"
        self.assertEqual(self.read()[0], 400)
        self.assertEqual(self.read(item_id=FOLDER)[0], 400)
        self.use(b"not a zip at all" * 10)
        self.assertEqual(self.read()[0], 400)

    def test_media_reads_word_pictures_and_unscrambles_fonts(self) -> None:
        qs = f"drive_id={requests.utils.quote(DRIVE)}&item_id={ITEM}&account=school"
        status, body = self.call("GET", f"/api/sp/media?{qs}&parts=word/media/image1.png,word/fonts/font1.odttf&fonts=ttf",
                                 key=self.user_key)
        self.assertEqual(status, 200, body)
        picture, font = body["parts"]
        self.assertEqual(base64.b64decode(picture["data_base64"]), docx_fixture.PNG)
        self.assertEqual((font["content_type"], font["decoded_from"]), ("font/ttf", "odttf"))
        self.assertEqual(base64.b64decode(font["data_base64"]), docx_fixture.TTF)
