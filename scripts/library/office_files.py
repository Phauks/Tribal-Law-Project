"""Read the text of Microsoft Office files for the source library, whatever
their names say: a file named .docx can be a spreadsheet, a slide deck or a
plain zip archive, and a file named .doc or .xls is often the older binary
format (an OLE compound file), which holds no plain text to read as it is.

Only the Python standard library and lxml are used, so the nightly update and
the GitHub library links workflow need nothing new installed. The originals
are only read, never changed.

  kind_of(path)            "word", "spreadsheet", "slides", "word-binary",
                           "spreadsheet-binary", "archive" or None (neither
                           a zip nor an OLE file)
  read_spreadsheet(path)   an .xlsx workbook, one page per sheet
  read_slides(path)        a .pptx deck, one page per slide
  read_word_binary(path)   a Word 97-2003 .doc
  read_spreadsheet_binary(path)  an Excel 97-2003 .xls, one page per sheet

Each reader returns {"pages": [{"page", "label", "method", "text"}, ...]}
with raw text; the caller cleans it.
"""

from __future__ import annotations

import re
import struct
import zipfile
from pathlib import Path

OLE_SIGNATURE = bytes.fromhex("d0cf11e0a1b11ae1")
# A member of an Office zip larger than this is not read (a guard against a
# zip that unpacks to far more than it holds).
LARGEST_MEMBER = 256 * 1024 * 1024


# ---------------------------------------------------------------- which kind


def kind_of(path: Path) -> str | None:
    with path.open("rb") as handle:
        head = handle.read(8)
    if head == OLE_SIGNATURE:
        streams = set(CompoundFile(path).root_streams())
        if "WordDocument" in streams:
            return "word-binary"
        if "Workbook" in streams:
            return "spreadsheet-binary"
        return "archive"
    if not head.startswith(b"PK"):
        return None
    try:
        with zipfile.ZipFile(path) as archive:
            names = set(archive.namelist())
    except zipfile.BadZipFile:
        return None
    if "word/document.xml" in names:
        return "word"
    if "xl/workbook.xml" in names:
        return "spreadsheet"
    if "ppt/presentation.xml" in names:
        return "slides"
    return "archive"


# ---------------------------------------------------------------- zip formats


def _xml(archive: zipfile.ZipFile, name: str):
    from lxml import etree

    if archive.getinfo(name).file_size > LARGEST_MEMBER:
        raise ValueError(f"{name} unpacks to more than {LARGEST_MEMBER // (1024 * 1024)} MB")
    parser = etree.XMLParser(resolve_entities=False, no_network=True, huge_tree=False)
    return etree.fromstring(archive.read(name), parser)


def _local(tag) -> str:
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def _relationships(archive: zipfile.ZipFile, part: str) -> dict[str, str]:
    """A part's relationship ids and the zip names they point to."""
    folder, name = part.rsplit("/", 1)
    rels = f"{folder}/_rels/{name}.rels"
    if rels not in archive.namelist():
        return {}
    targets = {}
    for relationship in _xml(archive, rels):
        target = relationship.get("Target") or ""
        if target.startswith("/"):
            path = target.lstrip("/")
        else:
            parts = folder.split("/")
            for piece in target.split("/"):
                if piece == "..":
                    parts = parts[:-1]
                elif piece and piece != ".":
                    parts.append(piece)
            path = "/".join(parts)
        targets[relationship.get("Id")] = path
    return targets


def _relationship_id(element) -> str | None:
    """The element's r:id (a relationship), not its plain id attribute: a
    slide's sldId carries both."""
    for key, value in element.attrib.items():
        if key.startswith("{") and key.split("}")[0].endswith("/relationships") and _local(key) == "id":
            return value
    return None


def _text_of(element, tag: str) -> str:
    return "".join(node.text or "" for node in element.iter() if _local(node.tag) == tag)


def read_spreadsheet(path: Path) -> dict:
    pages = []
    with zipfile.ZipFile(path) as archive:
        names = set(archive.namelist())
        shared = []
        if "xl/sharedStrings.xml" in names:
            shared = [_text_of(item, "t") for item in _xml(archive, "xl/sharedStrings.xml")
                      if _local(item.tag) == "si"]
        targets = _relationships(archive, "xl/workbook.xml")
        sheets = [node for node in _xml(archive, "xl/workbook.xml").iter() if _local(node.tag) == "sheet"]
        for sheet in sheets:
            target = targets.get(_relationship_id(sheet))
            if not target or target not in names:
                continue
            rows = []
            for row in _xml(archive, target).iter():
                if _local(row.tag) != "row":
                    continue
                cells = []
                for cell in row:
                    if _local(cell.tag) != "c":
                        continue
                    kind = cell.get("t")
                    value = next((node.text or "" for node in cell if _local(node.tag) == "v"), "")
                    if kind == "s" and value.strip().isdigit() and int(value) < len(shared):
                        value = shared[int(value)]
                    elif kind == "inlineStr":
                        value = _text_of(cell, "t")
                    elif kind == "b":
                        value = "TRUE" if value == "1" else "FALSE"
                    if value.strip():
                        cells.append(value.strip())
                if cells:
                    rows.append("\t".join(cells))
            if rows:
                pages.append({"page": None, "label": sheet.get("name"), "method": "spreadsheet",
                              "text": "\n".join(rows)})
    return {"pages": pages}


def _slide_paragraph(paragraph) -> str:
    """A slide paragraph's text, with its line breaks (a:br)."""
    return "".join((node.text or "") if _local(node.tag) == "t" else "\n"
                   for node in paragraph.iter() if _local(node.tag) in ("t", "br"))


def read_slides(path: Path) -> dict:
    pages = []
    with zipfile.ZipFile(path) as archive:
        names = set(archive.namelist())
        targets = _relationships(archive, "ppt/presentation.xml")
        order = [targets.get(_relationship_id(node))
                 for node in _xml(archive, "ppt/presentation.xml").iter() if _local(node.tag) == "sldId"]
        for number, slide in enumerate((target for target in order if target in names), 1):
            paragraphs = [_slide_paragraph(paragraph) for paragraph in _xml(archive, slide).iter()
                          if _local(paragraph.tag) == "p" and paragraph.tag.startswith("{http://schemas.openxmlformats.org/drawingml/")]
            text = "\n".join(paragraph for paragraph in paragraphs if paragraph.strip())
            if text:
                pages.append({"page": number, "label": None, "method": "slides", "text": text})
    return {"pages": pages, "page_count": len(order)}


# ---------------------------------------------------------------- OLE compound files

END_OF_CHAIN = 0xFFFFFFFE
FREE = 0xFFFFFFFF
NO_STREAM = 0xFFFFFFFF


class CompoundFile:
    """The streams of an OLE compound file (MS-CFB), read whole into memory;
    the binary Office files the library holds are a few megabytes at most."""

    def __init__(self, path: Path):
        self.data = path.read_bytes()
        data = self.data
        if data[:8] != OLE_SIGNATURE or len(data) < 512:
            raise ValueError("not an OLE compound file")
        self.sector_size = 1 << struct.unpack_from("<H", data, 0x1E)[0]
        self.mini_sector_size = 1 << struct.unpack_from("<H", data, 0x20)[0]
        if self.sector_size not in (512, 4096):
            raise ValueError("bad OLE sector size")
        (fat_count, first_directory, _, self.mini_cutoff, first_mini_fat, mini_fat_count,
         first_difat, difat_count) = struct.unpack_from("<IIIIIIII", data, 0x2C)
        fat_sectors = [sector for sector in struct.unpack_from("<109I", data, 0x4C) if sector < END_OF_CHAIN]
        per_sector = self.sector_size // 4
        sector, seen = first_difat, 0
        while sector < END_OF_CHAIN and seen <= difat_count:
            entries = struct.unpack_from(f"<{per_sector}I", data, self._offset(sector))
            fat_sectors.extend(entry for entry in entries[:-1] if entry < END_OF_CHAIN)
            sector, seen = entries[-1], seen + 1
        self.fat = []
        for sector in fat_sectors[:max(fat_count, 0) or len(fat_sectors)]:
            self.fat.extend(struct.unpack_from(f"<{per_sector}I", data, self._offset(sector)))
        directory = self._chain(first_directory)
        self.entries = []
        for start in range(0, len(directory) - 127, 128):
            entry = directory[start:start + 128]
            name_length = struct.unpack_from("<H", entry, 0x40)[0]
            name = entry[:max(name_length - 2, 0)].decode("utf-16-le", "replace")
            kind = entry[0x42]
            left, right, child = struct.unpack_from("<III", entry, 0x44)
            first, size = struct.unpack_from("<IQ", entry, 0x74)
            if self.sector_size == 512:
                size &= 0xFFFFFFFF
            self.entries.append({"name": name, "kind": kind, "left": left, "right": right,
                                 "child": child, "first": first, "size": size})
        if not self.entries or self.entries[0]["kind"] != 5:
            raise ValueError("OLE file has no root entry")
        root = self.entries[0]
        self.mini_stream = self._chain(root["first"])[:root["size"]] if root["first"] < END_OF_CHAIN else b""
        self.mini_fat = []
        if mini_fat_count and first_mini_fat < END_OF_CHAIN:
            table = self._chain(first_mini_fat)
            self.mini_fat = list(struct.unpack_from(f"<{len(table) // 4}I", table))

    def _offset(self, sector: int) -> int:
        offset = (sector + 1) * self.sector_size
        if offset + self.sector_size > len(self.data):
            raise ValueError("OLE sector past the end of the file")
        return offset

    def _chain(self, first: int) -> bytes:
        pieces, sector, steps = [], first, 0
        while sector < END_OF_CHAIN:
            if sector >= len(self.fat) or steps > len(self.fat):
                raise ValueError("broken OLE sector chain")
            offset = self._offset(sector)
            pieces.append(self.data[offset:offset + self.sector_size])
            sector, steps = self.fat[sector], steps + 1
        return b"".join(pieces)

    def _mini_chain(self, first: int) -> bytes:
        pieces, sector, steps = [], first, 0
        while sector < END_OF_CHAIN:
            if sector >= len(self.mini_fat) or steps > len(self.mini_fat):
                raise ValueError("broken OLE mini sector chain")
            offset = sector * self.mini_sector_size
            pieces.append(self.mini_stream[offset:offset + self.mini_sector_size])
            sector, steps = self.mini_fat[sector], steps + 1
        return b"".join(pieces)

    def root_streams(self) -> dict[str, dict]:
        """The streams directly under the root storage, by name (not those of
        embedded objects, which sit in storages of their own)."""
        found, waiting, seen = {}, [self.entries[0]["child"]], set()
        while waiting:
            index = waiting.pop()
            if index == NO_STREAM or index in seen or index >= len(self.entries):
                continue
            seen.add(index)
            entry = self.entries[index]
            if entry["kind"] == 2:
                found[entry["name"]] = entry
            waiting.extend((entry["left"], entry["right"]))
        return found

    def stream(self, name: str) -> bytes:
        entry = self.root_streams().get(name)
        if entry is None:
            raise KeyError(f"no {name} stream")
        if entry["size"] < self.mini_cutoff:
            return self._mini_chain(entry["first"])[:entry["size"]]
        return self._chain(entry["first"])[:entry["size"]]


# ---------------------------------------------------------------- Word 97-2003


def _word_fields_and_marks(text: str) -> str:
    """Keep what a Word field shows and drop its code (between the field's
    begin mark 0x13 and separator 0x14), then turn Word's marks into
    ordinary breaks."""
    kept, depth_showing = [], []
    for character in text:
        if character == "\x13":
            depth_showing.append(False)
        elif character == "\x14":
            if depth_showing:
                depth_showing[-1] = True
        elif character == "\x15":
            if depth_showing:
                depth_showing.pop()
        elif all(depth_showing):
            kept.append(character)
    text = "".join(kept)
    text = text.replace("\r", "\n").replace("\x0b", "\n").replace("\x0c", "\n").replace("\x0e", "\n")
    text = text.replace("\x07", "\t").replace("\x1e", "-").replace("\x1f", "")
    return re.sub(r"[\x00-\x06\x08\x10-\x12\x16-\x1d]", "", text)


def read_word_binary(path: Path) -> dict:
    ole = CompoundFile(path)
    document = ole.stream("WordDocument")
    identifier, version = struct.unpack_from("<HH", document, 0)
    if identifier != 0xA5EC:
        raise ValueError("WordDocument stream has no Word file header")
    if version < 101:
        raise ValueError(f"Word file older than Word 97 (version {version})")
    flags = struct.unpack_from("<H", document, 0x0A)[0]
    if flags & 0x0100:
        raise ValueError("Word file is encrypted")
    table = ole.stream("1Table" if flags & 0x0200 else "0Table")
    # The FIB: a 32-byte base, then counted arrays of 16-bit, 32-bit and
    # (offset, length) pairs; the piece table (Clx) is pair 33.
    position = 32
    short_count = struct.unpack_from("<H", document, position)[0]
    position += 2 + 2 * short_count
    long_count = struct.unpack_from("<H", document, position)[0]
    position += 2 + 4 * long_count
    pair_count = struct.unpack_from("<H", document, position)[0]
    if pair_count <= 33:
        raise ValueError("Word file has no piece table")
    clx_offset, clx_length = struct.unpack_from("<II", document, position + 2 + 33 * 8)
    clx = table[clx_offset:clx_offset + clx_length]
    at = 0
    while at < len(clx) and clx[at] == 0x01:  # property modifiers, skipped
        at += 3 + struct.unpack_from("<h", clx, at + 1)[0]
    if at >= len(clx) or clx[at] != 0x02:
        raise ValueError("Word piece table not found")
    length = struct.unpack_from("<I", clx, at + 1)[0]
    plc = clx[at + 5:at + 5 + length]
    count = (len(plc) - 4) // 12
    positions = struct.unpack_from(f"<{count + 1}I", plc)
    pieces = []
    for index in range(count):
        characters = positions[index + 1] - positions[index]
        value = struct.unpack_from("<I", plc, 4 * (count + 1) + 8 * index + 2)[0]
        if value & 0x40000000:  # 8-bit text, stored at half the offset
            start = (value & 0x3FFFFFFF) // 2
            pieces.append(document[start:start + characters].decode("cp1252", "replace"))
        else:
            start = value & 0x3FFFFFFF
            pieces.append(document[start:start + 2 * characters].decode("utf-16-le", "replace"))
    text = _word_fields_and_marks("".join(pieces))
    return {"pages": [{"page": None, "label": None, "method": "word", "text": text}]}


# ---------------------------------------------------------------- Excel 97-2003


class _Continued:
    """The SST record with its CONTINUE records: a string's characters can
    run on into the next record, which then starts with a fresh flags byte."""

    def __init__(self, parts: list[bytes]):
        self.parts, self.part, self.at = parts, 0, 0

    def _ensure(self) -> None:
        while self.part < len(self.parts) and self.at >= len(self.parts[self.part]):
            self.part, self.at = self.part + 1, 0
        if self.part >= len(self.parts):
            raise EOFError

    def take(self, count: int) -> bytes:
        taken = b""
        while len(taken) < count:
            self._ensure()
            piece = self.parts[self.part][self.at:self.at + count - len(taken)]
            taken += piece
            self.at += len(piece)
        return taken

    def characters(self, count: int, wide: bool) -> str:
        text = ""
        while count:
            self._ensure()
            if self.at == 0 and text:  # a new record: its first byte says the width
                wide = bool(self.parts[self.part][0] & 1)
                self.at = 1
            room = (len(self.parts[self.part]) - self.at) // (2 if wide else 1)
            if room == 0:
                self.at = len(self.parts[self.part])
                continue
            step = min(count, room)
            raw = self.take(step * (2 if wide else 1))
            text += raw.decode("utf-16-le" if wide else "latin-1", "replace")
            count -= step
        return text


def _number(value: float) -> str:
    return str(int(value)) if value == int(value) and abs(value) < 1e15 else f"{value:.15g}"


def _rk(value: int) -> float:
    if value & 0x02:
        number = float(value >> 2 if value < 0x80000000 else (value >> 2) - (1 << 30))
    else:
        number = struct.unpack("<d", struct.pack("<Q", (value & 0xFFFFFFFC) << 32))[0]
    return number / 100 if value & 0x01 else number


def _records(stream: bytes, start: int = 0):
    at = start
    while at + 4 <= len(stream):
        kind, length = struct.unpack_from("<HH", stream, at)
        yield kind, stream[at + 4:at + 4 + length]
        at += 4 + length


def read_spreadsheet_binary(path: Path) -> dict:
    ole = CompoundFile(path)
    streams = ole.root_streams()
    if "Workbook" not in streams:
        raise ValueError("Excel file older than Excel 97" if "Book" in streams else "no Workbook stream")
    workbook = ole.stream("Workbook")
    sheets, shared, sst_parts = [], [], None
    for kind, body in _records(workbook):
        if kind == 0x002F:
            raise ValueError("Excel file is encrypted")
        if kind == 0x0085 and len(body) >= 8:  # BOUNDSHEET
            offset, sheet_type, count, wide = struct.unpack_from("<IxBBB", body, 0)
            name = body[8:8 + count * (2 if wide & 1 else 1)].decode("utf-16-le" if wide & 1 else "latin-1", "replace")
            if sheet_type == 0:
                sheets.append((offset, name))
        elif kind == 0x00FC:  # SST
            sst_parts = [body]
        elif kind == 0x003C and sst_parts is not None:
            sst_parts.append(body)
        elif sst_parts is not None:
            reader, sst_parts = _Continued(sst_parts), None
            try:
                reader.take(4)
                unique = struct.unpack("<I", reader.take(4))[0]
                for _ in range(unique):
                    count = struct.unpack("<H", reader.take(2))[0]
                    flags = reader.take(1)[0]
                    runs = struct.unpack("<H", reader.take(2))[0] if flags & 0x08 else 0
                    extra = struct.unpack("<i", reader.take(4))[0] if flags & 0x04 else 0
                    shared.append(reader.characters(count, bool(flags & 0x01)))
                    reader.take(4 * runs + max(extra, 0))
            except EOFError:  # a short table: keep the strings read
                pass
    pages = []
    for offset, name in sheets:
        cells: dict[int, dict[int, str]] = {}
        waiting_string = None
        for kind, body in _records(workbook, offset):
            if kind == 0x000A:  # EOF of the sheet
                break
            if kind == 0x00FD and len(body) >= 10:  # LABELSST
                row, column, _, index = struct.unpack_from("<HHHI", body)
                if index < len(shared):
                    cells.setdefault(row, {})[column] = shared[index]
            elif kind == 0x0203 and len(body) >= 14:  # NUMBER
                row, column = struct.unpack_from("<HH", body)
                cells.setdefault(row, {})[column] = _number(struct.unpack_from("<d", body, 6)[0])
            elif kind == 0x027E and len(body) >= 10:  # RK
                row, column, _, value = struct.unpack_from("<HHHI", body)
                cells.setdefault(row, {})[column] = _number(_rk(value))
            elif kind == 0x00BD and len(body) >= 6:  # MULRK
                row, first = struct.unpack_from("<HH", body)
                for index in range((len(body) - 6) // 6):
                    value = struct.unpack_from("<I", body, 4 + 6 * index + 2)[0]
                    cells.setdefault(row, {})[first + index] = _number(_rk(value))
            elif kind == 0x0204 and len(body) >= 9:  # LABEL
                row, column, _, count, wide = struct.unpack_from("<HHHHB", body)
                raw = body[9:9 + count * (2 if wide & 1 else 1)]
                cells.setdefault(row, {})[column] = raw.decode("utf-16-le" if wide & 1 else "latin-1", "replace")
            elif kind == 0x0006 and len(body) >= 14:  # FORMULA: its last result
                row, column = struct.unpack_from("<HH", body)
                result = body[6:14]
                if result[6:8] == b"\xff\xff":
                    if result[0] == 0:
                        waiting_string = (row, column)
                    elif result[0] == 1:
                        cells.setdefault(row, {})[column] = "TRUE" if result[2] else "FALSE"
                else:
                    cells.setdefault(row, {})[column] = _number(struct.unpack("<d", result)[0])
            elif kind == 0x0207 and waiting_string and len(body) >= 3:  # STRING after a FORMULA
                count, wide = struct.unpack_from("<HB", body)
                raw = body[3:3 + count * (2 if wide & 1 else 1)]
                row, column = waiting_string
                cells.setdefault(row, {})[column] = raw.decode("utf-16-le" if wide & 1 else "latin-1", "replace")
                waiting_string = None
        rows = []
        for row in sorted(cells):
            values = [cells[row][column].strip() for column in sorted(cells[row]) if cells[row][column].strip()]
            if values:
                rows.append("\t".join(values))
        if rows:
            pages.append({"page": None, "label": name, "method": "spreadsheet", "text": "\n".join(rows)})
    return {"pages": pages}
