"""Embedded fonts out of a .pptx as plain TrueType.

PowerPoint stores each embedded font (ppt/fonts/fontN.fntdata) as Embedded OpenType (EOT),
usually with MicroType Express (MTX) compression: LZCOMP over three streams, the first a
compact TrueType (CTF) whose glyf, loca and cvt tables are packed. Word's .odttf parts are
instead plain fonts with the first 32 bytes XORed against the part's GUID.

to_ttf() turns any of these into a TrueType file a browser or OS can load. Pure Python, written
from the W3C MTX submission (https://www.w3.org/Submission/MTX/) with libeot (MPL-2.0) as a
reference for its details. hdmx and VDMX, which MTX packs and nothing needs, are dropped."""
from __future__ import annotations

import re
import struct

EOT_VERSIONS = (0x00010000, 0x00020001, 0x00020002)
TTEMBED_TTCOMPRESSED = 0x00000004
TTEMBED_XORENCRYPTDATA = 0x10000000
SFNT_SIGNATURES = (b"\x00\x01\x00\x00", b"true", b"OTTO")


class FontError(ValueError):
    pass


# --- MTX: LZCOMP with adaptive Huffman ------------------------------------------------------

class _Bits:
    __slots__ = ("data", "pos", "buf", "left")

    def __init__(self, data: bytes):
        self.data, self.pos, self.buf, self.left = data, 0, 0, 0

    def bit(self) -> int:
        if not self.left:
            if self.pos >= len(self.data):
                raise FontError("MTX data ends early")
            self.buf, self.left = self.data[self.pos], 8
            self.pos += 1
        self.left -= 1
        return (self.buf >> self.left) & 1

    def value(self, n: int) -> int:
        v = 0
        for _ in range(n):
            v = (v << 1) | self.bit()
        return v


class _AHuff:
    """Adaptive Huffman coder over symbols 0..size-1, node 1 the root."""

    def __init__(self, bits: _Bits, size: int):
        self.bits = bits
        n = 2 * size
        self.up = [0] * n
        self.left = [-1] * n
        self.right = [-1] * n
        self.code = [-1] * n
        self.weight = [1] * n
        self.weight[0] = -1
        for i in range(2, n):
            self.up[i] = i // 2
        for i in range(1, size):
            self.left[i], self.right[i] = 2 * i, 2 * i + 1
        self.index = [size + i for i in range(size)]
        for i in range(size):
            self.code[size + i] = i
        for i in range(size - 1, 0, -1):
            self.weight[i] = self.weight[2 * i] + self.weight[2 * i + 1]
        if 256 < size < 512:
            self._update(self.index[256])
            self._update(self.index[257])
            for _ in range(12):
                self._update(self.index[size - 3])
            for _ in range(6):
                self._update(self.index[size - 2])
        else:
            for _ in range(2):
                for i in range(size):
                    self._update(self.index[i])

    def _swap(self, a: int, b: int) -> None:
        up, left, right, code, weight = self.up, self.left, self.right, self.code, self.weight
        left[a], left[b] = left[b], left[a]
        right[a], right[b] = right[b], right[a]
        code[a], code[b] = code[b], code[a]
        weight[a], weight[b] = weight[b], weight[a]
        for node in (a, b):
            if code[node] < 0:
                up[left[node]] = up[right[node]] = node
            else:
                self.index[code[node]] = node

    def _update(self, a: int) -> None:
        weight, up = self.weight, self.up
        while a != 1:
            w = weight[a]
            if weight[a - 1] == w:
                b = a - 1
                while weight[b - 1] == w:
                    b -= 1
                if b > 1:
                    self._swap(a, b)
                    a = b
            weight[a] = w + 1
            a = up[a]
        weight[1] += 1

    def read(self) -> int:
        a, bit, left, right, code = 1, self.bits.bit, self.left, self.right, self.code
        while True:
            a = right[a] if bit() else left[a]
            symbol = code[a]
            if symbol >= 0:
                break
        self._update(a)
        return symbol


PRELOAD = bytes(v for k in range(32) for j in range(96) for v in (k, j)) + bytes(j for j in range(256) for _ in range(4))
MAX_BLOCK = 64 * 1024 * 1024


def _lzcomp(data: bytes, version: int) -> bytes:
    bits = _Bits(data)
    run_length = False if version == 1 else bool(bits.bit())
    dist_coder, len_coder = _AHuff(bits, 8), _AHuff(bits, 8)
    out_len = bits.value(24)
    if out_len > MAX_BLOCK:
        raise FontError("MTX block too large")
    ranges = 1
    while 1 + (1 << (3 * ranges)) - 1 < out_len:
        ranges += 1
    dup2 = 256 + 8 * ranges
    dup4, dup6 = dup2 + 1, dup2 + 2
    sym_coder = _AHuff(bits, dup6 + 1)
    buf = bytearray(PRELOAD)
    base = len(PRELOAD)
    pos = 0
    while pos < out_len:
        s = sym_coder.read()
        if s < 256:
            buf.append(s)
            pos += 1
        elif s in (dup2, dup4, dup6):
            buf.append(buf[base + pos - (2 if s == dup2 else 4 if s == dup4 else 6)])
            pos += 1
        else:
            b = s - 256
            n_dist, b = b // 8 + 1, b % 8
            value = 0
            while True:
                value = (value << 2) | (b & 3)
                if value > out_len:
                    raise FontError("MTX copy length out of range")
                if not b & 4:
                    break
                b = len_coder.read()
            length = value + 2
            distance = 0
            for _ in range(n_dist):
                distance = (distance << 3) | dist_coder.read()
            distance += 1
            if distance >= 512:
                length += 1
            if length > out_len - pos or distance + length - 1 > pos + base:
                raise FontError("MTX copy out of range")
            start = base + pos - distance - length + 1
            for j in range(length):
                buf.append(buf[start + j])
            pos += length
    out = bytes(buf[base:])
    return _unrun(out) if run_length else out


def _unrun(data: bytes) -> bytes:
    if not data:
        return data
    escape, out, i = data[0], bytearray(), 1
    while i < len(data):
        v = data[i]
        if v != escape:
            out.append(v)
            i += 1
        elif i + 1 < len(data) and data[i + 1] == 0:
            out.append(escape)
            i += 2
        elif i + 2 < len(data):
            out += bytes([data[i + 2]]) * data[i + 1]
            i += 3
        else:
            raise FontError("run-length data ends early")
    return bytes(out)


def unpack_mtx(data: bytes) -> list[bytes]:
    """The three decompressed MTX streams: the CTF font, push data, and glyph code."""
    if len(data) < 10:
        raise FontError("MTX header too short")
    version = data[0]
    off1, off2 = int.from_bytes(data[4:7], "big"), int.from_bytes(data[7:10], "big")
    if not 10 <= off1 <= off2 <= len(data):
        raise FontError("MTX block offsets are out of range")
    return [_lzcomp(data[a:b], version) for a, b in ((10, off1), (off1, off2), (off2, len(data)))]


# --- CTF: rebuild glyf, loca and cvt --------------------------------------------------------

class _Reader:
    __slots__ = ("data", "pos")

    def __init__(self, data: bytes, pos: int = 0):
        self.data, self.pos = data, pos

    def take(self, n: int) -> bytes:
        if self.pos + n > len(self.data):
            raise FontError("compressed font ends early")
        b = self.data[self.pos:self.pos + n]
        self.pos += n
        return b

    def u8(self) -> int:
        return self.take(1)[0]

    def s16(self) -> int:
        return struct.unpack(">h", self.take(2))[0]

    def u16(self) -> int:
        return struct.unpack(">H", self.take(2))[0]

    def u255(self) -> int:
        c = self.u8()
        return self.u16() if c == 253 else 253 + self.u8() if c == 255 else 506 + self.u8() if c == 254 else c

    def s255(self) -> int:
        c = self.u8()
        if c == 253:
            return self.s16()
        sign = 1
        if c == 250:
            sign, c = -1, self.u8()
        return sign * (250 + self.u8() if c == 255 else 500 + self.u8() if c == 254 else c)


def _triplets() -> list[tuple[int, int, int, int, int, int, int]]:
    """(bytes, xbits, ybits, dx, dy, xsign, ysign) for flag & 0x7F, per the MTX triplet table."""
    t = []
    for d in (0, 256, 512, 768, 1024):
        t += [(2, 0, 8, 0, d, 0, -1), (2, 0, 8, 0, d, 0, 1)]
    for d in (0, 256, 512, 768, 1024):
        t += [(2, 8, 0, d, 0, -1, 0), (2, 8, 0, d, 0, 1, 0)]
    signs = ((-1, -1), (1, -1), (-1, 1), (1, 1))
    for dx in (1, 17, 33, 49):
        for dy in (1, 17, 33, 49):
            t += [(2, 4, 4, dx, dy, sx, sy) for sx, sy in signs]
    for dx in (1, 257, 513):
        for dy in (1, 257, 513):
            t += [(3, 8, 8, dx, dy, sx, sy) for sx, sy in signs]
    t += [(4, 12, 12, 0, 0, sx, sy) for sx, sy in signs]
    t += [(5, 16, 16, 0, 0, sx, sy) for sx, sy in signs]
    return t


TRIPLETS = _triplets()
assert len(TRIPLETS) == 128


def _push(push: _Reader, count: int) -> bytes:
    """Rebuild a glyph's PUSH instructions from MTX's push stream and hop codes."""
    values: list[int] = []
    while len(values) < count:
        code = push.data[push.pos] if push.pos < len(push.data) else None
        if code in (0xFB, 0xFC):
            need = 3 if code == 0xFB else 5
            if count - len(values) < need or len(values) < 2:
                raise FontError("bad hop code in push data")
            push.pos += 1
            a = values[-2]
            values += [a, push.s255(), a]
            if code == 0xFC:
                values += [push.s255(), a]
        else:
            values.append(push.s255())
    out = bytearray()
    i = 0
    while i < len(values):
        is_byte = 0 <= values[i] < 256
        j = i
        while j < len(values) and j - i < 255 and (0 <= values[j] < 256) == is_byte:
            j += 1
        run = values[i:j]
        if len(run) < 8:
            out.append((0xB0 if is_byte else 0xB8) | (len(run) - 1))
        else:
            out += bytes([0x40 if is_byte else 0x41, len(run)])
        out += bytes(run) if is_byte else b"".join(struct.pack(">h", v) for v in run)
        i = j
    return bytes(out)


def _instructions(glyph: _Reader, push: _Reader, code: _Reader) -> bytes:
    ins = _push(push, glyph.u255()) + code.take(glyph.u255())
    if len(ins) > 0xFFFF:
        raise FontError("glyph instructions too long")
    return ins


def _simple_glyph(n_contours: int, bbox: tuple[int, int, int, int] | None, glyph: _Reader, push: _Reader,
                  code: _Reader) -> bytes:
    ends, total = [], 0
    for i in range(n_contours):
        total += glyph.u255() + (1 if i == 0 else 0)
        ends.append(total - 1)
    flags = glyph.take(total)
    xs, ys, x, y = [], [], 0, 0
    min_x = min_y = 32767
    max_x = max_y = -32768
    for f in flags:
        n, xb, yb, dx0, dy0, sx, sy = TRIPLETS[f & 0x7F]
        raw = int.from_bytes(glyph.take(n - 1), "big")
        rest = (n - 1) * 8 - xb - yb
        vx, vy = (raw >> (yb + rest)) & ((1 << xb) - 1), (raw >> rest) & ((1 << yb) - 1)
        dx, dy = sx * (vx + dx0), sy * (vy + dy0)
        x, y = x + dx, y + dy
        if not (-32768 <= x <= 32767 and -32768 <= y <= 32767):
            raise FontError("glyph coordinate out of range")
        xs.append(dx)
        ys.append(dy)
        min_x, max_x, min_y, max_y = min(min_x, x), max(max_x, x), min(min_y, y), max(max_y, y)
    if bbox is None:
        bbox = (min_x, min_y, max_x, max_y) if total else (0, 0, 0, 0)
    ins = _instructions(glyph, push, code)
    out = bytearray(struct.pack(">h4h", n_contours, *bbox))
    out += struct.pack(f">{len(ends)}H", *ends)
    out += struct.pack(">H", len(ins)) + ins
    xbytes, ybytes = bytearray(), bytearray()
    for i, f in enumerate(flags):
        out_flag = 0 if f & 0x80 else 1
        for d, buf, short, same in ((xs[i], xbytes, 0x02, 0x10), (ys[i], ybytes, 0x04, 0x20)):
            if i and d == 0:
                out_flag |= same
            elif -256 < d < 256:
                out_flag |= short | (same if d >= 0 else 0)
                buf.append(abs(d))
            else:
                buf += struct.pack(">h", d)
        out.append(out_flag)
    return bytes(out + xbytes + ybytes)


def _composite_glyph(glyph: _Reader, push: _Reader, code: _Reader) -> bytes:
    out = bytearray(struct.pack(">h", -1)) + glyph.take(8)
    while True:
        flags = glyph.u16()
        out += struct.pack(">H", flags) + glyph.take(2) + glyph.take(4 if flags & 0x1 else 2)
        out += glyph.take(8 if flags & 0x80 else 4 if flags & 0x40 else 2 if flags & 0x8 else 0)
        if not flags & 0x20:
            break
    if flags & 0x100:
        ins = _instructions(glyph, push, code)
        out += struct.pack(">H", len(ins)) + ins
    return bytes(out)


def _glyph(glyph: _Reader, push: _Reader, code: _Reader) -> bytes:
    n = glyph.s16()
    if n < 0:
        return _composite_glyph(glyph, push, code)
    bbox = None
    if n == 0x7FFF:
        n = glyph.s16()
        bbox = tuple(glyph.s16() for _ in range(4))
    if n == 0:
        return b""
    return _simple_glyph(n, bbox, glyph, push, code)  # type: ignore[arg-type]


def _cvt(ctf: bytes, offset: int) -> bytes:
    r = _Reader(ctf, offset)
    out, last = bytearray(), 0
    for _ in range(r.u16()):
        c = r.u8()
        v = 238 * (c - 247) + r.u8() if c >= 248 else -(238 * (c - 239) + r.u8()) if c >= 239 else r.s16() if c == 238 else c
        last = (last + v + 0x8000) % 0x10000 - 0x8000
        out += struct.pack(">h", last)
    return bytes(out)


def ctf_to_sfnt(ctf: bytes, push: bytes, code: bytes) -> bytes:
    r = _Reader(ctf)
    r.take(4)
    n_tables = r.u16()
    r.take(6)
    entries = {}
    for _ in range(n_tables):
        tag = r.take(4).decode("latin-1")
        r.take(4)
        offset, length = struct.unpack(">II", r.take(8))
        if offset + length > len(ctf) and tag not in ("glyf", "loca", "cvt "):
            raise FontError(f"table {tag} lies outside the font")
        entries[tag] = (offset, length)
    tables: dict[str, bytes] = {}
    for tag, (offset, length) in entries.items():
        if tag in ("hdmx", "VDMX", "loca", "glyf"):
            continue
        tables[tag] = _cvt(ctf, offset) if tag == "cvt " else ctf[offset:offset + length]
    for need in ("head", "maxp", "hmtx"):
        if need not in tables:
            raise FontError(f"compressed font has no {need} table")
    head = bytearray(tables["head"])
    if len(head) < 54:
        raise FontError("head table too short")
    if "glyf" in entries:
        n_glyphs = struct.unpack(">H", tables["maxp"][4:6])[0]
        glyph, push_r, code_r = _Reader(ctf, entries["glyf"][0]), _Reader(push), _Reader(code)
        glyf, offsets = bytearray(), [0]
        for _ in range(n_glyphs):
            glyf += _glyph(glyph, push_r, code_r)
            glyf += b"\0" * (-len(glyf) % 4)
            offsets.append(len(glyf))
        long_loca = offsets[-1] > 0x1FFFE or struct.unpack(">h", head[50:52])[0] != 0
        head[50:52] = struct.pack(">h", 1 if long_loca else 0)
        tables["glyf"] = bytes(glyf)
        tables["loca"] = struct.pack(f">{len(offsets)}{'I' if long_loca else 'H'}",
                                     *(offsets if long_loca else [o // 2 for o in offsets]))
    tables["head"] = bytes(head)
    return build_sfnt(tables, b"\x00\x01\x00\x00" if "glyf" in tables else b"OTTO")


def _checksum(data: bytes) -> int:
    data += b"\0" * (-len(data) % 4)
    return sum(struct.unpack(f">{len(data) // 4}I", data)) & 0xFFFFFFFF


def build_sfnt(tables: dict[str, bytes], signature: bytes = b"\x00\x01\x00\x00") -> bytes:
    """A TrueType/OpenType file from its tables: sorted directory, padding and checksums."""
    tags = sorted(tables)
    n = len(tags)
    pw = 1
    while pw * 2 <= n:
        pw *= 2
    header = signature + struct.pack(">HHHH", n, pw * 16, pw.bit_length() - 1, n * 16 - pw * 16)
    head = bytearray(tables["head"]) if "head" in tables else None
    if head is not None:
        head[8:12] = b"\0\0\0\0"
        tables = {**tables, "head": bytes(head)}
    offset = 12 + 16 * n
    directory, body = bytearray(), bytearray()
    for tag in tags:
        data = tables[tag]
        directory += tag.encode("latin-1") + struct.pack(">III", _checksum(data), offset + len(body), len(data))
        body += data + b"\0" * (-len(data) % 4)
    font = bytearray(header + directory + body)
    if head is not None:
        at = 12 + 16 * n + sum(len(tables[t]) + (-len(tables[t]) % 4) for t in tags[:tags.index("head")]) + 8
        font[at:at + 4] = struct.pack(">I", (0xB1B0AFBA - _checksum(bytes(font))) & 0xFFFFFFFF)
    return bytes(font)


# --- EOT and ODTTF wrappers -----------------------------------------------------------------

def is_eot(data: bytes) -> bool:
    return len(data) >= 36 and struct.unpack("<I", data[8:12])[0] in EOT_VERSIONS and data[34:36] == b"LP"


def eot_info(data: bytes) -> dict:
    """The EOT header's sizes, flags and family name."""
    eot_size, font_size, version, flags = struct.unpack("<IIII", data[:16])
    info = {"version": version, "flags": flags, "font_size": font_size, "fs_type": struct.unpack("<H", data[32:34])[0],
            "compressed": bool(flags & TTEMBED_TTCOMPRESSED), "xor": bool(flags & TTEMBED_XORENCRYPTDATA)}
    if eot_size > len(data) or font_size > eot_size:
        raise FontError("EOT sizes do not fit the data")
    info["font_offset"] = eot_size - font_size
    try:
        size = struct.unpack("<H", data[82:84])[0]
        info["family"] = data[84:84 + size].decode("utf-16-le")
    except (struct.error, UnicodeDecodeError):
        pass
    return info


def eot_to_ttf(data: bytes) -> bytes:
    info = eot_info(data)
    font = data[info["font_offset"]:info["font_offset"] + info["font_size"]]
    if info["xor"]:
        font = bytes(b ^ 0x50 for b in font)
    if info["compressed"]:
        return ctf_to_sfnt(*unpack_mtx(font))
    return font


GUID = re.compile(r"\{?([0-9A-Fa-f]{8})-?([0-9A-Fa-f]{4})-?([0-9A-Fa-f]{4})-?([0-9A-Fa-f]{4})-?([0-9A-Fa-f]{12})\}?")


def deobfuscate_odttf(data: bytes, part_name: str) -> bytes:
    """Undo the GUID XOR of an obfuscated font part (ECMA-376 Part 2, 9.6.2.1)."""
    m = GUID.search(part_name.rsplit("/", 1)[-1])
    if not m:
        raise FontError("obfuscated font part has no GUID in its name")
    key = bytes.fromhex("".join(m.groups()))[::-1]
    head = bytes(b ^ key[i % 16] for i, b in enumerate(data[:32]))
    return head + data[32:]


def to_ttf(data: bytes, part_name: str = "") -> bytes:
    """TrueType/OpenType bytes from an embedded font part: EOT (compressed or not), an
    obfuscated .odttf, or a font that is already plain."""
    if data[:4] in SFNT_SIGNATURES:
        return data
    if is_eot(data):
        return eot_to_ttf(data)
    if GUID.search(part_name.rsplit("/", 1)[-1]):
        out = deobfuscate_odttf(data, part_name)
        if out[:4] in SFNT_SIGNATURES:
            return out
    raise FontError("not an EOT, obfuscated or plain font")
