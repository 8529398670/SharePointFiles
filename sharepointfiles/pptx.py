"""Read slide text from a .pptx in place, using HTTP Range reads instead of a full download."""
import io
import posixpath
import re
import time
from concurrent.futures import ThreadPoolExecutor
import xml.etree.ElementTree as ET
import zipfile

import requests

A_NS = "{http://schemas.openxmlformats.org/drawingml/2006/main}"


# Slide entries closer together than this are fetched in one Range request, the bytes between
# them included. Kept small: in a deck with media the slides sit between large images, and
# bridging those downloads most of the file.
MERGE_GAP = 64 * 1024
# Range requests in flight at once while prefetching. SharePoint answers 503 to too many.
PARALLEL = 4
# A throttled (429/503) Range request is tried this many times in all, waiting longer each time.
TRIES = 6
# A local file header is 30 bytes plus its name and extra field; this covers any real one.
HEADER_SLACK = 1024


class HttpRangeFile(io.RawIOBase):
    def __init__(self, url, size, session=None):
        self.url, self.size, self.pos = url, size, 0
        self.s = session or requests.Session()
        self.windows = []  # (start, bytes) fetched ahead by prefetch()

    def _get(self, start, end, session=None):
        for attempt in range(TRIES):
            r = (session or self.s).get(self.url, headers={"Range": f"bytes={start}-{end}"}, timeout=120)
            if r.status_code not in (429, 503) or attempt == TRIES - 1:
                break
            try:
                wait = min(int(r.headers.get("Retry-After", "")), 30)
            except ValueError:
                wait = 2 ** attempt
            time.sleep(wait)
        r.raise_for_status()
        return r.content

    def prefetch(self, spans):
        """Fetch these (start, end) byte spans ahead, merging near ones, so later reads
        inside them cost no request. Earlier prefetches stay, so a read can be staged."""
        merged = []
        for start, end in sorted(spans):
            end = min(end, self.size - 1)
            if merged and start - merged[-1][1] <= MERGE_GAP:
                merged[-1][1] = max(merged[-1][1], end)
            else:
                merged.append([start, end])
        # A plain requests.get per span: a Session is not promised to be thread-safe.
        with ThreadPoolExecutor(PARALLEL) as pool:
            data = list(pool.map(lambda span: self._get(*span, session=requests), merged))
        self.windows += [(start, buf) for (start, _), buf in zip(merged, data)]

    def readable(self): return True
    def seekable(self): return True
    def tell(self): return self.pos

    def seek(self, off, whence=0):
        self.pos = {0: off, 1: self.pos + off, 2: self.size + off}[whence]
        return self.pos

    def readinto(self, b):
        if self.pos >= self.size or not len(b):
            return 0
        end = min(self.pos + len(b), self.size) - 1
        for start, buf in self.windows:  # a short read from a window beats a request
            if start <= self.pos < start + len(buf):
                data = buf[self.pos - start:min(end + 1, start + len(buf)) - start]
                break
        else:
            data = self._get(self.pos, end)
        b[: len(data)] = data
        self.pos += len(data)
        return len(data)


def open_deck(g, drive_id, item_id, item=None):
    """(ZipFile, HttpRangeFile, item) for a file read in place. item is the drive item, fetched
    here unless one carrying @microsoft.graph.downloadUrl is given."""
    if not item or "@microsoft.graph.downloadUrl" not in item:
        item = g.get(f"/drives/{drive_id}/items/{item_id}")
    # downloadUrl is pre-authenticated; sending the Graph bearer header to it is not needed.
    raw = HttpRangeFile(item["@microsoft.graph.downloadUrl"], int(item["size"]))
    return zipfile.ZipFile(io.BufferedReader(raw, buffer_size=256 * 1024)), raw, item


def prefetch_entries(z, raw, names):
    """Fetch these zip entries ahead in as few Range requests as merging allows."""
    raw.prefetch([(i.header_offset, i.header_offset + HEADER_SLACK + len(i.filename) + i.compress_size)
                  for i in map(z.getinfo, names)])


def slide_names(z):
    return sorted((n for n in z.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)),
                  key=lambda n: int(re.findall(r"\d+", n)[-1]))


def _texts(el):
    """(text, keep_if_empty) in document order: one per paragraph, and one per table cell (its
    paragraphs joined by newlines) so a table's empty cells keep their place."""
    if el.tag == f"{A_NS}tc":
        yield "\n".join("".join(t.text or "" for t in p.iter(f"{A_NS}t")) for p in el.iter(f"{A_NS}p")).strip(), True
        return
    if el.tag == f"{A_NS}p":
        yield "".join(t.text or "" for t in el.iter(f"{A_NS}t")), False
        return
    for child in el:
        yield from _texts(child)


def paragraphs(root):
    return [text for text, keep in _texts(root) if keep or text.strip()]


PRESENTATION = "ppt/presentation.xml"
PRESENTATION_RELS = "ppt/_rels/presentation.xml.rels"
R_NS = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
P_NS = "{http://schemas.openxmlformats.org/presentationml/2006/main}"


def slide_order(pres, rels):
    """[(id, part)] in deck order from presentation.xml's sldIdLst. rels: {rId: part}. The id is the
    sldId's, which stays the same when slides are reordered."""
    return [(int(s.get("id")), rels[s.get(f"{R_NS}id")]) for s in pres.iter(f"{P_NS}sldId")
            if s.get(f"{R_NS}id") in rels]


def deck_slides(z):
    """[(id, part)] in deck order, reading only presentation.xml and its rels."""
    if PRESENTATION not in z.namelist():
        raise KeyError(PRESENTATION)
    rels = {}
    if PRESENTATION_RELS in z.namelist():
        for rel in ET.fromstring(z.read(PRESENTATION_RELS)):
            target = rel.get("Target", "")
            if rel.get("TargetMode") != "External":
                rels[rel.get("Id")] = target.lstrip("/") if target.startswith("/") else posixpath.normpath(posixpath.join("ppt", target))
    return slide_order(ET.fromstring(z.read(PRESENTATION)), rels)


def parse_slides(text):
    """The slides= selector: comma-separated entries, "id:256" for a slide id, a bare number for a
    place in the deck (1 is the first). [("id" | "number", int)]. Raises SPFError when malformed."""
    from .errors import SPFError

    out = []
    for entry in (e.strip() for e in text.split(",")):
        found = re.fullmatch(r"(id:)?(\d+)", entry)
        if not found:
            raise SPFError(f"slides must be numbers or id:N entries, comma-separated: {entry or 'an empty entry'} is not one", "bad_slides")
        out.append(("id" if found.group(1) else "number", int(found.group(2))))
    return out


def pick_slides(deck, only=None):
    """[(number, id, part)]: the deck's slides (number is the place in the deck from 1), or just
    those `only` (from parse_slides) names, in deck order. Raises SPFError for one the deck lacks."""
    from .errors import SPFError

    numbered = [(i, id_, part) for i, (id_, part) in enumerate(deck, 1)]
    if only is None:
        return numbered
    bad = [f"{'id:' if kind == 'id' else ''}{value}" for kind, value in only
           if not any((id_ if kind == "id" else number) == value for number, id_, _ in numbered)]
    if bad:
        raise SPFError(f"No such slide in this deck ({len(numbered)} slides): {', '.join(bad)}", "no_slide")
    wanted = {(kind, value) for kind, value in only}
    return [s for s in numbered if ("id", s[1]) in wanted or ("number", s[0]) in wanted]


def slide_texts(g, drive_id, item_id, item=None, only=None):
    """(part name, paragraphs, id) per slide, by part-name order; only (from parse_slides) limits
    them to those slides. A slide in no sldIdLst has id 0."""
    z, raw, _ = open_deck(g, drive_id, item_id, item)
    with z:
        prefetch_entries(z, raw, [n for n in (PRESENTATION, PRESENTATION_RELS) if n in z.namelist()])
        deck = deck_slides(z)
        ids = {part: id_ for id_, part in deck}
        names = slide_names(z)
        if only is not None:
            keep = {part for _, _, part in pick_slides(deck, only)}
            names = [n for n in names if n in keep]
        prefetch_entries(z, raw, names)
        for n in names:
            yield n, paragraphs(ET.fromstring(z.read(n))), ids.get(n, 0)


def read_parts(g, drive_id, item_id, parts, max_bytes, item=None):
    """[(name, bytes)] for these zip entries (ppt/media/image3.png), fetching only them.
    Raises SPFError when one is missing or together they pass max_bytes."""
    from .errors import SPFError

    z, raw, _ = open_deck(g, drive_id, item_id, item)
    with z:
        known = set(z.namelist())
        missing = [p for p in parts if p not in known]
        if missing:
            raise SPFError(f"Not in this file: {', '.join(missing)}", "no_part")
        total = sum(z.getinfo(p).file_size for p in parts)
        if total > max_bytes:
            sizes = ", ".join(f"{p} {z.getinfo(p).file_size}" for p in parts)
            raise SPFError(f"Those parts are {total} bytes together, over the {max_bytes}-byte limit of one call "
                           f"({sizes}): ask for fewer at a time, or download the whole file", "too_large")
        prefetch_entries(z, raw, parts)
        return [(p, z.read(p)) for p in parts]
