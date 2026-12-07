"""Read an Excel workbook (.xlsx) in place: its sheets, tables and named ranges,
and the cells of one sheet (a range of it, or as much as a cell limit allows) as
values, formulas and comments, or as a Markdown table. Read with HTTP Range
reads: the workbook's small parts, the shared text, and only the sheet asked
for, streamed and left as soon as the range is read.

Values are the ones Excel saved with the file: formulas are not recalculated.
Numbers in a date or time format come back as ISO dates and times.
"""
import datetime
import hashlib
import posixpath
import re
import xml.etree.ElementTree as ET

from .pptx import open_deck, prefetch_entries

S = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
DC = "{http://purl.org/dc/elements/1.1/}"
CP = "{http://schemas.openxmlformats.org/package/2006/metadata/core-properties}"
DCTERMS = "{http://purl.org/dc/terms/}"

EXTENSIONS = (".xlsx", ".xlsm", ".xltx", ".xltm")
MAX_ROWS, MAX_COLS = 1048576, 16384
# Built-in number formats that show a date or time.
DATE_FORMATS = set(range(14, 23)) | {45, 46, 47}


# --- addresses -----------------------------------------------------------------------------------


def col_number(letters):
    n = 0
    for ch in letters.upper():
        n = n * 26 + ord(ch) - 64
    return n


def col_letters(n):
    out = ""
    while n:
        n, rest = divmod(n - 1, 26)
        out = chr(65 + rest) + out
    return out


def split_ref(ref):
    found = re.fullmatch(r"\$?([A-Za-z]{1,3})\$?(\d+)", ref)
    if not found:
        raise ValueError(ref)
    return int(found.group(2)), col_number(found.group(1))


def address(row, col):
    return f"{col_letters(col)}{row}"


def range_text(r1, c1, r2, c2):
    first, last = address(r1, c1), address(r2, c2)
    return first if first == last else f"{first}:{last}"


def parse_range(text):
    """A1:F50, A1, B:D (whole columns), 5:20 (whole rows) or F5:F (to the sheet's end) as
    (first row, first column, last row, last column); a missing end is None. Raises SPFError."""
    from .errors import SPFError

    text = text.strip().replace("$", "").upper()
    m = re.fullmatch(r"([A-Z]{0,3})(\d*)(?::([A-Z]{0,3})(\d*))?", text)
    if not text or not m or (not m.group(1) and not m.group(2)):
        raise SPFError(f"range must be such as A1:F50, B:D or 5:20, not {text or 'empty'}", "bad_range")
    a_col, a_row, b_col, b_row = m.groups()
    if m.group(3) is None and m.group(4) is None:
        b_col, b_row = a_col, a_row
    r1 = int(a_row) if a_row else 1
    c1 = col_number(a_col) if a_col else 1
    r2 = int(b_row) if b_row else None  # F5:F: to the sheet's end
    c2 = col_number(b_col) if b_col else None
    if not a_col and not b_col:
        c1, c2 = 1, None                # 5:20: whole rows
    if not a_row and not b_row:
        r1, r2 = 1, None                # B:D: whole columns
    if r1 < 1 or c1 < 1 or (r2 is not None and r2 < r1) or (c2 is not None and c2 < c1) \
            or r1 > MAX_ROWS or c1 > MAX_COLS:
        raise SPFError(f"range {text} runs backwards or off the sheet", "bad_range")
    return r1, c1, r2, c2


# --- formulas ------------------------------------------------------------------------------------


CELL_REF = re.compile(r"(?<![A-Za-z0-9_.$])(\$?)([A-Z]{1,3})(\$?)(\d+)(?![A-Za-z0-9_(])")


def shift_formula(formula, rows, cols):
    """A shared formula as it reads in a cell rows down and cols across from where it was written:
    relative references move, $-anchored ones and text in quotes do not."""
    def move(m):
        col_abs, col, row_abs, row = m.groups()
        new_col = col_number(col) + (0 if col_abs else cols)
        new_row = int(row) + (0 if row_abs else rows)
        if new_col < 1 or new_row < 1:
            return "#REF!"
        return f"{col_abs}{col_letters(new_col)}{row_abs}{new_row}"

    # Leave "text" and 'sheet names' alone; shift what is between them.
    pieces = re.split(r"(\"(?:[^\"]|\"\")*\"|'(?:[^']|'')*')", formula)
    return "".join(p if i % 2 else CELL_REF.sub(move, p) for i, p in enumerate(pieces))


# --- the package ---------------------------------------------------------------------------------


def _rels(z, part):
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


def workbook_part(z):
    for target, kind, _ in _rels(z, "").values():
        if kind == "officeDocument":
            return target
    if "xl/workbook.xml" in z.namelist():
        return "xl/workbook.xml"
    raise KeyError("xl/workbook.xml")


def _text(el):
    """The text of a shared string or inline string: its runs, without phonetic guides."""
    if el is None:
        return ""
    t = el.find(S + "t")
    if t is not None:
        return t.text or ""
    return "".join((r.findtext(S + "t") or "") for r in el.findall(S + "r"))


def _is_date_format(code):
    # Drop [colors]/[conditions], "quoted text" and \escaped characters, then look for date letters.
    bare = re.sub(r'\[[^\]]*\]|"[^"]*"|\\.|_.|\*.', "", code)
    return bool(re.search(r"[dmyhs]", bare, re.IGNORECASE)) and "General" not in code


class Workbook:
    """What every reading of the workbook needs: its sheets, shared text and date formats."""

    def __init__(self, z, raw=None, strings=True):
        self.z = z
        names = set(z.namelist())
        self.part = workbook_part(z)
        self.rels = _rels(z, self.part)
        by_kind = {}
        for target, kind, external in self.rels.values():
            if not external:
                by_kind.setdefault(kind, target)
        small = [n for n in (self.part, by_kind.get("styles"), "docProps/core.xml") if n and n in names]
        small += [n for n in names if n.endswith(".rels") or n.startswith("xl/tables/")]
        if strings and by_kind.get("sharedStrings") in names:
            small.append(by_kind["sharedStrings"])
        if raw is not None:
            prefetch_entries(z, raw, small)
        root = ET.fromstring(z.read(self.part))
        pr = root.find(S + "workbookPr")
        self.date1904 = pr is not None and pr.get("date1904", "").lower() in ("1", "true")
        self.sheets = []
        for number, sheet in enumerate(root.iter(S + "sheet"), 1):
            target = self.rels.get(sheet.get(R + "id"))
            self.sheets.append({
                "number": number, "name": sheet.get("name", ""), "state": sheet.get("state", "visible"),
                "kind": {"chartsheet": "chart", "dialogsheet": "dialog"}.get(target[1] if target else "", "worksheet"),
                "part": target[0] if target else ""})
        self.names = []
        for defined in root.iter(S + "definedName"):
            if defined.get("hidden") in ("1", "true") or defined.get("name", "").startswith("_xlnm._Filter"):
                continue
            entry = {"name": defined.get("name", ""), "refers_to": defined.text or ""}
            if defined.get("localSheetId") is not None:
                index = int(defined.get("localSheetId"))
                if 0 <= index < len(self.sheets):
                    entry["sheet"] = self.sheets[index]["name"]
            self.names.append(entry)
        self.strings_part = by_kind.get("sharedStrings")
        self.strings = None
        if strings:
            self.strings = []
            if self.strings_part in names:
                for _, si in ET.iterparse(z.open(self.strings_part)):
                    if si.tag == S + "si":
                        self.strings.append(_text(si))
                        si.clear()
        self.date_styles = set()
        styles = by_kind.get("styles")
        if styles in names:
            st = ET.fromstring(z.read(styles))
            custom = {int(f.get("numFmtId")): f.get("formatCode", "") for f in st.iter(S + "numFmt")}
            xfs = st.find(S + "cellXfs")
            for index, xf in enumerate(xfs.findall(S + "xf") if xfs is not None else []):
                fmt = int(xf.get("numFmtId", "0"))
                if fmt in DATE_FORMATS or (fmt in custom and _is_date_format(custom[fmt])):
                    self.date_styles.add(index)

    def sheet(self, wanted):
        """A sheet by its name (case ignored) or its place from 1; the first worksheet when empty."""
        from .errors import SPFError

        worksheets = [s for s in self.sheets if s["kind"] == "worksheet"]
        if not wanted:
            if not worksheets:
                raise SPFError("this workbook has no worksheets", "no_sheet")
            visible = [s for s in worksheets if s["state"] == "visible"]
            return (visible or worksheets)[0]
        for s in self.sheets:
            if s["name"].lower() == wanted.lower():
                break
        else:
            s = self.sheets[int(wanted) - 1] if wanted.isdigit() and 1 <= int(wanted) <= len(self.sheets) else None
        if s is None:
            names = ", ".join(x["name"] for x in self.sheets)
            raise SPFError(f"No sheet {wanted!r} in this workbook; its sheets are: {names}", "no_sheet")
        if s["kind"] != "worksheet":
            raise SPFError(f"{s['name']} is a {s['kind']} sheet, with no cells: sp_render draws it", "no_sheet")
        return s

    def date_value(self, number):
        base = datetime.datetime(1904, 1, 1) if self.date1904 else datetime.datetime(1899, 12, 30)
        if not self.date1904 and number < 61:
            number += 1                 # Excel counts a 29 February 1900 that never was
        try:
            moment = base + datetime.timedelta(days=number)
        except OverflowError:
            return number
        moment = moment.replace(microsecond=0) + datetime.timedelta(seconds=round(moment.microsecond / 1e6))
        if number < 1:
            return moment.time().isoformat()
        if moment.time() == datetime.time(0):
            return moment.date().isoformat()
        return moment.isoformat()


# --- the overview --------------------------------------------------------------------------------


def _dimension(z, part):
    """A sheet's own record of its used range (<dimension ref="A1:F50"/>), read from its start."""
    if part not in z.namelist():
        return ""
    try:
        for _, el in ET.iterparse(z.open(part), events=("start",)):
            if el.tag == S + "dimension":
                return el.get("ref", "")
            if el.tag == S + "sheetData":
                return ""
    except ET.ParseError:
        return ""
    return ""


def _tables(z, part):
    out = []
    for target, kind, external in _rels(z, part).values():
        if kind != "table" or external or target not in z.namelist():
            continue
        table = ET.fromstring(z.read(target))
        out.append({"name": table.get("displayName") or table.get("name", ""), "range": table.get("ref", ""),
                    "columns": [c.get("name", "") for c in table.iter(S + "tableColumn")]})
    return out


def _crc(z, part):
    return f"{z.getinfo(part).CRC:08x}" if part in z.namelist() else ""


def sheet_hash(z, book, part):
    """16 hex characters from the zip's directory (free): the sheet's own XML, its comments and
    tables, and the shared text every sheet's cells may point into."""
    linked = sorted(t for t, kind, ext in _rels(z, part).values() if not ext and kind in ("comments", "table"))
    digest = hashlib.sha256()
    for name in [part, *linked, book.strings_part or ""]:
        digest.update(f"{name}\0{_crc(z, name)}\n".encode())
    return digest.hexdigest()[:16]


def properties(z):
    props = {}
    if "docProps/core.xml" in z.namelist():
        core = ET.fromstring(z.read("docProps/core.xml"))
        for key, path in (("title", DC + "title"), ("author", DC + "creator"),
                          ("last_modified_by", CP + "lastModifiedBy"), ("modified", DCTERMS + "modified")):
            el = core.find(path)
            if el is not None and (el.text or "").strip():
                props[key] = el.text.strip()
    return props


def overview_zip(z, raw=None):
    """The sheets (with used range, tables and hash), named ranges and properties: no cells read,
    and no shared text."""
    book = Workbook(z, raw, strings=False)
    sheets = []
    for s in book.sheets:
        entry = {k: s[k] for k in ("number", "name", "state", "kind")}
        if s["kind"] == "worksheet":
            entry["dimension"] = _dimension(z, s["part"])
            entry["tables"] = _tables(z, s["part"])
        entry["hash"] = sheet_hash(z, book, s["part"])
        sheets.append(entry)
    return {"sheets": sheets, "names": book.names, "properties": properties(z)}


# --- cells ---------------------------------------------------------------------------------------


def _comments(z, part):
    for target, kind, external in _rels(z, part).values():
        if kind != "comments" or external or target not in z.namelist():
            continue
        root = ET.fromstring(z.read(target))
        authors = [a.text or "" for a in root.iter(S + "author")]
        out = {}
        for c in root.iter(S + "comment"):
            index = int(c.get("authorId", "0"))
            text = "".join(t.text or "" for t in c.find(S + "text").iter(S + "t")) if c.find(S + "text") is not None else ""
            out[c.get("ref", "")] = {"author": authors[index] if index < len(authors) else "", "text": text.strip()}
        return out
    return {}


def read_cells_zip(z, raw=None, sheet="", cell_range="", max_cells=5000):
    """One sheet's cells in a range: values as a grid (a row per sheet row, a value per column,
    None for an empty cell), formulas and comments by address, and merged ranges when the
    sheet was read to its end. A range with no end stops at max_cells, saying where to go on."""
    book = Workbook(z, raw)
    s = book.sheet(sheet)
    asked = parse_range(cell_range) if cell_range.strip() else None
    r1, c1, r2, c2 = asked or (1, 1, None, None)
    rows, formulas, shared, last_col, last_row = {}, {}, {}, 0, 0
    cells, truncated, next_row, reached_end = 0, False, None, True
    merged = []
    row_number, col_number_now = 0, 0
    stream = ET.iterparse(z.open(s["part"]), events=("start", "end"))
    for event, el in stream:
        tag = el.tag
        if event == "start":
            if tag == S + "row":
                row_number = int(el.get("r") or row_number + 1)
                col_number_now = 0
                if r2 is not None and row_number > r2:
                    reached_end = False
                    break
            continue
        if tag == S + "c":
            ref = el.get("r")
            if ref:
                row_number, col_number_now = split_ref(ref)
            else:
                col_number_now += 1
            row, col = row_number, col_number_now
            f = el.find(S + "f")
            if f is not None and f.get("t") == "shared" and f.get("si") is not None and f.text:
                shared[f.get("si")] = (f.text, row, col)
            if row < r1 or col < c1 or (c2 is not None and col > c2):
                el.clear()
                continue
            value = _value(el, book)
            formula = None
            if f is not None:
                if f.text:
                    formula = f.text
                elif f.get("t") == "shared" and f.get("si") in shared:
                    text, at_row, at_col = shared[f.get("si")]
                    formula = shift_formula(text, row - at_row, col - at_col)
            el.clear()
            if value is None and formula is None:
                continue
            if row not in rows and cells >= max_cells and r2 is None:
                truncated, next_row, reached_end = True, row, False
                break
            rows.setdefault(row, {})[col] = value
            if formula is not None:
                formulas[address(row, col)] = "=" + formula
            cells += 1
            last_col, last_row = max(last_col, col), max(last_row, row)
            if cells > max_cells and r2 is not None:
                from .errors import SPFError
                raise SPFError(f"range {cell_range} holds more than {max_cells} cells: ask for a smaller range, "
                               "or raise max_cells", "too_large")
        elif tag == S + "row":
            el.clear()
        elif tag == S + "mergeCell":
            merged.append(el.get("ref", ""))
    # What comes back: from the range's start to its last cell with something in it.
    end_row = next_row - 1 if truncated else last_row
    end_col = max(last_col, c1)
    grid = [[rows.get(r, {}).get(c) for c in range(c1, end_col + 1)] for r in range(r1, end_row + 1)]
    result = {"sheet": s["name"], "sheet_number": s["number"],
              "range": range_text(r1, c1, end_row, end_col) if grid else "",
              "rows": grid, "formulas": formulas, "cell_count": cells}
    if truncated:
        result["truncated"] = True
        result["next_range"] = (f"{address(next_row, c1)}:{col_letters(c2)}" if c2 is not None
                                else f"{next_row}:{MAX_ROWS}" if c1 == 1 else f"{address(next_row, c1)}:XFD")
    comments = {ref: c for ref, c in _comments(z, s["part"]).items()
                if _inside(ref, r1, c1, end_row, end_col)}
    if comments:
        result["comments"] = comments
    if reached_end:
        result["merged"] = [m for m in merged if _overlaps(m, r1, c1, end_row, end_col)]
    return result


def _inside(ref, r1, c1, r2, c2):
    try:
        row, col = split_ref(ref)
    except ValueError:
        return False
    return r1 <= row <= r2 and c1 <= col <= c2


def _overlaps(ref, r1, c1, r2, c2):
    try:
        a, _, b = ref.partition(":")
        (ar, ac), (br, bc) = split_ref(a), split_ref(b or a)
    except ValueError:
        return False
    return not (br < r1 or ar > r2 or bc < c1 or ac > c2)


def _value(c, book):
    kind = c.get("t", "n")
    v = c.find(S + "v")
    text = v.text if v is not None else None
    if kind == "inlineStr":
        return _text(c.find(S + "is"))
    if text is None:
        return None
    if kind == "s":
        index = int(text)
        return book.strings[index] if book.strings and 0 <= index < len(book.strings) else ""
    if kind in ("str", "e", "d"):
        return text
    if kind == "b":
        return text.strip() in ("1", "true")
    try:
        number = float(text)
    except ValueError:
        return text
    if int(c.get("s", "0")) in book.date_styles:
        return book.date_value(number)
    return int(number) if number.is_integer() and abs(number) < 2 ** 53 else number


# --- Markdown ------------------------------------------------------------------------------------


def _md_cell(value):
    if value is None:
        return ""
    if value is True or value is False:
        return "TRUE" if value else "FALSE"
    return str(value).replace("\\", "\\\\").replace("|", "\\|").replace("\n", "<br>")


def to_markdown(cells):
    """The grid as a Markdown table, headed by column letters, each row by its number."""
    if not cells["rows"]:
        return ""
    first = cells["range"].split(":")[0]
    r1, c1 = split_ref(first)
    width = len(cells["rows"][0])
    lines = ["| | " + " | ".join(col_letters(c1 + i) for i in range(width)) + " |",
             "|---|" + "---|" * width]
    for i, row in enumerate(cells["rows"]):
        lines.append(f"| {r1 + i} | " + " | ".join(_md_cell(v) for v in row) + " |")
    return "\n".join(lines) + "\n"


# --- over HTTP -----------------------------------------------------------------------------------


def read_overview(g, drive_id, item_id, item=None):
    z, raw, _ = open_deck(g, drive_id, item_id, item)
    with z:
        return overview_zip(z, raw)


def read_cells(g, drive_id, item_id, item=None, sheet="", cell_range="", max_cells=5000):
    z, raw, _ = open_deck(g, drive_id, item_id, item)
    with z:
        return read_cells_zip(z, raw, sheet, cell_range, max_cells)
