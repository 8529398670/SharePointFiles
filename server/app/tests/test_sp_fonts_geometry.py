"""The pure parts of reading a .pptx's look: embedded fonts unpacked to TrueType
(sharepointfiles.eot) and shape outlines as SVG paths (sharepointfiles.geometry)."""
from __future__ import annotations

import os
import struct
import unittest
import xml.etree.ElementTree as ET

import app.sp  # noqa: F401  (puts the sharepointfiles package on the path)
from sharepointfiles import eot, geometry

from app.routes.sharepoint import media_part

FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures")
A = "http://schemas.openxmlformats.org/drawingml/2006/main"


def tables(font: bytes) -> dict[str, tuple[int, int, int]]:
    """{tag: (checksum, offset, length)} from a font's table directory."""
    n = struct.unpack(">H", font[4:6])[0]
    out = {}
    for i in range(n):
        tag, checksum, offset, length = struct.unpack(">4sIII", font[12 + 16 * i:28 + 16 * i])
        out[tag.decode("latin-1")] = (checksum, offset, length)
    return out


class EotTest(unittest.TestCase):
    def setUp(self) -> None:
        with open(os.path.join(FIXTURES, "atkinson-subset.fntdata"), "rb") as f:
            self.eot = f.read()

    def test_header(self) -> None:
        self.assertTrue(eot.is_eot(self.eot))
        info = eot.eot_info(self.eot)
        self.assertEqual(info["family"], "Atkinson Hyperlegible Next")
        self.assertTrue(info["compressed"])

    def test_unpacks_to_a_valid_truetype(self) -> None:
        font = eot.to_ttf(self.eot, "ppt/fonts/font1.fntdata")
        self.assertEqual(font[:4], b"\x00\x01\x00\x00")
        found = tables(font)
        self.assertEqual(list(found), sorted(found))
        for tag in ("cmap", "glyf", "head", "hhea", "hmtx", "loca", "maxp", "name", "post"):
            self.assertIn(tag, found)
        for tag, (checksum, offset, length) in found.items():
            self.assertEqual(offset % 4, 0)
            data = bytearray(font[offset:offset + length])
            if tag == "head":
                data[8:12] = b"\0\0\0\0"
            self.assertEqual(eot._checksum(bytes(data)), checksum, tag)
        self.assertEqual(eot._checksum(font), 0xB1B0AFBA)
        _, head_at, _ = found["head"]
        long_loca = struct.unpack(">h", font[head_at + 50:head_at + 52])[0]
        n_glyphs = struct.unpack(">H", font[found["maxp"][1] + 4:found["maxp"][1] + 6])[0]
        self.assertEqual(n_glyphs, 392)
        _, loca_at, loca_len = found["loca"]
        self.assertEqual(loca_len, (n_glyphs + 1) * (4 if long_loca else 2))
        last = struct.unpack(">I" if long_loca else ">H", font[loca_at + loca_len - (4 if long_loca else 2):loca_at + loca_len])[0]
        self.assertEqual(last * (1 if long_loca else 2), found["glyf"][2])

    def test_plain_and_obfuscated(self) -> None:
        font = eot.to_ttf(self.eot)
        self.assertIs(eot.to_ttf(font), font)
        name = "word/fonts/{01234567-89AB-CDEF-0123-456789ABCDEF}.odttf"
        key = bytes.fromhex("0123456789ABCDEF0123456789ABCDEF")[::-1]
        hidden = bytes(b ^ key[i % 16] for i, b in enumerate(font[:32])) + font[32:]
        self.assertEqual(eot.to_ttf(hidden, name), font)
        with self.assertRaises(eot.FontError):
            eot.to_ttf(b"not a font at all", "ppt/fonts/font1.fntdata")

    def test_media_part(self) -> None:
        part = media_part("ppt/fonts/font1.fntdata", self.eot, True)
        self.assertEqual((part.content_type, part.decoded_from), ("font/ttf", "eot-mtx"))
        raw = media_part("ppt/fonts/font1.fntdata", self.eot, False)
        self.assertEqual(raw.size, len(self.eot))


def preset(name: str, **adjust: int) -> ET.Element:
    el = ET.Element(f"{{{A}}}prstGeom", prst=name)
    av = ET.SubElement(el, f"{{{A}}}avLst")
    for k, v in adjust.items():
        ET.SubElement(av, f"{{{A}}}gd", name=k, fmla=f"val {v}")
    return el


class GeometryTest(unittest.TestCase):
    def test_every_preset_draws(self) -> None:
        for name in geometry.presets():
            with self.subTest(name):
                out = geometry.outline(preset(name), 1000000, 700000, 1e-4)
                self.assertTrue(out and out.get("path_svg"), name)

    def test_round_rect_corner(self) -> None:
        out = geometry.outline(preset("roundRect"), 1000, 500)
        # The default adj 16667 is a radius of 16.667% of the shorter side.
        self.assertTrue(out["path_svg"].startswith("M0 83.33 A83.33 83.33 0 0 1 83.33 0 L916.6"))
        out = geometry.outline(preset("roundRect", adj=50000), 1000, 500)
        self.assertEqual(out["adjust"], {"adj": 50000})
        self.assertIn("A250 250", out["path_svg"])

    def test_callout_tail(self) -> None:
        out = geometry.outline(preset("wedgeRoundRectCallout", adj1=-20833, adj2=62500), 1000, 500)
        # The tail's tip is adj1 and adj2 (100000ths of the box) from the centre.
        self.assertIn("L291.67 562.5", out["path_svg"])

    def test_pie_and_ellipse_arcs(self) -> None:
        out = geometry.outline(preset("ellipse"), 200, 100)
        self.assertEqual(out["path_svg"], "M0 50 A100 50 0 0 1 100 0 A100 50 0 0 1 200 50 A100 50 0 0 1 100 100 A100 50 0 0 1 0 50 Z")
        # A pie's ends sit where the guides put them, on an ellipse too.
        out = geometry.outline(preset("pie", adj1=0, adj2=5400000), 200, 100)
        self.assertTrue(out["path_svg"].startswith("M200 50 A100 50 0 0 1 100 100 L100 50 Z"), out["path_svg"])

    def test_shaded_parts(self) -> None:
        out = geometry.outline(preset("can"), 1000, 1000)
        self.assertEqual([p["fill"] for p in out["paths"]], ["norm", "lighten", "none"])

    def test_custom_geometry(self) -> None:
        cust = ET.fromstring(
            f'<a:custGeom xmlns:a="{A}"><a:avLst/><a:gdLst/><a:pathLst><a:path w="100" h="100">'
            '<a:moveTo><a:pt x="0" y="100"/></a:moveTo><a:lnTo><a:pt x="50" y="0"/></a:lnTo>'
            '<a:lnTo><a:pt x="100" y="100"/></a:lnTo><a:close/></a:path></a:pathLst></a:custGeom>')
        out = geometry.outline(cust, 400, 200)
        self.assertEqual(out["path_svg"], "M0 200 L200 0 L400 200 Z")

    def test_unknown_preset(self) -> None:
        self.assertIsNone(geometry.outline(preset("noSuchShape"), 10, 10))


if __name__ == "__main__":
    unittest.main()
