"""Read a Word document (.docx) in place: its text as blocks in reading order
(paragraphs with their style, heading level and list label, tables, text boxes),
its pictures, comments, footnotes, endnotes, headers and footers, or the same as
Markdown, or a small outline of its headings. Only the XML parts are fetched,
with HTTP Range reads; pictures and fonts are named here and fetched apart.

The text is the document as it reads with tracked changes accepted: deletions
are left out, insertions kept. Field codes are left out and their results kept.
"""
import hashlib
import json
import posixpath
import re
import xml.etree.ElementTree as ET

from .pptx import open_deck, prefetch_entries

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
WP = "{http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing}"
MC = "{http://schemas.openxmlformats.org/markup-compatibility/2006}"
V = "{urn:schemas-microsoft-com:vml}"
C = "{http://schemas.openxmlformats.org/drawingml/2006/chart}"
PKG_REL = "{http://schemas.openxmlformats.org/package/2006/relationships}"
DC = "{http://purl.org/dc/elements/1.1/}"
CP = "{http://schemas.openxmlformats.org/package/2006/metadata/core-properties}"
DCTERMS = "{http://purl.org/dc/terms/}"
EP = "{http://schemas.openxmlformats.org/officeDocument/2006/extended-properties}"

EXTENSIONS = (".docx", ".docm", ".dotx", ".dotm")
EMU_PER_PX = 9525
# Containers whose content reads as if they were not there.
TRANSPARENT = {"ins", "moveTo", "smartTag", "customXml", "sdt", "sdtContent", "fldSimple", "bdo", "dir"}
# Containers whose content is not part of the text as it reads.
DROPPED = {"del", "moveFrom", "sdtPr", "sdtEndPr", "rPr", "pPr", "customXmlPr", "smartTagPr"}


def _on(el, name):
    """A Word toggle property (<w:b/>, <w:b w:val="0"/>) under el: True, False, or None when absent."""
    if el is None:
        return None
    found = el.find(W + name)
    if found is None:
        return None
    return found.get(W + "val", "true").lower() not in ("0", "false", "off", "none")


def _val(el, path, attr="val"):
    found = el.find(path) if el is not None else None
    return found.get(W + attr) if found is not None else None


# --- the package -----------------------------------------------------------------------------


def _rels(z, part):
    """{rId: (target part or external address, type, external)} for a part."""
    folder, name = posixpath.split(part)
    rels_name = posixpath.join(folder, "_rels", name + ".rels")
    out = {}
    if rels_name not in z.namelist():
        return out
    for rel in ET.fromstring(z.read(rels_name)):
        target, external = rel.get("Target", ""), rel.get("TargetMode") == "External"
        if not external:
            target = target.lstrip("/") if target.startswith("/") else posixpath.normpath(posixpath.join(folder, target))
        out[rel.get("Id")] = (target, rel.get("Type", "").rsplit("/", 1)[-1], external)
    return out


def main_part(z):
    """The main document part, from the package's own rels (word/document.xml in practice)."""
    for target, kind, _ in _rels(z, "").values():
        if kind == "officeDocument":
            return target
    if "word/document.xml" in z.namelist():
        return "word/document.xml"
    raise KeyError("word/document.xml")


def _xml_parts(z):
    """Every XML part a reading may need: all of them but the glossary, which can be large."""
    return [n for n in z.namelist() if n.endswith((".xml", ".rels")) and not n.startswith("word/glossary/")
            and not n.startswith("customXml/")]


# --- styles and numbering ---------------------------------------------------------------------


class Styles:
    def __init__(self, root):
        self.by_id = {}
        self.default_para = None
        if root is None:
            return
        for s in root.iter(W + "style"):
            sid = s.get(W + "styleId")
            self.by_id[sid] = s
            if s.get(W + "type") == "paragraph" and _on_attr(s.get(W + "default")):
                self.default_para = sid

    def chain(self, sid):
        seen = []
        while sid and sid in self.by_id and sid not in seen:
            seen.append(sid)
            sid = _val(self.by_id[sid], W + "basedOn")
        return [self.by_id[s] for s in seen]

    def name(self, sid):
        style = self.by_id.get(sid)
        return _val(style, W + "name") or sid or "" if style is not None else sid or ""

    def first(self, sid, find):
        """The first value find(style) gives along the style's basedOn chain."""
        for style in self.chain(sid):
            got = find(style)
            if got is not None:
                return got
        return None


def _on_attr(value):
    return value is not None and value.lower() in ("1", "true", "on")


ROMAN = ((1000, "m"), (900, "cm"), (500, "d"), (400, "cd"), (100, "c"), (90, "xc"), (50, "l"), (40, "xl"),
         (10, "x"), (9, "ix"), (5, "v"), (4, "iv"), (1, "i"))


def _roman(n):
    out = ""
    for value, letters in ROMAN:
        while n >= value:
            out, n = out + letters, n - value
    return out


def _letters(n):
    # Word's letter numbering repeats the letter: a..z, aa..zz, aaa...
    return chr(ord("a") + (n - 1) % 26) * ((n - 1) // 26 + 1) if n > 0 else ""


def format_number(n, fmt):
    if fmt == "lowerLetter":
        return _letters(n)
    if fmt == "upperLetter":
        return _letters(n).upper()
    if fmt == "lowerRoman":
        return _roman(n)
    if fmt == "upperRoman":
        return _roman(n).upper()
    if fmt == "decimalZero":
        return f"{n:02d}"
    if fmt == "none":
        return ""
    return str(n)


class Numbering:
    """Lists: what level ilvl of numId looks like, and the running counters that make labels."""

    def __init__(self, root):
        self.abstract, self.nums, self.counters = {}, {}, {}
        if root is None:
            return
        for an in root.iter(W + "abstractNum"):
            levels = {}
            for lvl in an.iter(W + "lvl"):
                levels[int(lvl.get(W + "ilvl", "0"))] = {
                    "fmt": _val(lvl, W + "numFmt") or "decimal", "text": _val(lvl, W + "lvlText") or "",
                    "start": int(_val(lvl, W + "start") or 1)}
            self.abstract[an.get(W + "abstractNumId")] = levels
        for num in root.iter(W + "num"):
            starts = {}
            for override in num.iter(W + "lvlOverride"):
                start = _val(override, W + "startOverride")
                if start is not None:
                    starts[int(override.get(W + "ilvl", "0"))] = int(start)
            self.nums[num.get(W + "numId")] = (_val(num, W + "abstractNumId"), starts)

    def level(self, num_id, ilvl):
        abstract_id, starts = self.nums.get(num_id, (None, {}))
        lvl = dict(self.abstract.get(abstract_id, {}).get(ilvl) or {"fmt": "bullet", "text": "", "start": 1})
        if ilvl in starts:
            lvl["start"] = starts[ilvl]
        return abstract_id, lvl

    def label(self, num_id, ilvl):
        """(kind, label) for the next paragraph of this list at this level: kind is bullet or
        number; label is what Word draws, such as 1. or a) or 2.3 (a bullet's glyph is left out)."""
        abstract_id, lvl = self.level(num_id, ilvl)
        key = num_id
        counts = self.counters.setdefault(key, {})
        counts[ilvl] = counts.get(ilvl, lvl["start"] - 1) + 1
        for deeper in [k for k in counts if k > ilvl]:
            del counts[deeper]
        if lvl["fmt"] == "bullet":
            return "bullet", ""

        def fill(m):
            at = int(m.group(1)) - 1
            _, that = self.level(num_id, at)
            return format_number(counts.get(at, that["start"]), "decimal" if that["fmt"] == "bullet" else that["fmt"])

        return "number", re.sub(r"%(\d)", fill, lvl["text"]) or f"{counts[ilvl]}."


# --- reading a paragraph ----------------------------------------------------------------------


class Reader:
    """Turns one part's XML (the body, a header, a footnote) into blocks."""

    def __init__(self, z, part, styles, numbering, rels):
        self.z, self.part, self.styles, self.numbering, self.rels = z, part, styles, numbering, rels
        self.blocks = []

    # paragraphs ----------------------------------------------------------------

    def paragraph_style(self, p):
        p_pr = p.find(W + "pPr")
        return _val(p_pr, W + "pStyle") or self.styles.default_para

    def heading_level(self, p, sid):
        p_pr = p.find(W + "pPr")
        level = _val(p_pr, W + "outlineLvl")
        if level is None:
            level = self.styles.first(sid, lambda s: _val(s.find(W + "pPr"), W + "outlineLvl"))
        name = self.styles.name(sid).lower()
        if name == "title":
            return 0
        if level is None:
            found = re.fullmatch(r"heading\s*([1-9])", name)
            return int(found.group(1)) if found else None
        level = int(level)
        return level + 1 if level < 9 else None

    def list_info(self, p, sid):
        p_pr = p.find(W + "pPr")
        num_pr = p_pr.find(W + "numPr") if p_pr is not None else None
        num_id = _val(num_pr, W + "numId") if num_pr is not None else None
        ilvl = _val(num_pr, W + "ilvl") if num_pr is not None else None
        if num_id is None:
            num_id = self.styles.first(sid, lambda s: _val(s.find(W + "pPr"), f"{W}numPr/{W}numId"))
        if ilvl is None:
            ilvl = self.styles.first(sid, lambda s: _val(s.find(W + "pPr"), f"{W}numPr/{W}ilvl"))
        if not num_id or num_id == "0":
            return None
        ilvl = int(ilvl or 0)
        kind, label = self.numbering.label(num_id, ilvl)
        return {"list_level": ilvl, "list_kind": kind, "list_label": label, "list_id": int(num_id)}

    def paragraph(self, p, extra=None):
        sid = self.paragraph_style(p)
        state = {"pieces": [], "boxes": [], "images": [], "comments": [], "notes": [], "fields": []}
        self.inline(p, state, href=None, fmt={})
        pieces = _merge(state["pieces"])
        block = {"type": "paragraph", "text": "".join(x["text"] for x in pieces if "text" in x)}
        name = self.styles.name(sid) if sid else ""
        if name and name.lower() not in ("normal", "default paragraph font"):
            block["style"] = name
        level = self.heading_level(p, sid)
        if level is not None:
            block["heading_level"] = level
        info = self.list_info(p, sid)
        if info:
            block.update(info)
        align = _val(p.find(W + "pPr"), W + "jc")
        if align and align not in ("left", "start", "both"):
            block["align"] = {"center": "center", "right": "right", "end": "right"}.get(align, align)
        if state["images"]:
            block["images"] = state["images"]
        if state["comments"]:
            block["comments"] = list(dict.fromkeys(state["comments"]))
        if state["notes"]:
            block["notes"] = state["notes"]
        if extra:
            block.update(extra)
        block["_pieces"] = pieces
        self.blocks.append(block)
        for box in state["boxes"]:
            self.content(box, {"text_box": True})

    def inline(self, el, state, href, fmt):
        for child in el:
            tag = child.tag
            name = tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""
            ns = tag[:tag.index("}") + 1] if isinstance(tag, str) and tag.startswith("{") else ""
            if ns == MC and name == "AlternateContent":
                choice = child.find(MC + "Choice")
                self.inline(choice if choice is not None else child.find(MC + "Fallback") or [], state, href, fmt)
            elif ns != W:
                if ns == V:
                    self.vml(child, state)
                continue
            elif name == "r":
                self.run(child, state, self.current_href(state, href), fmt)
            elif name == "hyperlink":
                target = href
                rid = child.get(R + "id")
                if rid and rid in self.rels:
                    target = self.rels[rid][0]
                elif child.get(W + "anchor"):
                    target = "#" + child.get(W + "anchor")
                self.inline(child, state, target, fmt)
            elif name in ("commentRangeStart", "commentReference"):
                state["comments"].append(int(child.get(W + "id", "0")))
            elif name in TRANSPARENT:
                self.inline(child, state, href, fmt)
            elif name in DROPPED:
                continue

    def current_href(self, state, href):
        for field in reversed(state["fields"]):
            if field.get("href"):
                return field["href"]
        return href

    def run(self, r, state, href, fmt):
        r_pr = r.find(W + "rPr")
        style = _val(r_pr, W + "rStyle")
        look = {}
        for key, prop in (("bold", "b"), ("italic", "i"), ("strike", "strike")):
            on = _on(r_pr, prop)
            if on is None:
                on = self.styles.first(style, lambda s: _on(s.find(W + "rPr"), prop))
            if on:
                look[key] = True
        vert = _val(r_pr, W + "vertAlign")
        if vert in ("superscript", "subscript"):
            look[vert] = True
        for child in r:
            name = child.tag.rsplit("}", 1)[-1] if isinstance(child.tag, str) else ""
            in_field = any(f["phase"] == "code" for f in state["fields"])
            if name == "fldChar":
                kind = child.get(W + "fldCharType")
                if kind == "begin":
                    state["fields"].append({"phase": "code", "code": ""})
                elif kind == "separate" and state["fields"]:
                    field = state["fields"][-1]
                    field["phase"] = "result"
                    found = re.match(r'\s*HYPERLINK\s+(?:"([^"]*)"|(\S+))(?:.*?\\l\s+"([^"]*)")?', field["code"])
                    if found:
                        field["href"] = (found.group(1) or found.group(2) or "") + (
                            "#" + found.group(3) if found.group(3) else "")
                elif kind == "end" and state["fields"]:
                    state["fields"].pop()
                continue
            if name == "instrText":
                if state["fields"]:
                    state["fields"][-1]["code"] += child.text or ""
                continue
            if in_field:
                continue
            if name == "t":
                self.add(state, child.text or "", look, href)
            elif name == "tab" or name == "ptab":
                self.add(state, "\t", look, href)
            elif name in ("br", "cr"):
                self.add(state, "\n", look, href)
            elif name == "noBreakHyphen":
                self.add(state, "-", look, href)
            elif name in ("footnoteReference", "endnoteReference"):
                kind = "footnote" if name.startswith("foot") else "endnote"
                note_id = int(child.get(W + "id", "0"))
                state["notes"].append({"kind": kind, "id": note_id})
                state["pieces"].append({"note": f"{kind[0]}{note_id}"})
            elif name == "commentReference":
                state["comments"].append(int(child.get(W + "id", "0")))
            elif name == "drawing":
                self.drawing(child, state)
            elif name == "pict" or name == "object":
                self.vml(child, state)
            elif name == "AlternateContent" and child.tag.startswith(MC):
                choice = child.find(MC + "Choice")
                holder = choice if choice is not None else child.find(MC + "Fallback")
                if holder is not None:
                    fake = ET.Element(W + "r")
                    if r_pr is not None:
                        fake.append(r_pr)
                    fake.extend(list(holder))
                    self.run(fake, state, href, fmt)

    def add(self, state, text, look, href):
        piece = {"text": text, **look}
        if href:
            piece["href"] = href
        state["pieces"].append(piece)

    def image(self, state, rid, alt, cx, cy, title=""):
        target = self.rels.get(rid)
        if not target:
            return
        image = {"part": target[0]} if not target[2] else {"url": target[0]}
        if alt or title:
            image["alt"] = alt or title
        if cx and cy:
            image["width_px"] = round(int(cx) / EMU_PER_PX)
            image["height_px"] = round(int(cy) / EMU_PER_PX)
        state["images"].append(image)
        state["pieces"].append({"image": image})

    def drawing(self, drawing, state):
        for frame in list(drawing.iter(WP + "inline")) + list(drawing.iter(WP + "anchor")):
            doc_pr = frame.find(WP + "docPr")
            alt = doc_pr.get("descr", "") if doc_pr is not None else ""
            title = doc_pr.get("title", "") if doc_pr is not None else ""
            extent = frame.find(WP + "extent")
            cx, cy = (extent.get("cx"), extent.get("cy")) if extent is not None else (None, None)
            for blip in frame.iter(A + "blip"):
                rid = blip.get(R + "embed") or blip.get(R + "link")
                self.image(state, rid, alt, cx, cy, title)
            for chart in frame.iter(C + "chart"):
                target = self.rels.get(chart.get(R + "id"))
                if target:
                    image = {"chart": target[0]}
                    if alt or title:
                        image["alt"] = alt or title
                    state["images"].append(image)
                    state["pieces"].append({"image": image})
            for box in frame.iter(W + "txbxContent"):
                state["boxes"].append(box)

    def vml(self, el, state):
        for data in el.iter(V + "imagedata"):
            self.image(state, data.get(R + "id"), data.get(f"{{urn:schemas-microsoft-com:office:office}}title", ""),
                       None, None)
        for box in el.iter(W + "txbxContent"):
            state["boxes"].append(box)

    # blocks ---------------------------------------------------------------------

    def content(self, el, extra=None):
        """The block-level children of a body, cell, text box, header or note."""
        for child in el:
            tag = child.tag
            if tag == W + "p":
                self.paragraph(child, extra)
            elif tag == W + "tbl":
                self.table(child, extra)
            elif tag in (W + "sdt", W + "customXml", W + "ins", W + "moveTo"):
                self.content(child.find(W + "sdtContent") if tag == W + "sdt" and child.find(W + "sdtContent") is not None
                             else child, extra)
            elif tag == W + "sdtContent":
                self.content(child, extra)
            elif tag == MC + "AlternateContent":
                choice = child.find(MC + "Choice")
                self.content(choice if choice is not None else child.find(MC + "Fallback") or [], extra)

    def table(self, tbl, extra=None):
        rows = []
        for tr in tbl.findall(W + "tr"):
            cells = []
            for tc in _cells(tr):
                inner = Reader(self.z, self.part, self.styles, self.numbering, self.rels)
                inner.content(tc)
                texts, images = [], []
                for b in inner.blocks:
                    if b["type"] == "paragraph":
                        texts.append(_list_prefix(b) + b["text"])
                        images += b.get("images", [])
                    else:
                        texts += ["\t".join(c["text"] for c in row) for row in b["rows"]]
                cell = {"text": "\n".join(texts).strip("\n")}
                tc_pr = tc.find(W + "tcPr")
                span = _val(tc_pr, W + "gridSpan")
                if span and int(span) > 1:
                    cell["col_span"] = int(span)
                merge = tc_pr.find(W + "vMerge") if tc_pr is not None else None
                if merge is not None and merge.get(W + "val") != "restart":
                    cell["merged_above"] = True
                if images:
                    cell["images"] = images
                comments = [c for b in inner.blocks for c in b.get("comments", [])]
                if comments:
                    cell["comments"] = list(dict.fromkeys(comments))
                cells.append(cell)
            rows.append(cells)
        block = {"type": "table", "rows": rows}
        style = _val(tbl.find(W + "tblPr"), W + "tblStyle")
        if style:
            block["style"] = self.styles.name(style)
        if extra:
            block.update(extra)
        self.blocks.append(block)


def _cells(tr):
    for child in tr:
        if child.tag == W + "tc":
            yield child
        elif child.tag in (W + "sdt", W + "customXml"):
            yield from _cells(child.find(W + "sdtContent") if child.find(W + "sdtContent") is not None else child)


def _merge(pieces):
    """Neighbouring text pieces that look alike joined into one."""
    out = []
    for piece in pieces:
        if out and "text" in piece and "text" in out[-1] and \
                {k: v for k, v in piece.items() if k != "text"} == {k: v for k, v in out[-1].items() if k != "text"}:
            out[-1] = {**out[-1], "text": out[-1]["text"] + piece["text"]}
        else:
            out.append(piece)
    return out


def _list_prefix(block):
    if "list_kind" not in block:
        return ""
    return ("- " if block["list_kind"] == "bullet" else block["list_label"] + " ")


# --- notes, comments, headers, properties -------------------------------------------------------


def _note_blocks(z, part, tag, styles, numbering):
    if part not in z.namelist():
        return []
    rels = _rels(z, part)
    out = []
    for note in ET.fromstring(z.read(part)).iter(W + tag):
        if note.get(W + "type") in ("separator", "continuationSeparator", "continuationNotice"):
            continue
        reader = Reader(z, part, styles, numbering, rels)
        reader.content(note)
        entry = {"id": int(note.get(W + "id", "0")), "text": _blocks_text(reader.blocks)}
        if tag == "comment":
            entry["author"] = note.get(W + "author", "")
            if note.get(W + "initials"):
                entry["initials"] = note.get(W + "initials")
            if note.get(W + "date"):
                entry["date"] = note.get(W + "date")
        out.append(entry)
    return out


def _blocks_text(blocks):
    lines = []
    for b in blocks:
        if b["type"] == "paragraph":
            lines.append(_list_prefix(b) + b["text"])
        else:
            lines += ["\t".join(c["text"] for c in row) for row in b["rows"]]
    return "\n".join(lines).strip()


def _headers(z, main, body, styles, numbering, rels):
    """Each header and footer the sections use: kind (default, first, even), its part and text."""
    out, seen = [], set()
    for sect in body.iter(W + "sectPr"):
        for ref in list(sect.findall(W + "headerReference")) + list(sect.findall(W + "footerReference")):
            target = rels.get(ref.get(R + "id"))
            if not target or target[0] in seen or target[0] not in z.namelist():
                continue
            seen.add(target[0])
            reader = Reader(z, target[0], styles, numbering, _rels(z, target[0]))
            reader.content(ET.fromstring(z.read(target[0])))
            out.append({"type": "header" if ref.tag == W + "headerReference" else "footer",
                        "kind": ref.get(W + "type", "default"), "part": target[0],
                        "text": _blocks_text(reader.blocks)})
    return out


def _properties(z):
    props = {}
    if "docProps/core.xml" in z.namelist():
        core = ET.fromstring(z.read("docProps/core.xml"))
        for key, path in (("title", DC + "title"), ("subject", DC + "subject"), ("author", DC + "creator"),
                          ("last_modified_by", CP + "lastModifiedBy"), ("created", DCTERMS + "created"),
                          ("modified", DCTERMS + "modified")):
            el = core.find(path)
            if el is not None and (el.text or "").strip():
                props[key] = el.text.strip()
    if "docProps/app.xml" in z.namelist():
        app = ET.fromstring(z.read("docProps/app.xml"))
        for key, name in (("pages", "Pages"), ("words", "Words")):
            el = app.find(EP + name)
            if el is not None and (el.text or "").strip().isdigit():
                props[key] = int(el.text)
    return props


def embedded_fonts(z, main):
    """[{name, parts: {regular: word/fonts/font1.odttf, ...}}] from the font table."""
    rels = _rels(z, main)
    table = next((t for t, kind, _ in rels.values() if kind == "fontTable"), None)
    if not table or table not in z.namelist():
        return []
    table_rels = _rels(z, table)
    out = []
    for font in ET.fromstring(z.read(table)).iter(W + "font"):
        parts = {}
        for key, tag in (("regular", "embedRegular"), ("bold", "embedBold"), ("italic", "embedItalic"),
                         ("bold_italic", "embedBoldItalic")):
            embed = font.find(W + tag)
            target = table_rels.get(embed.get(R + "id")) if embed is not None else None
            if target:
                parts[key] = target[0]
        if parts:
            out.append({"name": font.get(W + "name", ""), "parts": parts})
    return out


def font_keys(z):
    """{word/fonts/font1.odttf: its fontKey GUID}: the key that unscrambles an obfuscated font."""
    main = main_part(z)
    rels = _rels(z, main)
    table = next((t for t, kind, _ in rels.values() if kind == "fontTable"), None)
    if not table or table not in z.namelist():
        return {}
    table_rels = _rels(z, table)
    out = {}
    for embed in ET.fromstring(z.read(table)).iter():
        if embed.tag.startswith(W + "embed") and embed.get(W + "fontKey"):
            target = table_rels.get(embed.get(R + "id"))
            if target:
                out[target[0]] = embed.get(W + "fontKey")
    return out


# --- the document -------------------------------------------------------------------------------


def read_zip(z, raw=None):
    """Everything the text reading gives: blocks (with _pieces kept for Markdown), comments,
    footnotes, endnotes, headers, properties and embedded fonts."""
    if raw is not None:
        prefetch_entries(z, raw, _xml_parts(z))
    main = main_part(z)
    rels = _rels(z, main)
    by_kind = {}
    for target, kind, external in rels.values():
        if not external:
            by_kind.setdefault(kind, target)

    def load(kind):
        part = by_kind.get(kind)
        return ET.fromstring(z.read(part)) if part and part in z.namelist() else None

    styles, numbering = Styles(load("styles")), Numbering(load("numbering"))
    root = ET.fromstring(z.read(main))
    body = root.find(W + "body")
    if body is None:
        raise KeyError("w:body")
    reader = Reader(z, main, styles, numbering, rels)
    reader.content(body)
    for number, block in enumerate(reader.blocks, 1):
        block["number"] = number
    doc = {"blocks": reader.blocks, "properties": _properties(z), "embedded_fonts": embedded_fonts(z, main),
           "headers": _headers(z, main, body, styles, numbering, rels)}
    for key, kind, tag in (("comments", "comments", "comment"), ("footnotes", "footnotes", "footnote"),
                           ("endnotes", "endnotes", "endnote")):
        doc[key] = _note_blocks(z, by_kind.get(kind, ""), tag, styles, numbering)
    return doc


def parse_blocks(text, count):
    """The blocks= selector (1,3,10-20; 1-based) as a set of numbers. Raises SPFError."""
    from .errors import SPFError

    wanted = set()
    for part in (p.strip() for p in text.split(",")):
        found = re.fullmatch(r"(\d+)(?:-(\d*))?", part)
        if not found:
            raise SPFError(f"blocks must be numbers or ranges such as 1,3,10-20: {part or 'an empty entry'} is not one",
                           "bad_blocks")
        first = int(found.group(1))
        last = count if found.group(2) == "" else int(found.group(2) or first)
        if first < 1 or last < first:
            raise SPFError(f"blocks {part} is not a range from low to high, from 1", "bad_blocks")
        wanted.update(range(first, min(last, count) + 1))
    return wanted


def public(block):
    """A block as the reply carries it: without the internal pieces."""
    return {k: v for k, v in block.items() if not k.startswith("_")}


def block_hash(block):
    return json.dumps(public(block), sort_keys=True, ensure_ascii=False)


def outline(blocks):
    """The headings and the stretch of blocks each one heads, with a hash of that stretch: the
    preamble before the first heading is a section of level 0 with no heading when it has text."""
    sections, current = [], None
    for block in blocks:
        level = block.get("heading_level")
        if level is not None and block["type"] == "paragraph" and not block.get("text_box"):
            current = {"number": block["number"], "level": level, "text": block["text"], "first": block["number"],
                       "_digest": hashlib.sha256()}
            sections.append(current)
        elif current is None:
            current = {"number": 0, "level": None, "text": "", "first": block["number"], "_digest": hashlib.sha256()}
            sections.append(current)
        current["last"] = block["number"]
        current["_digest"].update(block_hash(block).encode())
        current["words"] = current.get("words", 0) + len(_words(block))
    out = []
    for s in sections:
        if s["number"] == 0 and not s.get("words"):
            continue
        entry = {"number": s["number"], "text": s["text"], "blocks": f"{s['first']}-{s['last']}",
                 "words": s.get("words", 0), "hash": s.pop("_digest").hexdigest()[:16]}
        if s["level"] is not None:
            entry["level"] = s["level"]
        out.append(entry)
    return out


def _words(block):
    if block["type"] == "paragraph":
        return block["text"].split()
    return [w for row in block["rows"] for c in row for w in c["text"].split()]


def document_hash(blocks):
    digest = hashlib.sha256()
    for block in blocks:
        digest.update(block_hash(block).encode())
    return digest.hexdigest()[:16]


# --- Markdown -----------------------------------------------------------------------------------


MD_SPECIAL = re.compile(r"([\\`*_\[\]<])")


def _escape(text):
    return MD_SPECIAL.sub(r"\\\1", text)


def _inline_md(pieces):
    out = []
    for piece in pieces:
        if "note" in piece:
            out.append(f"[^{piece['note']}]")
            continue
        if "image" in piece:
            image = piece["image"]
            where = image.get("part") or image.get("url") or image.get("chart", "")
            out.append(f"![{_escape(image.get('alt', ''))}]({where})")
            continue
        text = piece["text"]
        if not text:
            continue
        lead = text[:len(text) - len(text.lstrip())]
        trail = text[len(text.rstrip()):]
        core = _escape(text.strip()).replace("\n", "  \n")
        if core:
            if piece.get("bold") and piece.get("italic"):
                core = f"***{core}***"
            elif piece.get("bold"):
                core = f"**{core}**"
            elif piece.get("italic"):
                core = f"*{core}*"
            if piece.get("strike"):
                core = f"~~{core}~~"
            if piece.get("superscript"):
                core = f"<sup>{core}</sup>"
            elif piece.get("subscript"):
                core = f"<sub>{core}</sub>"
            if piece.get("href"):
                core = f"[{core}]({piece['href']})"
        out.append(lead.replace("\n", "  \n") + core + trail.replace("\n", "  \n"))
    return "".join(out)


def _table_md(block):
    rows = block["rows"]
    if not rows:
        return ""
    width = max(sum(c.get("col_span", 1) for c in row) for row in rows)

    def line(row):
        cells = []
        for c in row:
            text = "" if c.get("merged_above") else _escape(c["text"]).replace("\n", "<br>").replace("|", "\\|")
            cells += [text] + [""] * (c.get("col_span", 1) - 1)
        cells += [""] * (width - len(cells))
        return "| " + " | ".join(cells) + " |"

    return "\n".join([line(rows[0]), "|" + "---|" * width] + [line(r) for r in rows[1:]])


def to_markdown(doc, blocks):
    parts, previous_list = [], False
    for block in blocks:
        if block["type"] == "table":
            parts.append(_table_md(block))
            previous_list = False
            continue
        text = _inline_md(block["_pieces"]).strip()
        level = block.get("heading_level")
        if level is not None and text:
            parts.append("#" * max(1, min(level, 6)) + " " + text.replace("  \n", " "))
            previous_list = False
        elif "list_kind" in block:
            marker = "-" if block["list_kind"] == "bullet" else (block["list_label"] or "1.")
            item = "   " * block["list_level"] + f"{marker} {text}"
            if previous_list:
                parts[-1] += "\n" + item
            else:
                parts.append(item)
            previous_list = True
        elif text:
            parts.append("> " + text.replace("\n", "\n> ") if block.get("text_box") else text)
            previous_list = False
    notes = []
    for key, mark in (("footnotes", "f"), ("endnotes", "e")):
        for note in doc.get(key, []):
            notes.append(f"[^{mark}{note['id']}]: " + _escape(note["text"]).replace("\n", " "))
    if notes:
        parts.append("\n".join(notes))
    return "\n\n".join(parts) + "\n"


# --- over HTTP -----------------------------------------------------------------------------------


def read_document(g, drive_id, item_id, item=None):
    z, raw, _ = open_deck(g, drive_id, item_id, item)
    with z:
        return read_zip(z, raw)


def read_font_keys(g, drive_id, item_id, item=None):
    z, raw, _ = open_deck(g, drive_id, item_id, item)
    with z:
        prefetch_entries(z, raw, [n for n in _xml_parts(z) if n.startswith(("_rels/", "word/_rels/", "word/fontTable"))])
        return font_keys(z)
