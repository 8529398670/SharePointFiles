"""The SharePoint file routes an agent copies a deck with: sp_read_pptx (text
and layout), sp_download_url, sp_pptx_media, change detection by ctag, and this
server's own links as targets. Graph and the range reads of the pre-
authenticated download address are faked; the .pptx is app/tests/pptx_fixture.py."""
from __future__ import annotations

import base64
import io
import json
import re
import zipfile
from typing import Any
from unittest import mock

import requests

from app.core import logs
from app.models import ms_accounts
from app.routes import sharepoint
from app.routes.sp_helpers import scrub
from app.tests import pptx_fixture
from app.tests.route_support import RoutesTestCase
from sharepointfiles.pptx_layout import index_from_zip as layout_index

DECK = pptx_fixture.build()
DOWNLOAD = "https://contoso.sharepoint.com/_layouts/15/download.aspx?UniqueId=abc&tempauth=SECRET"
DRIVE, ITEM, FOLDER = "b!drive", "01DECK", "01FOLDER"
CTAG = '"c:{DECK},3"'


def http_error(status: int) -> requests.HTTPError:
    response = requests.Response()
    response.status_code = status
    return requests.HTTPError(f"{status} Client Error", response=response)


class FakeGraph:
    def __init__(self) -> None:
        self.items = {
            ITEM: {
                "id": ITEM, "name": "New.pptx", "size": len(DECK), "eTag": '"{DECK},3"', "cTag": CTAG,
                "lastModifiedDateTime": "2026-12-01T09:30:00Z", "webUrl": "https://contoso.sharepoint.com/x/New.pptx",
                "file": {"mimeType": "application/vnd.openxmlformats-officedocument.presentationml.presentation"},
                "parentReference": {"driveId": DRIVE, "path": f"/drives/{DRIVE}/root:/Decks"},
                "@microsoft.graph.downloadUrl": DOWNLOAD,
            },
            FOLDER: {"id": FOLDER, "name": "Decks", "size": 0, "folder": {"childCount": 1},
                     "parentReference": {"driveId": DRIVE, "path": f"/drives/{DRIVE}/root:"}},
        }
        self.calls: list[str] = []

    def get(self, url: str) -> dict[str, Any]:
        self.calls.append(url)
        found = re.fullmatch(r"/drives/([^/]+)/items/([^/?]+)(\?(.*))?", url)
        if found and found.group(1) == DRIVE and found.group(2) in self.items:
            item = dict(self.items[found.group(2)])
            if found.group(4):  # $select leaves the download address out, as Graph does
                item.pop("@microsoft.graph.downloadUrl", None)
            return item
        raise http_error(404)


class FakeRange:
    """Stands in for requests where pptx.py fetches byte ranges of DOWNLOAD."""

    def __init__(self) -> None:
        self.ranges: list[tuple[int, int]] = []

    def Session(self) -> FakeRange:  # noqa: N802 -- the name requests uses
        return self

    def get(self, url: str, headers: dict[str, str], timeout: int) -> Any:
        assert url == DOWNLOAD, url
        start, end = map(int, re.fullmatch(r"bytes=(\d+)-(\d+)", headers["Range"]).groups())
        self.ranges.append((start, end))
        response = requests.Response()
        response.status_code = 206
        response._content = DECK[start:end + 1]
        return response


class SharePointPptxTest(RoutesTestCase):
    def setUp(self) -> None:
        super().setUp()
        ms_accounts.save_login(self.store, "school", "refresh", "me@school.edu", None, "import")
        self.graph = FakeGraph()
        sp = self.app.state.sharepoint
        sp.graph = lambda name: self.graph
        self.fetch = FakeRange()
        patcher = mock.patch("sharepointfiles.pptx.requests", self.fetch)
        patcher.start()
        self.addCleanup(patcher.stop)

    def get(self, path: str, **query: str) -> tuple[int, Any]:
        qs = "&".join(f"{k}={requests.utils.quote(v, safe='')}" for k, v in query.items())
        return self.call("GET", f"{path}?{qs}", key=self.user_key)

    def ids(self, **more: str) -> dict[str, str]:
        return {"drive_id": DRIVE, "item_id": ITEM, "account": "school", **more}

    def media_span(self) -> tuple[int, int]:
        info = zipfile.ZipFile(io.BytesIO(DECK)).getinfo("ppt/media/image1.png")
        return info.header_offset + 30 + len(info.filename), info.header_offset + 30 + len(info.filename) + info.compress_size

    def assert_no_media_fetched(self) -> None:
        start, end = self.media_span()
        for a, b in self.fetch.ranges:
            self.assertFalse(a <= start + 1000 and b >= end - 1000, f"range {a}-{b} covers the picture's bytes")

    # --- text mode ------------------------------------------------------------

    def test_text_mode_keeps_its_shape_and_empty_table_cells(self) -> None:
        status, body = self.get("/api/sp/pptx", **self.ids())
        self.assertEqual(status, 200, body)
        self.assertEqual([s["number"] for s in body["slides"]], [1, 2, 3])
        self.assertEqual(set(body["slides"][0]), {"number", "id", "paragraphs"})
        self.assertEqual([s["id"] for s in body["slides"]], [256, 257, 258])
        self.assertEqual(body["slides"][0]["paragraphs"], ["Quarterly results", "Connected devices1"])
        # 3 columns: the blank Q1 cell of "North" keeps its place.
        self.assertEqual(body["slides"][1]["paragraphs"], ["Region", "Q1", "Total", "North", "", "12"])
        self.assertEqual(body["slides"][2]["paragraphs"], [])
        self.assertEqual((body["size"], body["ctag"], body["modified"][:10]), (len(DECK), CTAG, "2026-12-01"))
        self.assertTrue(body["etag"])
        self.assertNotIn("unchanged", body)
        self.assert_no_media_fetched()

    # --- layout mode ----------------------------------------------------------

    def test_layout_mode(self) -> None:
        status, body = self.get("/api/sp/pptx", **self.ids(detail="layout"))
        self.assertEqual(status, 200, body)
        self.assert_no_media_fetched()
        self.assertEqual(body["slide_size"], {"width": 12192000, "height": 6858000, "width_px": 1920, "height_px": 1080.0})
        self.assertEqual(body["theme"]["fonts"]["major"]["latin"], "Georgia")
        self.assertEqual(body["theme"]["fonts"]["minor"]["latin"], "Calibri")
        self.assertEqual(len(body["theme"]["colors"]), 12)
        self.assertEqual(body["theme"]["colors"]["accent1"], "#4472C4")
        self.assertEqual(body["embedded_fonts"], [{"typeface": "Lato", "parts": {"regular": "ppt/fonts/font1.fntdata"}}])

        one, two, three = body["slides"]
        self.assertEqual([s["id"] for s in body["slides"]], [256, 257, 258])
        self.assertEqual(len({s["hash"] for s in body["slides"]}), 3)
        self.assertEqual(len(body["theme_hash"]), 16)
        self.assertEqual((one["layout"], one["hidden"], one["notes"]), ("Title Only", False, "Say hello"))
        self.assertEqual(one["background"], {"type": "solid", "color": "#FAFAFA", "source": "slide"})
        title, box = one["shapes"]
        # The title has no position of its own: it is the master's placeholder's.
        self.assertEqual(title["kind"], "text")
        self.assertEqual(title["placeholder"], "title")
        self.assertEqual((title["box"]["x"], title["box"]["y"], title["box"]["x_px"]), (838200, 365125, 132.0))
        title_run = title["paragraphs"][0]["runs"][0]
        self.assertEqual((title_run["font"], title_run["size_pt"], title_run["color"]), ("Georgia", 44.0, "#1F2937"))
        self.assertEqual(title["text_frame"]["anchor"], "middle")

        self.assertEqual((box["rotation"], box["geometry"]), (90.0, "rect"))
        self.assertEqual(box["path_svg"], "M0 0 L720 0 L720 144 L0 144 Z")
        self.assertNotIn("adjust", box)
        self.assertEqual(box["fill"], {"type": "solid", "color": "#ED7D31"})
        self.assertEqual(box["line"], {"type": "solid", "color": "#00FF00", "width_pt": 1.0})
        self.assertEqual(box["box"]["width_px"], 720.0)
        para = box["paragraphs"][0]
        self.assertEqual(para["alignment"], "center")
        explicit, sup = para["runs"]
        self.assertEqual((explicit["text"], explicit["font"], explicit["size_pt"], explicit["bold"], explicit["color"]),
                         ("Connected devices", "Courier New", 24.0, True, "#FF0000"))
        self.assertEqual((sup["text"], sup["baseline"], sup["script"]), ("1", 30.0, "super"))
        self.assertNotIn("script", explicit)

        self.assertTrue(two["hidden"])
        # The layout's accent1 at 20% lightness 80%, as PowerPoint shows it.
        self.assertEqual(two["background"], {"type": "solid", "color": "#DAE3F3", "source": "layout"})
        table = two["shapes"][0]
        self.assertEqual(table["kind"], "table")
        self.assertEqual(table["table"]["column_widths"], [2032000] * 3)
        self.assertEqual(table["table"]["flags"], ["firstRow", "bandRow"])
        rows = [[cell["text"] for cell in row["cells"]] for row in table["table"]["rows"]]
        self.assertEqual(rows, [["Region", "Q1", "Total"], ["North", "", "12"]])
        self.assertEqual(table["table"]["rows"][1]["cells"][1]["grid_span"], 1)

        self.assertEqual(three["paragraphs"], [])
        picture, = three["shapes"]
        self.assertEqual(picture["kind"], "picture")
        self.assertEqual((picture["image_part"], picture["content_type"], picture["alt_text"]),
                         ("ppt/media/image1.png", "image/png", "A chart"))
        self.assertEqual(picture["size"], zipfile.ZipFile(io.BytesIO(DECK)).getinfo("ppt/media/image1.png").file_size)
        info = zipfile.ZipFile(io.BytesIO(DECK)).getinfo("ppt/media/image1.png")
        self.assertEqual(picture["hash"], f"{info.CRC:08x}-{info.file_size}")
        self.assertEqual(picture["crop"], {"left": 10.0, "top": 0.0, "right": 5.0, "bottom": 0.0})

    # --- index, slides=, hashes -----------------------------------------------

    def test_index_mode(self) -> None:
        status, body = self.get("/api/sp/pptx", **self.ids(detail="index"))
        self.assertEqual(status, 200, body)
        self.assert_no_media_fetched()
        self.assertEqual([(s["number"], s["id"], s["part"], s["title"], s["hidden"]) for s in body["slides"]], [
            (1, 256, "ppt/slides/slide1.xml", "Quarterly results", False),
            (2, 257, "ppt/slides/slide2.xml", "", True),
            (3, 258, "ppt/slides/slide3.xml", "", False)])
        self.assertTrue(all(re.fullmatch(r"[0-9a-f]{16}", s["hash"]) for s in body["slides"]))
        self.assertEqual(len({s["hash"] for s in body["slides"]}), 3)
        self.assertEqual(set(body["slides"][0]), {"number", "id", "part", "title", "hash", "hidden"})
        self.assertEqual(body["slide_size"]["width"], 12192000)
        self.assertEqual(len(body["theme_hash"]), 16)
        self.assertNotIn("theme", body)
        full = self.get("/api/sp/pptx", **self.ids(detail="layout"))[1]
        self.assertEqual([s["hash"] for s in body["slides"]], [s["hash"] for s in full["slides"]])
        self.assertEqual(body["theme_hash"], full["theme_hash"])

    def test_slides_filter(self) -> None:
        for detail in ("text", "layout"):
            status, body = self.get("/api/sp/pptx", **self.ids(detail=detail, slides="id:258, 1"))
            self.assertEqual(status, 200, body)
            self.assertEqual([s["id"] for s in body["slides"]], [256, 258], detail)
            if detail == "layout":
                self.assertEqual([s["number"] for s in body["slides"]], [1, 3])
                self.assertEqual(body["slides"][0]["shapes"][0]["placeholder"], "title")
                self.assertEqual(body["slides"][1]["shapes"][0]["image_part"], "ppt/media/image1.png")
                self.assertEqual(len(body["theme_hash"]), 16)
                self.assertEqual(body["theme"]["fonts"]["major"]["latin"], "Georgia")
                self.assertEqual(len(body["embedded_fonts"]), 1)
            self.assert_no_media_fetched()
        full = self.get("/api/sp/pptx", **self.ids(detail="layout"))[1]
        one = self.get("/api/sp/pptx", **self.ids(detail="layout", slides="2"))[1]
        self.assertEqual(one["slides"], [full["slides"][1]])
        self.assertEqual(one["theme_hash"], full["theme_hash"])

    def test_slides_filter_prefetches_only_what_it_needs(self) -> None:
        from sharepointfiles import pptx_layout

        def names(**query: str) -> set[str]:
            seen: set[str] = set()
            real = pptx_layout.prefetch_entries
            with mock.patch.object(pptx_layout, "prefetch_entries", lambda z, raw, ns: (seen.update(ns), real(z, raw, ns))[1]):
                self.assertEqual(self.get("/api/sp/pptx", **self.ids(**query))[0], 200)
            return seen

        some = names(detail="layout", slides="id:257")
        self.assertIn("ppt/slides/slide2.xml", some)
        self.assertIn("ppt/slideLayouts/slideLayout1.xml", some)
        self.assertIn("ppt/theme/theme1.xml", some)
        self.assertFalse({"ppt/slides/slide1.xml", "ppt/slides/slide3.xml", "ppt/notesSlides/notesSlide1.xml"} & some)
        self.assertIn("ppt/notesSlides/notesSlide1.xml", names(detail="layout", slides="1"))
        index = names(detail="index")
        self.assertIn("ppt/slides/slide3.xml", index)
        self.assertFalse({"ppt/theme/theme1.xml", "ppt/slideLayouts/slideLayout1.xml", "ppt/slideMasters/slideMaster1.xml"} & index)

    def test_slides_filter_refusals(self) -> None:
        for bad in ("id:999", "9", "1,id:5", "x", "id:", "1,,2"):
            for detail in ("text", "layout"):
                status, body = self.get("/api/sp/pptx", **self.ids(detail=detail, slides=bad))
                self.assertEqual(status, 400, (bad, detail, body))
        status, body = self.get("/api/sp/pptx", **self.ids(slides="id:999,9"))
        self.assertIn("id:999", body["error"])
        self.assertIn("9", body["error"])

    def test_editing_one_slide_changes_only_its_hash(self) -> None:
        def index(deck: bytes) -> dict[str, Any]:
            return layout_index(zipfile.ZipFile(io.BytesIO(deck)))

        before, after = index(DECK), index(pptx_fixture.build(title="Annual results"))
        self.assertEqual(before["theme_hash"], after["theme_hash"])
        same = [a["hash"] == b["hash"] for a, b in zip(before["slides"], after["slides"])]
        self.assertEqual(same, [False, True, True])
        self.assertEqual(after["slides"][0]["title"], "Annual results")

    # --- change detection -----------------------------------------------------

    def test_if_none_match_short_circuits(self) -> None:
        for path in ("/api/sp/pptx", "/api/sp/download"):
            status, body = self.get(path, **self.ids(if_none_match=CTAG))
            self.assertEqual(status, 200, body)
            self.assertTrue(body["unchanged"])
            self.assertEqual(body["ctag"], CTAG)
            self.assertNotIn("slides", body)
            self.assertNotIn("download_url", body)
        self.assertEqual(self.fetch.ranges, [], "nothing is read from the file")
        # A different ctag reads as usual.
        status, body = self.get("/api/sp/pptx", **self.ids(if_none_match='"c:{DECK},2"'))
        self.assertEqual(status, 200)
        self.assertEqual(len(body["slides"]), 3)

    def test_get_item_has_change_fields(self) -> None:
        status, body = self.get("/api/sp/item", target=f"http://testserver/api/sp/pptx?drive_id={DRIVE}&item_id={ITEM}&account=school")
        self.assertEqual(status, 200, body)
        self.assertEqual((body["name"], body["ctag"], body["size"]), ("New.pptx", CTAG, len(DECK)))
        self.assertTrue(body["etag"])

    # --- download ---------------------------------------------------------------

    def test_download_url(self) -> None:
        status, body = self.get("/api/sp/download", **self.ids())
        self.assertEqual(status, 200, body)
        self.assertEqual(body["download_url"], DOWNLOAD)
        self.assertEqual(body["expires_in_seconds"], 3600)
        self.assertEqual((body["name"], body["size"], body["ctag"]), ("New.pptx", len(DECK), CTAG))
        self.assertTrue(body["mime_type"].endswith("presentation"))

        status, body = self.get("/api/sp/download", drive_id=DRIVE, item_id=FOLDER, account="school")
        self.assertEqual(status, 400)
        self.assertIn("folder", body["error"])

    def test_download_url_never_reaches_the_log(self) -> None:
        self.assertNotIn("SECRET", logs.redact("/x", "tempauth=SECRET&a=1"))
        error = requests.HTTPError(f"403 Client Error: Forbidden for url: {DOWNLOAD}")
        self.assertNotIn("SECRET", scrub(str(error)))
        self.assertIn("download.aspx", scrub(str(error)))

    # --- media ------------------------------------------------------------------

    def test_media_parts(self) -> None:
        status, body = self.get("/api/sp/pptx/media", **self.ids(parts="ppt/media/image1.png, ppt/fonts/font1.fntdata"))
        self.assertEqual(status, 200, body)
        image, font = body["parts"]
        z = zipfile.ZipFile(io.BytesIO(DECK))
        self.assertEqual(base64.b64decode(image["data_base64"]), z.read("ppt/media/image1.png"))
        self.assertEqual(image["content_type"], "image/png")
        self.assertEqual(base64.b64decode(font["data_base64"]), pptx_fixture.FONT)
        self.assertEqual(body["total_bytes"], image["size"] + font["size"])

    def test_media_fonts_ttf(self) -> None:
        status, body = self.get("/api/sp/pptx/media", **self.ids(parts="ppt/media/image1.png,ppt/fonts/font1.fntdata", fonts="ttf"))
        self.assertEqual(status, 200, body)
        image, font = body["parts"]
        self.assertEqual(image["content_type"], "image/png")
        self.assertNotIn("decoded_from", image)
        # The fixture's font is not a font: it comes back as stored, saying why.
        self.assertEqual(base64.b64decode(font["data_base64"]), pptx_fixture.FONT)
        self.assertIn("decode_error", font)
        status, body = self.get("/api/sp/pptx/media", **self.ids(parts="ppt/fonts/font1.fntdata", fonts="woff"))
        self.assertEqual(status, 400, body)

    def test_media_refusals(self) -> None:
        status, body = self.get("/api/sp/pptx/media", **self.ids(parts="ppt/media/nope.png"))
        self.assertEqual(status, 400)
        self.assertIn("ppt/media/nope.png", body["error"])
        with mock.patch.object(sharepoint, "MEDIA_MAX_BYTES", 1000):
            status, body = self.get("/api/sp/pptx/media", **self.ids(parts="ppt/media/image1.png"))
        self.assertEqual(status, 400)
        self.assertIn("1000-byte limit", body["error"])
        self.assert_no_media_fetched()  # refused from the zip's directory alone
        status, body = self.get("/api/sp/pptx/media", **self.ids())
        self.assertEqual(status, 400)

    # --- targets ----------------------------------------------------------------

    def test_own_link_as_target(self) -> None:
        link = f"http://testserver/api/sp/pptx?drive_id={requests.utils.quote(DRIVE)}&item_id={ITEM}&account=school"
        status, body = self.get("/api/sp/pptx", target=link)
        self.assertEqual(status, 200, body)
        self.assertEqual(body["item_id"], ITEM)
        self.assertNotIn("/shares/", " ".join(self.graph.calls))

    def test_foreign_address_error_says_what_to_do(self) -> None:
        link = f"https://elsewhere.example.com/api/sp/pptx?drive_id={DRIVE}&item_id={ITEM}"
        status, body = self.get("/api/sp/item", target=link)
        self.assertEqual(status, 404, body)
        self.assertIn("tried", body["error"])
        self.assertIn("school", body["error"])
        self.assertIn("drive_id and item_id", body["error"])
        self.assertTrue(any("/shares/" in call for call in self.graph.calls))

    # --- MCP --------------------------------------------------------------------

    def test_mcp_tools(self) -> None:
        def tool(name: str, **arguments: Any) -> dict[str, Any]:
            message = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": arguments}}
            response = self.client.post("/mcp", headers={"authorization": "Bearer " + self.user_key,
                                                          "content-type": "application/json"}, content=json.dumps(message))
            self.assertEqual(response.status_code, 200, response.text)
            result = response.json()["result"]
            self.assertFalse(result.get("isError"), result)
            return result["structuredContent"] if "structuredContent" in result else json.loads(result["content"][0]["text"])

        self.assertTrue(tool("sp_read_pptx", **self.ids(if_none_match=CTAG))["unchanged"])
        self.assertEqual(tool("sp_download_url", **self.ids())["download_url"], DOWNLOAD)
        self.assertEqual(tool("sp_read_pptx", **self.ids(detail="layout"))["slides"][2]["shapes"][0]["image_part"],
                         "ppt/media/image1.png")
        self.assertEqual(tool("sp_pptx_media", **self.ids(parts="ppt/fonts/font1.fntdata"))["parts"][0]["size"],
                         len(pptx_fixture.FONT))


if __name__ == "__main__":
    import unittest

    unittest.main()
