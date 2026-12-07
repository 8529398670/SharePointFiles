"""DrawingML shape geometry as SVG paths.

A shape's outline comes from a preset (a:prstGeom prst="roundRect", with its adjust values in
a:avLst) or its own a:custGeom. Both are the same small language: guides (a:gd name fmla) that
compute values from the shape's width and height, and paths of moveTo, lnTo, arcTo, quadBezTo,
cubicBezTo and close. The presets' definitions are ECMA-376's, in preset_shapes.xml beside this
file. outline() evaluates either kind and gives SVG path data in the shape's own box: origin at
its top-left, before rotation and flips."""
from __future__ import annotations

import math
import os
import re
import xml.etree.ElementTree as ET
from functools import lru_cache

A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
ANGLE = 60000  # DrawingML angles are 60000ths of a degree
CONSTANTS = {"cd2": 10800000, "cd4": 5400000, "cd8": 2700000, "3cd4": 16200000, "3cd8": 8100000,
             "5cd8": 13500000, "7cd8": 18900000}
DIVIDED = re.compile(r"(w|h|ss)d(\d+)$")
NUMBER = re.compile(r"-?\d+(\.\d+)?$")


class GeometryError(ValueError):
    pass


@lru_cache(maxsize=1)
def presets() -> dict[str, ET.Element]:
    root = ET.parse(os.path.join(os.path.dirname(__file__), "preset_shapes.xml")).getroot()
    return {el.tag.split("}")[-1]: el for el in root}


def _rad(angle: float) -> float:
    return angle / ANGLE * math.pi / 180


def _deg(radians: float) -> float:
    return radians * 180 / math.pi * ANGLE


FORMULAS = {
    "*/": lambda x, y, z: x * y / z if z else 0.0,
    "+-": lambda x, y, z: x + y - z,
    "+/": lambda x, y, z: (x + y) / z if z else 0.0,
    "?:": lambda x, y, z: y if x > 0 else z,
    "abs": lambda x: abs(x),
    "at2": lambda x, y: _deg(math.atan2(y, x)),
    "cat2": lambda x, y, z: x * math.cos(math.atan2(z, y)),
    "cos": lambda x, y: x * math.cos(_rad(y)),
    "max": lambda x, y: max(x, y),
    "min": lambda x, y: min(x, y),
    "mod": lambda x, y, z: math.sqrt(x * x + y * y + z * z),
    "pin": lambda x, y, z: x if y < x else z if y > z else y,
    "sat2": lambda x, y, z: x * math.sin(math.atan2(z, y)),
    "sin": lambda x, y: x * math.sin(_rad(y)),
    "sqrt": lambda x: math.sqrt(max(x, 0.0)),
    "tan": lambda x, y: x * math.tan(_rad(y)),
    "val": lambda x: x,
}


class Guides:
    def __init__(self, w: float, h: float):
        ss, ls = min(w, h), max(w, h)
        self.values: dict[str, float] = {"w": w, "h": h, "l": 0.0, "t": 0.0, "r": w, "b": h, "hc": w / 2,
                                         "vc": h / 2, "ss": ss, "ls": ls, **CONSTANTS}
        self._base = {"w": w, "h": h, "ss": ss}

    def get(self, token: str | None) -> float:
        if token is None:
            return 0.0
        if token in self.values:
            return self.values[token]
        if NUMBER.match(token):
            return float(token)
        m = DIVIDED.match(token)
        if m:
            return self._base[m.group(1)] / int(m.group(2))
        raise GeometryError(f"unknown guide {token}")

    def define(self, gd: ET.Element) -> None:
        op, *args = (gd.get("fmla") or "val 0").split()
        fn = FORMULAS.get(op)
        if fn is None:
            raise GeometryError(f"unknown formula {op}")
        args = args[:fn.__code__.co_argcount]  # a few ECMA definitions carry a stray extra operand
        self.values[gd.get("name", "")] = float(fn(*(self.get(a) for a in args)))


def _fmt(v: float) -> str:
    s = f"{v:.2f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def _arc(cmd: ET.Element, x0: float, y0: float, g: Guides, sx: float, sy: float) -> tuple[str, float, float]:
    """An arcTo: an ellipse arc from the current point, its angles measured from the centre as
    seen on screen, so they are turned into the ellipse's own parameter before drawing."""
    wr, hr = g.get(cmd.get("wR")) * sx, g.get(cmd.get("hR")) * sy
    st, sw = _rad(g.get(cmd.get("stAng"))), _rad(g.get(cmd.get("swAng")))
    if wr <= 0 or hr <= 0 or sw == 0:
        return "", x0, y0

    def param(theta: float) -> float:
        return math.atan2(wr * math.sin(theta), hr * math.cos(theta))

    t1 = param(st)
    cx, cy = x0 - wr * math.cos(t1), y0 - hr * math.sin(t1)
    if abs(sw) >= 2 * math.pi - 1e-9:
        dt = math.copysign(2 * math.pi, sw)
    else:
        dt = param(st + sw) - t1
        if sw > 0:
            while dt <= 0:
                dt += 2 * math.pi
        else:
            while dt >= 0:
                dt -= 2 * math.pi
    parts, t, x, y = [], t1, x0, y0
    steps = 2 if abs(dt) > math.pi else 1
    for _ in range(steps):
        t += dt / steps
        x, y = cx + wr * math.cos(t), cy + hr * math.sin(t)
        parts.append(f"A{_fmt(wr)} {_fmt(hr)} 0 0 {1 if dt > 0 else 0} {_fmt(x)} {_fmt(y)}")
    return " ".join(parts), x, y


def _path(path: ET.Element, g: Guides, w: float, h: float, scale: float) -> str:
    pw, ph = path.get("w"), path.get("h")
    sx = (w / float(pw) if pw and float(pw) else 1.0) * scale
    sy = (h / float(ph) if ph and float(ph) else 1.0) * scale
    out, x, y = [], 0.0, 0.0

    def pt(el: ET.Element) -> tuple[float, float]:
        return g.get(el.get("x")) * sx, g.get(el.get("y")) * sy

    for cmd in path:
        name = cmd.tag.replace(A, "")
        pts = [pt(p) for p in cmd.findall(A + "pt")]
        if name == "moveTo" and pts:
            x, y = pts[0]
            out.append(f"M{_fmt(x)} {_fmt(y)}")
        elif name == "lnTo" and pts:
            if _fmt(pts[0][0]) != _fmt(x) or _fmt(pts[0][1]) != _fmt(y):
                out.append(f"L{_fmt(pts[0][0])} {_fmt(pts[0][1])}")
            x, y = pts[0]
        elif name == "quadBezTo" and len(pts) == 2:
            out.append("Q" + " ".join(f"{_fmt(a)} {_fmt(b)}" for a, b in pts))
            x, y = pts[-1]
        elif name == "cubicBezTo" and len(pts) == 3:
            out.append("C" + " ".join(f"{_fmt(a)} {_fmt(b)}" for a, b in pts))
            x, y = pts[-1]
        elif name == "arcTo":
            d, x, y = _arc(cmd, x, y, g, sx, sy)
            if d:
                out.append(d)
        elif name == "close":
            out.append("Z")
    return " ".join(out)


def outline(geom: ET.Element | None, w: int, h: int, scale: float = 1.0) -> dict | None:
    """The outline of a shape w x h EMU from its a:prstGeom or a:custGeom, scaled by scale (px
    per EMU): {"adjust": {...}, "path_svg": d, "paths": [...] when some part is fill-only or
    stroke-only, "text_rect": {...}}. None when there is nothing to draw or it cannot be read."""
    if geom is None:
        return None
    kind = geom.tag.replace(A, "")
    own_av = geom.find(A + "avLst")
    adjust = {gd.get("name", ""): v for gd in (own_av if own_av is not None else []) if (v := _adj_value(gd)) is not None}
    if kind == "prstGeom":
        definition = presets().get(geom.get("prst", ""))
        if definition is None:
            return {"adjust": adjust} if adjust else None
    elif kind == "custGeom":
        definition = geom
    else:
        return None
    g = Guides(float(w), float(h))
    try:
        av = definition.find(A + "avLst")
        overrides = {gd.get("name"): gd for gd in (own_av if own_av is not None else [])}
        for gd in (av if av is not None else []):
            g.define(overrides.pop(gd.get("name"), gd))
        for gd in overrides.values():
            g.define(gd)
        gd_lst = definition.find(A + "gdLst")
        for gd in (gd_lst if gd_lst is not None else []):
            g.define(gd)
        paths = []
        path_lst = definition.find(A + "pathLst")
        for path in (path_lst if path_lst is not None else []):
            d = _path(path, g, float(w), float(h), scale)
            if d:
                paths.append({"d": d, "fill": path.get("fill", "norm"),
                              "stroke": path.get("stroke", "1") not in ("0", "false")})
        rect = definition.find(A + "rect")
        text_rect = None
        if rect is not None:
            text_rect = {k: round(g.get(rect.get(a)) * scale, 2) for k, a in
                         (("left", "l"), ("top", "t"), ("right", "r"), ("bottom", "b"))}
    except (GeometryError, ValueError, ZeroDivisionError, OverflowError, TypeError):
        return {"adjust": adjust} if adjust else None
    out: dict = {}
    if adjust:
        out["adjust"] = adjust
    if paths:
        out["path_svg"] = " ".join(p["d"] for p in paths)
        if any(p["fill"] != "norm" or not p["stroke"] for p in paths):
            out["paths"] = paths
    if text_rect:
        out["text_rect"] = text_rect
    return out or None


def _adj_value(gd: ET.Element) -> float | int | None:
    parts = (gd.get("fmla") or "").split()
    if len(parts) == 2 and parts[0] == "val" and NUMBER.match(parts[1]):
        v = float(parts[1])
        return int(v) if v.is_integer() else v
    return None
