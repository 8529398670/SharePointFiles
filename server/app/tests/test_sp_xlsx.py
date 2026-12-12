"""sp_read_xlsx: sheets, cells (values, formulas, notes, merges), ranges,
truncation and Markdown. Graph and the range reads are faked; the .xlsx is
app/tests/xlsx_fixture.py."""
from __future__ import annotations

import unittest
from typing import Any
from unittest import mock

import requests

from app.models import ms_accounts
from app.tests import xlsx_fixture
from app.tests.route_support import RoutesTestCase
from app.tests.test_sp_docx import FakeDocRange
from app.tests.test_sp_pptx import DRIVE, FOLDER, ITEM, FakeGraph
from sharepointfiles import xlsx

CTAG = '"c:{BOOK},1"'
FORMULAS = {"C2": "=B2*2", "C3": "=B3*2", "C4": "=B4*2", "D4": '=A4&"!"', "E2": "=$B$2+B2", "E3": "=$B$2+B3"}


class SharePointXlsxTest(RoutesTestCase):
    def setUp(self) -> None:
        super().setUp()
        ms_accounts.save_login(self.store, "school", "refresh", "me@school.edu", None, "import")
        self.graph = FakeGraph()
        self.fetch = FakeDocRange(b"")
        self.use(xlsx_fixture.build())
        self.app.state.sharepoints.for_store(self.store).graph = lambda name: self.graph
        patcher = mock.patch("sharepointfiles.pptx.requests", self.fetch)
        patcher.start()
        self.addCleanup(patcher.stop)

    def use(self, data: bytes, name: str = "Sales.xlsx") -> None:
        self.fetch.data = data
        self.graph.items[ITEM].update(name=name, size=len(data), cTag=CTAG)

    def read(self, **query: str) -> tuple[int, Any]:
        query = {"drive_id": DRIVE, "item_id": ITEM, "account": "school", **query}
        qs = "&".join(f"{k}={requests.utils.quote(v, safe='')}" for k, v in query.items())
        return self.call("GET", f"/api/sp/xlsx?{qs}", key=self.user_key)

    def test_sheets_names_and_properties(self) -> None:
        status, body = self.read(detail="sheets")
        self.assertEqual(status, 200, body)
        self.assertNotIn("rows", body)
        data, hidden, chart = body["sheets"]
        self.assertEqual((data["name"], data["state"], data["kind"], data["dimension"]), ("Data", "visible", "worksheet", "A1:E6"))
        self.assertEqual(data["tables"], [{"name": "Sales", "range": "A1:C4", "columns": ["Region", "Q1", "Total"]}])
        self.assertEqual((hidden["state"], chart["kind"]), ("hidden", "chart"))
        self.assertNotIn("dimension", chart)
        self.assertEqual(body["names"], [{"name": "Local", "refers_to": "Data!$B$2", "sheet": "Data"},
                                         {"name": "Rates", "refers_to": "Data!$E$1:$E$3"}])
        self.assertEqual(body["properties"], {"title": "Sales 2026", "author": "Ann"})
        # The shared text is not read for the overview: broken shared text does not matter to it.
        self.use(xlsx_fixture.build(strings="<sst><si>"))
        self.assertEqual(self.read(detail="sheets")[0], 200)
        self.assertEqual(self.read()[0], 400)

    def test_sheet_hashes_follow_the_sheet(self) -> None:
        _, before = self.read(detail="sheets")
        self.use(xlsx_fixture.build(sheet1=xlsx_fixture.SHEET1.replace("<v>10</v>", "<v>11</v>")))
        _, after = self.read(detail="sheets")
        changed = [a["name"] for a, b in zip(before["sheets"], after["sheets"]) if a["hash"] != b["hash"]]
        self.assertEqual(changed, ["Data"])

    def test_values_formulas_notes_and_merges(self) -> None:
        status, body = self.read()
        self.assertEqual(status, 200, body)
        day = xlsx.Workbook.date_value(mock.Mock(date1904=False), xlsx_fixture.DATE1)
        self.assertEqual(day, "2025-12-09")
        self.assertEqual((body["sheet"], body["sheet_number"], body["range"], body["cell_count"]), ("Data", 1, "A1:E6", 20))
        self.assertEqual(body["rows"], [
            ["Region", "Q1", "Total", "When", None],
            ["North", 10, 20, day, 20],
            ["South", 7.25, 14.5, day + "T12:00:00", 17.25],   # E: a quoted "d" is not a date
            ["Inline", True, "#DIV/0!", "Inline!", None],
            [None, None, None, None, None],
            ["Biggest", None, 3, None, None]])                 # rich text without its phonetic guide
        self.assertEqual(body["formulas"], FORMULAS)
        self.assertEqual(body["comments"], {"B2": {"author": "Ann", "text": "Ann: Check this"}})
        self.assertEqual(body["merged"], ["A6:B6"])
        self.assertNotIn("truncated", body)

    def test_ranges_and_sheets(self) -> None:
        _, body = self.read(range="B2:C3")
        self.assertEqual((body["range"], body["rows"]), ("B2:C3", [[10, 20], [7.25, 14.5]]))
        self.assertEqual(body["formulas"], {"C2": "=B2*2", "C3": "=B3*2"})
        self.assertNotIn("merged", body)          # the read stopped before the sheet's end
        _, body = self.read(range="C:C")
        self.assertEqual(body["rows"], [["Total"], [20], [14.5], ["#DIV/0!"], [None], [3]])
        _, body = self.read(range="$A$4")
        self.assertEqual(body["rows"], [["Inline"]])
        _, body = self.read(range="A6:E")
        self.assertEqual((body["range"], body["merged"]), ("A6:C6", ["A6:B6"]))
        _, body = self.read(sheet="hidden")
        self.assertEqual((body["sheet"], body["rows"]), ("Hidden", [["secret"]]))
        _, body = self.read(sheet="2")
        self.assertEqual(body["sheet"], "Hidden")
        status, body = self.read(sheet="Nope")
        self.assertEqual(status, 400)
        self.assertIn("Data, Hidden, Chart1", body["error"])
        self.assertIn("sp_render", self.read(sheet="Chart1")[1]["error"])
        for bad in ("1A", "B2:A1", "A0", "XFE1", "A1:B2:C3"):
            self.assertEqual(self.read(range=bad)[0], 400, bad)
        _, body = self.read(range="G1:H5")
        self.assertEqual((body["range"], body["rows"], body["cell_count"]), ("", [], 0))

    def test_truncation_and_limits(self) -> None:
        status, body = self.read(max_cells="5")
        self.assertEqual(status, 200, body)
        self.assertTrue(body["truncated"])
        self.assertEqual((body["range"], body["next_range"], len(body["rows"])), ("A1:E2", "3:1048576", 2))
        self.assertNotIn("merged", body)
        _, rest = self.read(range=body["next_range"])
        self.assertEqual(rest["rows"][0][0], "South")
        _, part = self.read(range="B1:C", max_cells="3")
        self.assertEqual(part["next_range"], "B3:C")
        status, body = self.read(range="A1:E6", max_cells="5")
        self.assertEqual(status, 400)
        self.assertIn("max_cells", body["error"])
        self.assertEqual(self.read(max_cells="0")[0], 400)

    def test_markdown(self) -> None:
        _, body = self.read(detail="markdown", range="A1:C2")
        self.assertEqual(body["markdown"], "| | A | B | C |\n|---|---|---|---|\n| 1 | Region | Q1 | Total |\n| 2 | North | 10 | 20 |\n")
        self.assertNotIn("rows", body)

    def test_if_none_match_and_refusals(self) -> None:
        status, body = self.read(if_none_match=CTAG)
        self.assertEqual((status, body["unchanged"]), (200, True))
        self.assertEqual(self.fetch.ranges, [])
        for name in ("Old.xls", "Big.xlsb"):
            self.graph.items[ITEM]["name"] = name
            status, body = self.read()
            self.assertEqual(status, 400)
            self.assertIn("sp_render", body["error"])
        self.graph.items[ITEM]["name"] = "Notes.docx"
        self.assertEqual(self.read()[0], 400)
        self.assertEqual(self.read(item_id=FOLDER)[0], 400)
        self.use(b"not a zip at all" * 10)
        self.assertEqual(self.read()[0], 400)


class ShiftFormula(unittest.TestCase):
    def test_relative_refs_move_and_anchored_ones_stay(self) -> None:
        self.assertEqual(xlsx.shift_formula("SUM(A1:B2)*$C$1+C$1+$D1", 2, 1), "SUM(B3:C4)*$C$1+D$1+$D3")
        self.assertEqual(xlsx.shift_formula("'Sheet A1'!A1&\"A1\"", 1, 0), "'Sheet A1'!A2&\"A1\"")
        self.assertEqual(xlsx.shift_formula("LOG10(A1)+ATAN2(B1,C1)", 1, 0), "LOG10(A2)+ATAN2(B2,C2)")
        self.assertEqual(xlsx.shift_formula("A1", -1, 0), "#REF!")
