"""The look of a .pptx, read in place with HTTP range reads: slide size, theme fonts and colors,
embedded fonts, and per slide its layout, background, notes and every shape's place, fill,
line and text, with fonts and colors resolved through placeholders, layouts, masters and the
theme. Only the XML parts are fetched (slides, layouts, masters, themes, notes, presentation.xml
and their rels), never media bytes: a picture names its part, for read_parts to fetch. With a
slide filter only those slides' parts and the layouts, masters and themes they use are fetched.

Change detection costs no reads: slide_hash and theme_hash are over the zip directory's CRC and
size of the parts a slide (or the deck's look) is made of, and a picture's hash is its part's.

    from sharepointfiles.pptx_layout import deck_layout
    layout = deck_layout(graph, drive_id, item_id)

Positions are EMU (914400 per inch) and also px on a slide drawn 1920 px wide.
"""
import colorsys
import hashlib
import posixpath
import re
import xml.etree.ElementTree as ET

from .geometry import outline
from .pptx import PRESENTATION, PRESENTATION_RELS, open_deck, paragraphs, pick_slides, prefetch_entries, slide_order

NS = {
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "pr": "http://schemas.openxmlformats.org/package/2006/relationships",
    "ct": "http://schemas.openxmlformats.org/package/2006/content-types",
    "c": "http://schemas.openxmlformats.org/drawingml/2006/chart",
    "mc": "http://schemas.openxmlformats.org/markup-compatibility/2006",
}
WIDTH_PX = 1920
SCHEME_NAMES = ("dk1", "lt1", "dk2", "lt2", "accent1", "accent2", "accent3", "accent4", "accent5", "accent6",
                "hlink", "folHlink")
DEFAULT_CLR_MAP = {"bg1": "lt1", "tx1": "dk1", "bg2": "lt2", "tx2": "dk2"}
PRESET_COLORS = {"black": "000000", "white": "FFFFFF", "red": "FF0000", "green": "008000", "blue": "0000FF",
                 "yellow": "FFFF00", "gray": "808080", "grey": "808080", "orange": "FFA500", "purple": "800080"}
ALIGN = {"l": "left", "ctr": "center", "r": "right", "just": "justify", "dist": "distributed",
         "justLow": "justify", "thaiDist": "distributed"}
ANCHOR = {"t": "top", "ctr": "middle", "b": "bottom", "just": "justify", "dist": "distributed"}
XML_PART = re.compile(r"\[Content_Types\]\.xml|ppt/presentation\.xml|ppt/_rels/presentation\.xml\.rels|"
                      r"ppt/(slides|slideLayouts|slideMasters|theme|notesSlides)/(_rels/)?[^/]+\.(xml|rels)")


def q(name):
    prefix, _, tag = name.partition(":")
    return f"{{{NS[prefix]}}}{tag}"


def local(el):
    return el.tag.rsplit("}", 1)[-1]


def rels_of(part):
    folder, base = posixpath.split(part)
    return posixpath.join(folder, "_rels", base + ".rels")


class Package:
    """The zip's XML parts, parsed once each, and their relationships."""

    def __init__(self, z):
        self.z = z
        self.names = set(z.namelist())
        self._xml, self._rels = {}, {}
        self.types, self.defaults = {}, {}
        if "[Content_Types].xml" in self.names:
            root = ET.fromstring(z.read("[Content_Types].xml"))
            for d in root.iter(q("ct:Default")):
                self.defaults[d.get("Extension", "").lower()] = d.get("ContentType", "")
            for o in root.iter(q("ct:Override")):
                self.types[o.get("PartName", "").lstrip("/")] = o.get("ContentType", "")

    def xml(self, part):
        if part not in self._xml:
            self._xml[part] = ET.fromstring(self.z.read(part)) if part in self.names else None
        return self._xml[part]

    def rels(self, part):
        """{rId: (target part or URL, type suffix, external)}"""
        if part not in self._rels:
            found = {}
            name = rels_of(part)
            if name in self.names:
                for rel in ET.fromstring(self.z.read(name)).iter(q("pr:Relationship")):
                    target, external = rel.get("Target", ""), rel.get("TargetMode") == "External"
                    if not external:
                        target = target.lstrip("/") if target.startswith("/") else \
                            posixpath.normpath(posixpath.join(posixpath.dirname(part), target))
                    found[rel.get("Id")] = (target, rel.get("Type", "").rsplit("/", 1)[-1], external)
            self._rels[part] = found
        return self._rels[part]

    def related(self, part, kind):
        return next((t for t, k, ext in self.rels(part).values() if k == kind and not ext), None)

    def content_type(self, part):
        return self.types.get(part) or self.defaults.get(part.rsplit(".", 1)[-1].lower(), "")

    def size(self, part):
        return self.z.getinfo(part).file_size if part in self.names else 0

    def stamp(self, part):
        """crc32-size of a part as the zip directory has them (hex, bytes), or "" if it is not there."""
        if part not in self.names:
            return ""
        info = self.z.getinfo(part)
        return f"{info.CRC:08x}-{info.file_size}"


# Relationships a hash does not follow: the slide's own chain is added by name, and a master's
# rels list every layout of the deck.
NOT_EMBEDDED = {"slideLayout", "slideMaster", "slide", "notesSlide", "notesMaster", "hyperlink"}


def _linked(pkg, part):
    """part's rels file and every part it embeds (pictures, charts, themes...), one level."""
    found = {rels_of(part)} if part else set()
    if part:
        found |= {t for t, kind, external in pkg.rels(part).values() if not external and kind not in NOT_EMBEDDED}
    return found


def _digest(pkg, parts):
    h = hashlib.sha256()
    for name in sorted(p for p in parts if p in pkg.names):
        info = pkg.z.getinfo(name)
        h.update(f"{name}\0{info.CRC:08x}\0{info.file_size}\n".encode())
    return h.hexdigest()[:16]


def slide_hash(pkg, part):
    """16 hex chars that change when a slide looks different: sha256 over the sorted (part name,
    CRC, size) from the zip directory of the slide, its slideLayout, slideMaster and theme, its
    notesSlide, the rels files of all of them, and every internal part those rels embed (pictures,
    charts, workbooks, media; one level). Needs only the rels files read, not the slide's XML."""
    layout = pkg.related(part, "slideLayout")
    master = pkg.related(layout, "slideMaster") if layout else None
    notes = pkg.related(part, "notesSlide")
    parts = {part, layout, master, pkg.related(master, "theme") if master else None, notes}
    for p in (part, layout, master, notes):
        parts |= _linked(pkg, p)
    return _digest(pkg, parts - {None})


def theme_hash(pkg):
    """Like slide_hash for the deck's look: presentation.xml and its rels, every slide master and
    notes master with their rels, themes and pictures, and the embedded fonts."""
    rels = pkg.rels(PRESENTATION)
    parts = {PRESENTATION, PRESENTATION_RELS}
    for target, kind, external in rels.values():
        if not external and kind in ("slideMaster", "notesMaster", "theme", "font"):
            parts |= {target} | _linked(pkg, target)
    return _digest(pkg, parts)


# --- colors ---------------------------------------------------------------------------------


def _mods(hex6, el):
    r, g, b = (int(hex6[i:i + 2], 16) / 255 for i in (0, 2, 4))
    alpha = None
    for m in el:
        name, val = local(m), int(m.get("val", "0")) / 100000
        if name == "lumMod" or name == "lumOff":
            h, l, s = colorsys.rgb_to_hls(r, g, b)
            l = l * val if name == "lumMod" else l + val
            r, g, b = colorsys.hls_to_rgb(h, min(max(l, 0), 1), s)
        elif name == "tint":
            r, g, b = (c + (1 - c) * (1 - val) for c in (r, g, b))
        elif name == "shade":
            r, g, b = (c * val for c in (r, g, b))
        elif name == "alpha":
            alpha = round(val, 3)
    return "#" + "".join(f"{round(min(max(c, 0), 1) * 255):02X}" for c in (r, g, b)), alpha


class Colors:
    """Scheme colors of one theme, through one master's clrMap (and a slide's override)."""

    def __init__(self, theme_colors, clr_map, ph_color=None):
        self.theme, self.map, self.ph = theme_colors, clr_map, ph_color

    def with_ph(self, ph):
        return Colors(self.theme, self.map, ph)

    def of(self, el):
        """(hex, alpha) of the first color element inside el, or (None, None)."""
        if el is None:
            return None, None
        for c in el:
            name, val = local(c), c.get("val", "")
            if name == "srgbClr":
                base = val
            elif name == "sysClr":
                base = c.get("lastClr") or ("FFFFFF" if val == "window" else "000000")
            elif name == "schemeClr":
                if val == "phClr":
                    if not self.ph:
                        continue
                    return self.ph
                base = (self.theme.get(self.map.get(val, val)) or "#000000").lstrip("#")
            elif name == "prstClr":
                base = PRESET_COLORS.get(val, "000000")
            elif name == "scrgbClr":
                base = "".join(f"{round(int(c.get(k, '0')) / 100000 * 255):02X}" for k in ("r", "g", "b"))
            else:
                continue
            return _mods(base.upper(), c)
        return None, None

    def hex(self, el):
        return self.of(el)[0]


def theme_info(theme):
    colors, fonts = {}, {}
    if theme is None:
        return colors, fonts
    scheme = theme.find(f".//{q('a:clrScheme')}")
    if scheme is not None:
        plain = Colors({}, {})
        for name in SCHEME_NAMES:
            el = scheme.find(q("a:" + name))
            if el is not None:
                colors[name] = plain.hex(el)
    for which in ("major", "minor"):
        f = theme.find(f".//{q('a:fontScheme')}/{q('a:' + which + 'Font')}")
        fonts[which] = {s: (f.find(q("a:" + s)).get("typeface", "") if f is not None and f.find(q("a:" + s)) is not None
                            else "") for s in ("latin", "ea", "cs")}
    return colors, fonts


# --- fills and lines ------------------------------------------------------------------------


def fill_of(el, colors, pkg, part):
    """The fill named directly inside el (an spPr, bgPr, tcPr...), or None."""
    if el is None:
        return None
    for c in el:
        name = local(c)
        if name == "noFill":
            return {"type": "none"}
        if name == "solidFill":
            hx, alpha = colors.of(c)
            return {"type": "solid", "color": hx, **({"alpha": alpha} if alpha is not None else {})}
        if name == "gradFill":
            stops = [{"position": int(gs.get("pos", "0")) / 1000, "color": colors.hex(gs)}
                     for gs in c.iter(q("a:gs"))]
            lin = c.find(q("a:lin"))
            return {"type": "gradient", "stops": stops,
                    **({"angle": int(lin.get("ang", "0")) / 60000} if lin is not None else {})}
        if name == "blipFill":
            blip = c.find(q("a:blip"))
            rid = blip.get(q("r:embed")) if blip is not None else None
            target = pkg.rels(part).get(rid, (None,))[0] if rid else None
            return {"type": "picture", **({"image_part": target, **({"hash": pkg.stamp(target)} if target in pkg.names else {})} if target else {})}
        if name == "pattFill":
            return {"type": "pattern", "color": colors.hex(c.find(q("a:fgClr"))),
                    "background": colors.hex(c.find(q("a:bgClr")))}
        if name == "grpFill":
            return {"type": "group"}
    return None


def line_of(sp_pr, style, colors):
    ln = sp_pr.find(q("a:ln")) if sp_pr is not None else None
    out = {}
    if ln is not None:
        if ln.get("w"):
            out["width_pt"] = round(int(ln.get("w")) / 12700, 2)
        if ln.find(q("a:noFill")) is not None:
            return {"type": "none"}
        solid = ln.find(q("a:solidFill"))
        if solid is not None:
            out["color"] = colors.hex(solid)
        dash = ln.find(q("a:prstDash"))
        if dash is not None:
            out["dash"] = dash.get("val", "")
    if "color" not in out and style is not None:
        ref = style.find(q("a:lnRef"))
        if ref is not None and ref.get("idx", "0") != "0":
            out["color"] = colors.hex(ref)
    if not out:
        return None
    out.setdefault("type", "solid")
    return out


# --- text -----------------------------------------------------------------------------------


def _first(chain, attr):
    return next((e.get(attr) for e in chain if e is not None and e.get(attr) is not None), None)


def _first_child(chain, *names):
    for e in chain:
        if e is None:
            continue
        for n in names:
            c = e.find(q(n))
            if c is not None:
                return c
    return None


def _spacing(el):
    if el is None:
        return {}
    pct, pts = el.find(q("a:spcPct")), el.find(q("a:spcPts"))
    if pct is not None:
        return {"percent": int(pct.get("val", "0")) / 1000}
    if pts is not None:
        return {"pt": int(pts.get("val", "0")) / 100}
    return {}


class TextStyle:
    """Where a text body inherits from, most specific first: lstStyle-like elements (each with
    lvl1pPr..lvl9pPr), plus the shape's fontRef."""

    def __init__(self, sources, font_ref, colors, fonts, pkg, part):
        self.sources, self.font_ref = sources, font_ref
        self.colors, self.fonts, self.pkg, self.part = colors, fonts, pkg, part

    def typeface(self, name):
        if name and name.startswith("+"):
            which = {"mj": "major", "mn": "minor"}.get(name[1:3], "minor")
            script = {"lt": "latin", "ea": "ea", "cs": "cs"}.get(name[4:6], "latin")
            return self.fonts.get(which, {}).get(script, "") or name
        return name

    def paragraph(self, p):
        p_pr = p.find(q("a:pPr"))
        level = int(p_pr.get("lvl", "0")) if p_pr is not None else 0
        chain = [p_pr] + [s.find(q(f"a:lvl{level + 1}pPr")) if s is not None else None for s in self.sources]
        out = {"alignment": ALIGN.get(_first(chain, "algn") or "l", "left"), "level": level}
        bullet = _first_child(chain, "a:buNone", "a:buChar", "a:buAutoNum", "a:buBlip")
        if bullet is not None and local(bullet) != "buNone":
            b = {"type": {"buChar": "char", "buAutoNum": "number", "buBlip": "picture"}[local(bullet)]}
            if local(bullet) == "buChar":
                b["char"] = bullet.get("char", "")
            if local(bullet) == "buAutoNum":
                b["scheme"] = bullet.get("type", "")
                b["start"] = int(bullet.get("startAt", "1"))
            font = _first_child(chain, "a:buFont")
            if font is not None:
                b["font"] = self.typeface(font.get("typeface"))
            color = _first_child(chain, "a:buClr")
            if color is not None:
                b["color"] = self.colors.hex(color)
            out["bullet"] = b
        for key, tag in (("line_spacing", "a:lnSpc"), ("space_before", "a:spcBef"), ("space_after", "a:spcAft")):
            spacing = _spacing(_first_child(chain, tag))
            if spacing:
                out[key] = spacing
        if p_pr is not None and p_pr.get("marL"):
            out["indent_left"] = int(p_pr.get("marL"))
        out["runs"] = [self.run(r, chain) for r in p if local(r) in ("r", "br", "fld")]
        out["text"] = "".join(r["text"] for r in out["runs"])
        return out

    def run(self, r, p_chain):
        if local(r) == "br":
            return {"text": "\n"}
        t = r.find(q("a:t"))
        chain = [r.find(q("a:rPr"))] + [e.find(q("a:defRPr")) if e is not None else None for e in p_chain]
        out = {"text": (t.text or "") if t is not None else ""}
        if local(r) == "fld":
            out["field"] = r.get("type", "")
        latin = _first_child(chain, "a:latin")
        if latin is not None:
            out["font"] = self.typeface(latin.get("typeface"))
        elif self.font_ref is not None and self.font_ref.get("idx") in ("major", "minor"):
            out["font"] = self.fonts.get(self.font_ref.get("idx"), {}).get("latin", "")
        else:
            out["font"] = self.fonts.get("minor", {}).get("latin", "")
        for key, tag in (("font_east_asian", "a:ea"), ("font_complex", "a:cs")):
            el = _first_child(chain, tag)
            if el is not None and el.get("typeface"):
                out[key] = self.typeface(el.get("typeface"))
        size = _first(chain, "sz")
        out["size_pt"] = int(size) / 100 if size else 18.0
        out["bold"] = _first(chain, "b") in ("1", "true")
        out["italic"] = _first(chain, "i") in ("1", "true")
        out["underline"] = (_first(chain, "u") or "none") != "none"
        out["strike"] = (_first(chain, "strike") or "noStrike") != "noStrike"
        baseline = int(_first(chain, "baseline") or 0) / 1000
        if baseline:
            out["baseline"] = baseline
            out["script"] = "super" if baseline > 0 else "sub"
        fill = _first_child(chain, "a:solidFill", "a:gradFill", "a:noFill")
        if fill is not None and local(fill) == "solidFill":
            out["color"] = self.colors.hex(fill)
        elif fill is not None and local(fill) == "gradFill":
            gs = fill.find(f".//{q('a:gs')}")
            out["color"] = self.colors.hex(gs)
        elif self.font_ref is not None and self.colors.hex(self.font_ref):
            out["color"] = self.colors.hex(self.font_ref)
        else:
            out["color"] = self.colors.hex(_scheme("tx1"))
        link = _first_child(chain[:1], "a:hlinkClick")
        if link is not None:
            target = self.pkg.rels(self.part).get(link.get(q("r:id")), (None,))[0]
            out["hyperlink"] = target or link.get("action", "")
        return out

    def body(self, tx_body):
        return [self.paragraph(p) for p in tx_body.findall(q("a:p"))]


def _scheme(name):
    el = ET.Element("x")
    ET.SubElement(el, q("a:schemeClr"), val=name)
    return el


# --- slides ---------------------------------------------------------------------------------


class Part:
    """One slide, layout or master: its tree, its placeholders and what it inherits from."""

    def __init__(self, pkg, part, parent=None):
        self.pkg, self.part, self.parent = pkg, part, parent
        self.root = pkg.xml(part)
        self.tree = self.root.find(f"{q('p:cSld')}/{q('p:spTree')}") if self.root is not None else None

    def placeholders(self):
        for sp in (self.tree.iter() if self.tree is not None else ()):
            ph = sp.find(f"./{q('p:nvSpPr')}/{q('p:nvPr')}/{q('p:ph')}") if local(sp) == "sp" else None
            if ph is not None:
                yield ph, sp

    def find_ph(self, ph_type, idx):
        """The placeholder a slide's (type, idx) inherits from here: idx first, then type."""
        same = {"ctrTitle": "title", "subTitle": "body", "obj": "body", None: "body"}
        candidates = list(self.placeholders())
        if idx is not None and local(self.root) != "sldMaster":
            for ph, sp in candidates:
                if ph.get("idx") == idx:
                    return sp
        wanted = same.get(ph_type, ph_type)
        for ph, sp in candidates:
            if same.get(ph.get("type"), ph.get("type")) == wanted:
                return sp
        return None


def _ph(sp):
    nv = next((c for c in sp if local(c).startswith("nv")), None)
    return nv.find(f"./{q('p:nvPr')}/{q('p:ph')}") if nv is not None else None


class Builder:
    def __init__(self, pkg, slide_cx):
        self.pkg = pkg
        self.scale = WIDTH_PX / slide_cx if slide_cx else 0
        pres = pkg.xml("ppt/presentation.xml")
        self.default_text = pres.find(q("p:defaultTextStyle")) if pres is not None else None

    def box(self, x, y, w, h):
        s = self.scale
        return {"x": x, "y": y, "width": w, "height": h, "x_px": round(x * s, 2), "y_px": round(y * s, 2),
                "width_px": round(w * s, 2), "height_px": round(h * s, 2)}

    # One slide's context: its part, layout and master, colors and fonts.
    def slide(self, number, part, slide_id=0):
        pkg = self.pkg
        slide = Part(pkg, part)
        layout = Part(pkg, pkg.related(part, "slideLayout") or "")
        master = Part(pkg, pkg.related(layout.part, "slideMaster") or "") if layout.root is not None else Part(pkg, "")
        theme_colors, fonts = theme_info(pkg.xml(pkg.related(master.part, "theme") or ""))
        clr_map = dict(DEFAULT_CLR_MAP)
        cm = master.root.find(q("p:clrMap")) if master.root is not None else None
        if cm is not None:
            clr_map = dict(cm.attrib)
        for owner in (layout, slide):
            ovr = owner.root.find(f"{q('p:clrMapOvr')}/{q('a:overrideClrMapping')}") if owner.root is not None else None
            if ovr is not None:
                clr_map = dict(ovr.attrib)
        ctx = {"slide": slide, "layout": layout, "master": master, "colors": Colors(theme_colors, clr_map),
               "fonts": fonts}
        out = {"number": number, "id": slide_id, "part": part, "hash": slide_hash(pkg, part),
               "layout": layout.root.find(q("p:cSld")).get("name", "") if layout.root is not None else "",
               "hidden": slide.root.get("show") in ("0", "false"), "paragraphs": paragraphs(slide.root)}
        bg = self.background(ctx)
        if bg:
            out["background"] = bg
        out["notes"] = self.notes(part)
        transform = lambda x, y, w, h: (x, y, w, h)  # noqa: E731
        out["shapes"] = [s for el in (slide.tree if slide.tree is not None else []) for s in self.shapes(el, ctx, transform, part)]
        return out

    def background(self, ctx):
        for source in ("slide", "layout", "master"):
            owner = ctx[source]
            bg = owner.root.find(f"{q('p:cSld')}/{q('p:bg')}") if owner.root is not None else None
            if bg is None:
                continue
            pr, ref = bg.find(q("p:bgPr")), bg.find(q("p:bgRef"))
            if pr is not None:
                fill = fill_of(pr, ctx["colors"], self.pkg, owner.part)
            elif ref is not None:
                fill = {"type": "solid", "color": ctx["colors"].hex(ref), "theme_style": int(ref.get("idx", "0"))}
            else:
                continue
            if fill:
                return {**fill, "source": source}
        return None

    def notes(self, part):
        notes = self.pkg.related(part, "notesSlide")
        root = self.pkg.xml(notes) if notes else None
        if root is None:
            return ""
        texts = []
        for sp in root.iter(q("p:sp")):
            ph = _ph(sp)
            if ph is not None and ph.get("type") == "body":
                for p in sp.iter(q("a:p")):
                    texts.append("".join(t.text or "" for t in p.iter(q("a:t"))))
        return "\n".join(texts).strip()

    def inherited(self, sp, ctx):
        """The layout's and master's placeholder shapes this one inherits from, nearest first."""
        ph = _ph(sp)
        if ph is None:
            return []
        found, ph_type, idx = [], ph.get("type"), ph.get("idx")
        for owner in (ctx["layout"], ctx["master"]):
            if owner.root is not None:
                match = owner.find_ph(ph_type, idx)
                if match is not None and match is not sp:
                    found.append(match)
                    inner = _ph(match)
                    ph_type = inner.get("type", ph_type) if inner is not None else ph_type
        return found

    def shapes(self, el, ctx, transform, part):
        name = local(el)
        if name == "AlternateContent":
            branch = el.find(q("mc:Fallback"))
            if branch is None or not len(branch):
                branch = el.find(q("mc:Choice"))
            for child in (branch if branch is not None else []):
                yield from self.shapes(child, ctx, transform, part)
            return
        if name not in ("sp", "pic", "graphicFrame", "grpSp", "cxnSp"):
            return
        nv = next((c for c in el if local(c).startswith("nv")), None)
        c_nv = nv.find(q("p:cNvPr")) if nv is not None else None
        out = {"id": int(c_nv.get("id", "0")) if c_nv is not None else 0,
               "name": c_nv.get("name", "") if c_nv is not None else ""}
        if c_nv is not None and c_nv.get("descr"):
            out["alt_text"] = c_nv.get("descr")
        ph = _ph(el)
        if ph is not None:
            out["placeholder"] = ph.get("type") or "body"
        parents = self.inherited(el, ctx) if name == "sp" else []
        sp_pr = el.find(q("p:spPr")) if name != "grpSp" else el.find(q("p:grpSpPr"))
        xfrm = el.find(q("p:xfrm")) if name == "graphicFrame" else (sp_pr.find(q("a:xfrm")) if sp_pr is not None else None)
        if (xfrm is None or xfrm.find(q("a:off")) is None) and parents:
            xfrm = next((x for x in (p.find(f"{q('p:spPr')}/{q('a:xfrm')}") for p in parents) if x is not None), None)
        off = xfrm.find(q("a:off")) if xfrm is not None else None
        ext = xfrm.find(q("a:ext")) if xfrm is not None else None
        x, y = (int(off.get("x", "0")), int(off.get("y", "0"))) if off is not None else (0, 0)
        w, h = (int(ext.get("cx", "0")), int(ext.get("cy", "0"))) if ext is not None else (0, 0)
        out["box"] = self.box(*(round(v) for v in transform(x, y, w, h)))
        if xfrm is not None:
            if xfrm.get("rot"):
                out["rotation"] = int(xfrm.get("rot")) / 60000
            if xfrm.get("flipH") in ("1", "true"):
                out["flip_h"] = True
            if xfrm.get("flipV") in ("1", "true"):
                out["flip_v"] = True
        colors, style = ctx["colors"], el.find(q("p:style"))
        if name != "graphicFrame":
            fill = fill_of(sp_pr, colors, self.pkg, part)
            for p in parents if fill is None else []:
                fill = fill_of(p.find(q("p:spPr")), colors, self.pkg, part)
                if fill:
                    break
            if fill is None and style is not None:
                ref = style.find(q("a:fillRef"))
                if ref is not None and ref.get("idx", "0") != "0":
                    fill = {"type": "solid", "color": colors.hex(ref)}
            if fill and name != "pic":
                out["fill"] = fill
            line = line_of(sp_pr, style, colors)
            if line:
                out["line"] = line
            geom = next((g for pr in [sp_pr] + [p.find(q("p:spPr")) for p in parents] if pr is not None
                         for g in (pr.find(q("a:prstGeom")), pr.find(q("a:custGeom"))) if g is not None), None)
            if geom is not None:
                out["geometry"] = geom.get("prst", "") if local(geom) == "prstGeom" else "custom"
                shape = outline(geom, out["box"]["width"], out["box"]["height"], self.scale)
                if shape:
                    out.update(shape)

        if name == "grpSp":
            out["kind"] = "group"
            ch_off = xfrm.find(q("a:chOff")) if xfrm is not None else None
            ch_ext = xfrm.find(q("a:chExt")) if xfrm is not None else None
            cx0, cy0 = (int(ch_off.get("x", "0")), int(ch_off.get("y", "0"))) if ch_off is not None else (x, y)
            cw, ch = (int(ch_ext.get("cx", "0")), int(ch_ext.get("cy", "0"))) if ch_ext is not None else (w, h)
            sx, sy = (w / cw if cw else 1), (h / ch if ch else 1)

            def inner(ix, iy, iw, ih):
                return transform(x + (ix - cx0) * sx, y + (iy - cy0) * sy, iw * sx, ih * sy)

            out["children"] = [s for child in el for s in self.shapes(child, ctx, inner, part)]
        elif name == "pic":
            out["kind"] = "picture"
            self.picture(el, out, part)
        elif name == "cxnSp":
            out["kind"] = "connector"
        elif name == "graphicFrame":
            data = el.find(f"{q('a:graphic')}/{q('a:graphicData')}")
            uri = data.get("uri", "") if data is not None else ""
            tbl = data.find(q("a:tbl")) if data is not None else None
            if tbl is not None:
                out["kind"] = "table"
                out["table"] = self.table(tbl, ctx, part)
            elif uri.endswith("/chart"):
                out["kind"] = "chart"
                chart = data.find(q("c:chart"))
                target = self.pkg.rels(part).get(chart.get(q("r:id")) if chart is not None else None, (None,))[0]
                if target:
                    out["chart_part"] = target
            else:
                out["kind"] = "other"
                out["graphic_type"] = uri.rsplit("/", 1)[-1]
        else:
            tx = el.find(q("p:txBody"))
            has_text = tx is not None and any((t.text or "").strip() for t in tx.iter(q("a:t")))
            out["kind"] = "text" if has_text or ph is not None else "other"
            if tx is not None:
                self.text(el, tx, parents, ctx, out, part)
        yield out

    def text_sources(self, sp, tx, parents, ctx):
        sources = [tx.find(q("a:lstStyle"))]
        for p in parents:
            ptx = p.find(q("p:txBody"))
            sources.append(ptx.find(q("a:lstStyle")) if ptx is not None else None)
        ph = _ph(sp)
        styles = ctx["master"].root.find(q("p:txStyles")) if ctx["master"].root is not None else None
        if ph is not None and styles is not None:
            t = ph.get("type")
            which = "titleStyle" if t in ("title", "ctrTitle") else \
                "otherStyle" if t in ("dt", "ftr", "sldNum") else "bodyStyle"
            sources.append(styles.find(q("p:" + which)))
        sources.append(self.default_text)
        return sources

    def text(self, sp, tx, parents, ctx, out, part):
        style = sp.find(q("p:style"))
        font_ref = style.find(q("a:fontRef")) if style is not None else None
        ts = TextStyle(self.text_sources(sp, tx, parents, ctx), font_ref, ctx["colors"], ctx["fonts"], self.pkg, part)
        bodies = [tx.find(q("a:bodyPr"))] + [p.find(f"{q('p:txBody')}/{q('a:bodyPr')}") for p in parents]
        anchor = _first(bodies, "anchor")
        out["text_frame"] = {
            "anchor": ANCHOR.get(anchor or "t", "top"),
            "insets": [int(_first(bodies, k) or d) for k, d in (("lIns", 91440), ("tIns", 45720), ("rIns", 91440), ("bIns", 45720))],
            "wrap": (_first(bodies, "wrap") or "square") != "none",
            **({"vertical": _first(bodies, "vert")} if _first(bodies, "vert") not in (None, "horz") else {}),
            **({"autofit": local(a)} if (a := _first_child(bodies, "a:normAutofit", "a:spAutoFit", "a:noAutofit")) is not None else {}),
        }
        out["paragraphs"] = ts.body(tx)

    def picture(self, el, out, part):
        blip_fill = el.find(q("p:blipFill"))
        blip = blip_fill.find(q("a:blip")) if blip_fill is not None else None
        rid = blip.get(q("r:embed")) or blip.get(q("r:link")) if blip is not None else None
        target, _, external = self.pkg.rels(part).get(rid, (None, None, False)) if rid else (None, None, False)
        if target and not external:
            out["image_part"] = target
            out["content_type"] = self.pkg.content_type(target)
            out["size"] = self.pkg.size(target)
            if target in self.pkg.names:
                out["hash"] = self.pkg.stamp(target)
        elif target:
            out["image_url"] = target
        src = blip_fill.find(q("a:srcRect")) if blip_fill is not None else None
        if src is not None and src.attrib:
            out["crop"] = {k: int(src.get(a, "0")) / 1000 for k, a in (("left", "l"), ("top", "t"), ("right", "r"), ("bottom", "b"))}

    def table(self, tbl, ctx, part):
        ts = TextStyle([None, self.default_text], None, ctx["colors"], ctx["fonts"], self.pkg, part)
        pr = tbl.find(q("a:tblPr"))
        style_id = pr.find(q("a:tableStyleId")) if pr is not None else None
        out = {"column_widths": [int(c.get("w", "0")) for c in tbl.iter(q("a:gridCol"))], "rows": []}
        if style_id is not None and style_id.text:
            out["style_id"] = style_id.text
        if pr is not None:
            out["flags"] = [k for k in ("firstRow", "firstCol", "lastRow", "lastCol", "bandRow", "bandCol")
                            if pr.get(k) in ("1", "true")]
        for tr in tbl.findall(q("a:tr")):
            cells = []
            for tc in tr.findall(q("a:tc")):
                tx = tc.find(q("a:txBody"))
                paras = []
                if tx is not None:
                    ts.sources[0] = tx.find(q("a:lstStyle"))
                    paras = ts.body(tx)
                cell = {"text": "\n".join(p["text"] for p in paras).strip(), "paragraphs": paras,
                        "grid_span": int(tc.get("gridSpan", "1")), "row_span": int(tc.get("rowSpan", "1"))}
                if tc.get("hMerge") in ("1", "true") or tc.get("vMerge") in ("1", "true"):
                    cell["merged"] = True
                fill = fill_of(tc.find(q("a:tcPr")), ctx["colors"], self.pkg, part)
                if fill:
                    cell["fill"] = fill
                cells.append(cell)
            out["rows"].append({"height": int(tr.get("h", "0")), "cells": cells})
        return out


LATER_PARTS = re.compile(r"ppt/(slideMasters|notesMasters|theme)/(_rels/)?[^/]+\.(xml|rels)")
MASTER_RELS = re.compile(r"ppt/(slideMasters|notesMasters)/_rels/[^/]+\.rels")


def _open(z, raw, only, staged):
    """(Package, picked [(number, id, part)], fetch). Unless staged, every XML part is prefetched at
    once, in as few requests as merging allows; staged, only presentation.xml and its rels are, and
    the caller fetches the rest as it learns what it needs."""
    known = set(z.namelist())

    def fetch(names):
        if raw is not None:
            prefetch_entries(z, raw, [n for n in dict.fromkeys(names) if n in known])

    fetch(["[Content_Types].xml", PRESENTATION, PRESENTATION_RELS] if staged else [n for n in z.namelist() if XML_PART.fullmatch(n)])
    pkg = Package(z)
    pres = pkg.xml(PRESENTATION)
    if pres is None:
        raise KeyError(PRESENTATION)
    rels = {rid: t for rid, (t, _, external) in pkg.rels(PRESENTATION).items() if not external}
    return pkg, pick_slides(slide_order(pres, rels), only), fetch


def layout_from_zip(z, raw=None, only=None):
    """The whole layout of an open .pptx zip. raw, the HttpRangeFile under it, gets the XML parts
    prefetched: all in as few requests as merging allows, or with only (from pptx.parse_slides)
    just those slides' and what they use. Each slide has its place in the deck as number."""
    pkg, picked, fetch = _open(z, raw, only, only is not None)
    pres = pkg.xml(PRESENTATION)
    if only is not None:
        fetch(p for _, _, part in picked for p in (part, rels_of(part)))
        used = [pkg.related(part, kind) for _, _, part in picked for kind in ("slideLayout", "notesSlide")]
        fetch(p for u in used if u for p in (u, rels_of(u)))
        fetch(n for n in z.namelist() if LATER_PARTS.fullmatch(n))
    sz = pres.find(q("p:sldSz"))
    cx, cy = (int(sz.get("cx")), int(sz.get("cy"))) if sz is not None else (12192000, 6858000)
    b = Builder(pkg, cx)
    pres_rels = pkg.rels(PRESENTATION)
    first_master = next((t for t, k, _ in pres_rels.values() if k == "slideMaster"), None)
    colors, fonts = theme_info(pkg.xml(pkg.related(first_master, "theme") or "") if first_master else None)
    embedded = []
    for font in pres.iter(q("p:embeddedFont")):
        face = font.find(q("p:font"))
        parts = {}
        for style in ("regular", "bold", "italic", "boldItalic"):
            ref = font.find(q("p:" + style))
            if ref is not None and ref.get(q("r:id")) in pres_rels:
                parts[{"boldItalic": "bold_italic"}.get(style, style)] = pres_rels[ref.get(q("r:id"))][0]
        embedded.append({"typeface": face.get("typeface", "") if face is not None else "", "parts": parts})
    return {
        "slide_size": {"width": cx, "height": cy, "width_px": WIDTH_PX, "height_px": round(cy * b.scale, 2)},
        "theme": {"fonts": fonts, "colors": colors},
        "theme_hash": theme_hash(pkg),
        "embedded_fonts": embedded,
        "slides": [b.slide(number, part, id_) for number, id_, part in picked if pkg.xml(part) is not None],
    }


def title_of(root):
    """The text of a slide's title or ctrTitle placeholder, or ""."""
    for sp in root.iter(q("p:sp")):
        ph = _ph(sp)
        if ph is not None and ph.get("type") in ("title", "ctrTitle"):
            return " ".join(paragraphs(sp)).strip()
    return ""


def index_from_zip(z, raw=None):
    """The small picture of a deck: per slide its place in the deck (number), id, part, title, hash
    and hidden, and the deck's slide_size and theme_hash. Fetches presentation.xml, every slide's
    XML and the rels files the hashes need; no layouts, masters, themes or media."""
    pkg, picked, fetch = _open(z, raw, None, True)
    fetch(p for _, _, part in picked for p in (part, rels_of(part)))
    used = [pkg.related(part, kind) for _, _, part in picked for kind in ("slideLayout", "notesSlide")]
    fetch([rels_of(u) for u in used if u] + [n for n in z.namelist() if MASTER_RELS.fullmatch(n)])
    sz = pkg.xml(PRESENTATION).find(q("p:sldSz"))
    cx, cy = (int(sz.get("cx")), int(sz.get("cy"))) if sz is not None else (12192000, 6858000)
    return {
        "slide_size": {"width": cx, "height": cy, "width_px": WIDTH_PX, "height_px": round(cy * WIDTH_PX / cx, 2) if cx else 0},
        "theme_hash": theme_hash(pkg),
        "slides": [{"number": number, "id": id_, "part": part, "title": title_of(root), "hash": slide_hash(pkg, part),
                    "hidden": root.get("show") in ("0", "false")}
                   for number, id_, part in picked if (root := pkg.xml(part)) is not None],
    }


def deck_layout(g, drive_id, item_id, item=None, only=None):
    z, raw, _ = open_deck(g, drive_id, item_id, item)
    with z:
        return layout_from_zip(z, raw, only)


def deck_index(g, drive_id, item_id, item=None):
    z, raw, _ = open_deck(g, drive_id, item_id, item)
    with z:
        return index_from_zip(z, raw)
