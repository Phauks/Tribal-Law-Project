"""
Puts what a whole reading of each 1936-1993 Federal Register document found on its record.

federal_register_issues.py cut 13,140 documents from scanned issues and titled their records by rule from the scan's
text. Where two printed columns ran together the rule mixed neighboring notices, so some titles were noise and a few
showed a person's name, address or telephone number. Claude Haiku 5.5 then read each document whole, and its answers
are kept in research/acquisition/federal-register-1936-1993/readings.csv, one row for each stored document:

  id          the stored document, year/number (its file is federal-register/<id>.pdf)
  title       the printed heading with misread letters mended, or a plain title where there is no heading
  author      the issuing department and office
  kind        Rule, Proposed Rule, Notice or Presidential Document, as the reader judged it
  native      how far the document is about Native people or nations: about, affects, mention or none
  read_from   recut (the document cut again from its own pages, column by column) or stored (the text already kept)
  read_by     who read it
  read_on     the day it was read

`records` writes the title and author on the record, rebuilds its notes, and gives the same title to the document's two
rows in the capture index. The record keeps the kind its page's running head gives. A second run changes nothing. federal_register_issues.py
leaves every record named here alone, so a later run of it does not put the old titles back.

  python3 scripts/law/federal_register_readings.py records
"""
from __future__ import annotations

import csv
import datetime as dt
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/law"))
sys.path.insert(0, str(ROOT / "scripts/captures"))
import capture_index  # noqa: E402
from federal_register_documents import dump  # noqa: E402

READINGS = ROOT / "research/acquisition/federal-register-1936-1993/readings.csv"
SOURCES = ROOT / "content/sources"
FIELDS = ["id", "title", "author", "kind", "native", "read_from", "read_by", "read_on"]
CUTTER = "scripts/law/federal_register_issues.py"
UNREAD = "Federal Register document (heading not read from the scan)"
# The record's place in the Federal Register and in the scan, as federal_register_issues.py wrote them in its notes.
PLACE = re.compile(r", (\d+ Fed\. Reg\.(?: [\d,]+)? \([^()]+\))\. Cut from the day's issue on GovInfo \((FR-[\d-]+, pages \d+-\d+ of the scan)\)")
KEPT = {
    "about": "kept because it is about Native people or nations",
    "affects": "kept because part of it reaches Native people or nations",
    "mention": "kept because its pages name Indians or tribes, though the document itself names them only in passing",
    "none": "kept because its pages name Indians or tribes, though the document itself does not",
}


def readings() -> dict[str, dict]:
    if not READINGS.exists():
        return {}
    with READINGS.open(encoding="utf-8", newline="") as handle:
        return {row["id"]: row for row in csv.DictReader(handle)}


def long_date(day: str) -> str:
    date = dt.date.fromisoformat(day)
    return f"{date:%b}. {date.day}, {date.year}" if date.month != 5 else f"May {date.day}, {date.year}"


def notes_for(reading: dict, notes: str) -> str:
    """The record's notes with the reading's title; "" when the notes are not the cutter's own (another script's record)."""
    place = PLACE.search(notes)
    if not place:
        return ""
    title = reading["title"] or UNREAD
    return (f"Indigo Book citation: {title}, {place.group(1)}. Cut from the day's issue on GovInfo ({place.group(2)}), "
            f"{KEPT[reading['native']]}. Title and author read from the whole document by {reading['read_by']} on "
            f"{long_date(reading['read_on'])}; page read from the scan's text by {CUTTER}. The scan's text has reading errors, "
            "and the title, author, page and kind have not been checked by a person (Unverified).")


def write_records() -> None:
    rows = readings()
    index = capture_index.read_rows()
    files = {row["key"]: row for row in index if row["key"].startswith("federal-register/")}
    changed = same = 0
    skipped, titles = [], 0
    for identifier, reading in rows.items():
        file = files.get(f"federal-register/{identifier}.pdf")
        key = file["records"] if file else ""
        path = SOURCES / key[:1] / f"{key}.yaml"
        if not key or not path.exists():
            skipped.append(identifier)
            continue
        before = path.read_text(encoding="utf-8")
        record = yaml.safe_load(before)
        notes = notes_for(reading, record.get("notes", ""))
        if not notes:
            skipped.append(identifier)
            continue
        title = reading["title"] or UNREAD
        old = record["citation"]
        citation = {}
        for field, value in old.items():  # the author stays after the page, where the cutter puts it
            if field == "author":
                continue
            if field in {"number", "genre", "URL"} and reading["author"] and "author" not in citation:
                citation["author"] = [{"literal": reading["author"]}]
            citation[field] = value
        citation["title"] = title
        record["citation"] = citation
        record["notes"] = notes
        after = dump(record)
        if after != before:
            path.write_text(after, encoding="utf-8")
            changed += 1
        else:
            same += 1
        for suffix, ending in ((".pdf", ""), (".txt", " (text from the scan)")):
            row = files.get(f"federal-register/{identifier}{suffix}")
            if row and row["title"] != title + ending:
                row["title"] = title + ending
                titles += 1
    if titles:
        capture_index.write_rows(index)
    print(f"{changed} records changed, {same} already right, {titles} index titles changed, {len(skipped)} skipped {skipped[:10]}")


if __name__ == "__main__":
    if sys.argv[1:] != ["records"]:
        sys.exit(__doc__)
    write_records()
