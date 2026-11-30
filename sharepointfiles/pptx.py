"""Read slide text from a .pptx in place, using HTTP Range reads instead of a full download."""
import io
import re
import xml.etree.ElementTree as ET
import zipfile

import requests

A_NS = "{http://schemas.openxmlformats.org/drawingml/2006/main}"


class HttpRangeFile(io.RawIOBase):
    def __init__(self, url, size, session=None):
        self.url, self.size, self.pos = url, size, 0
        self.s = session or requests.Session()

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
        r = self.s.get(self.url, headers={"Range": f"bytes={self.pos}-{end}"}, timeout=60)
        r.raise_for_status()
        data = r.content
        b[: len(data)] = data
        self.pos += len(data)
        return len(data)


def slide_texts(g, drive_id, item_id):
    it = g.get(f"/drives/{drive_id}/items/{item_id}")
    # downloadUrl is pre-authenticated; sending the Graph bearer header to it is not needed.
    raw = HttpRangeFile(it["@microsoft.graph.downloadUrl"], int(it["size"]))
    with zipfile.ZipFile(io.BufferedReader(raw, buffer_size=256 * 1024)) as z:
        names = sorted((n for n in z.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)),
                       key=lambda n: int(re.findall(r"\d+", n)[-1]))
        for n in names:
            root = ET.fromstring(z.read(n))
            paras = ["".join(t.text or "" for t in p.iter(f"{A_NS}t")) for p in root.iter(f"{A_NS}p")]
            yield n, [p for p in paras if p.strip()]
