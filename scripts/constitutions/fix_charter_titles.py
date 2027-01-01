#!/usr/bin/env python3
"""Give the University of Oklahoma's Indian Reorganization Act charters the titles and dates their own covers print.

The records were made on Nov. 21, 2026 from the library's list of charters, so each title was the list's words in
brackets ("Corporate charter (Saganaw Chippewa Indian Tribe of the Isabella Reservation of Michigan)"), with the
list's misspellings, and the date was only a year. The page itself opens with the printed cover: "CORPORATE CHARTER OF
THE SAGINAW CHIPPEWA INDIAN TRIBE OF THE ISABELLA RESERVATION OF MICHIGAN, RATIFIED AUGUST 28, 1937". This script
reads that cover from the stored text and writes the title and the day of ratification (or, for the charters that
print one, of approval) into the record. Four pages have no such cover, or are not what the list calls them; they are
set by hand from the page, in SPECIAL below.

    python3 scripts/constitutions/fix_charter_titles.py --library ~/.cache/model-tribal-library/library.sqlite

It changes only citation.title, citation.issued and, for the pages in SPECIAL, the author and nations. Running it
again changes nothing. A page whose cover year is not the year already in the record is reported and left alone.
"""

from __future__ import annotations

import argparse
import re
import sqlite3
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
SOURCES = ROOT / "content" / "sources"
PREFIX = "university-of-oklahoma-indian-reorganization-act-"
MONTHS = ("january february march april may june july august september october november december").split()
COVER = re.compile(
    r"((?:AMENDED )?CORPORATE CHARTER OF THE .{3,170}?) (RATIFIED|APPROVED)\s*:?\s*([A-Z]+)[.,]?\s*(\d{1,2})\s*,?\s*(\d{4})",
    re.IGNORECASE,
)
STATES = (
    "Alaska|Arizona|California|Colorado|Idaho and Nevada|Idaho|Michigan|Minnesota|Montana|Nebraska|Nevada|New Mexico"
    "|North Dakota|Oklahoma|Oregon|South Dakota|Utah|Washington|Wisconsin|Territory of Alaska"
)
SMALL_WORDS = {"of", "the", "and", "in", "du"}
SPELLINGS = {
    "Mcdermitt": "McDermitt",
    "Mcdowell": "McDowell",
    "Dehe": "DeHe",
    "L'anse": "L'Anse",
    # Slips of the transcription, read against the printed charters in the Library of Congress's copies.
    "W Ales": "Wales",
    "Tribe. of": "Tribe of",
    "Duck Water Shoshone Tribe of the Water Reservation": "Duckwater Shoshone Tribe of the Duckwater Reservation",
}
# The Blackfeet cover is transcribed "August 16"; the certificate in the same page, and the printed charter, say 15.
DAYS = {"blkftchrtr": (1936, 8, 15)}
SPECIAL = {
    "amchipchrtr": {
        "title": "Amendment I, Corporate Charter of the Red Cliff Band of Lake Superior Chippewa Indians, Wisconsin",
        "issued": (1938, 11, 12),
    },
    "millefnl": {
        "title": "Charter of Organization of the Mille Lacs Band of Chippewa Indians",
        "issued": (1939, 2, 16),
        "author": "Minnesota Chippewa Tribe, Executive Committee (as transcribed by the National Indian Law Library)",
        "nations": ["minnesota-chippewa-tribe", "mille-lacs-band"],
    },
    "pai-shochtr": {
        "title": "Corporate Charter of the Fort McDermitt Paiute and Shoshone Tribe, Nevada",
        "issued": (1936, 11, 21),
    },
    "potawatchart": {"title": "Corporate Charter of the Citizen Potawatomi Nation"},
}


def title_case(cover: str) -> str:
    """The cover's capitals as a title: "NATIVE VILLAGE OF ELIM ALASKA" is "Native Village of Elim, Alaska"."""
    words = []
    for word in re.sub(r"\s+", " ", cover).strip(" .,").split(" "):
        lowered = word.lower()
        words.append(lowered if words and lowered in SMALL_WORDS else re.sub(r"(^|-)([a-z])", lambda m: m[1] + m[2].upper(), lowered))
    title = " ".join(words)
    for wrong, right in SPELLINGS.items():
        title = title.replace(wrong, right)
    # The cover prints the state on a line of its own, which the transcription runs on.
    return re.sub(rf"(?<!\bof)(?<!\bin)(?<!\band)(?<!\bof the State of)(?<!,) ({STATES})$", r", \1", title)


def stored_text(library: sqlite3.Connection, key: str) -> str:
    rows = library.execute(
        "select text from pages where document_id = (select document_id from citing_records where record = ?)"
        " order by sequence",
        (key,),
    )
    return re.sub(r"\s+", " ", " ".join(row[0] for row in rows))


def set_field(text: str, pattern: str, new: str) -> str:
    changed, count = re.subn(pattern, lambda _: new, text, count=1, flags=re.MULTILINE)
    if count != 1:
        raise ValueError(f"no single place for {new.splitlines()[0]!r}")
    return changed


def quoted(value: str) -> str:
    return yaml.safe_dump(value, allow_unicode=True, width=10_000).splitlines()[0]


def fixed(text: str, record: dict, title: str, issued: tuple[int, ...] | None, author: str | None, nations: list[str] | None) -> str:
    if record["citation"]["title"] != title:
        text = set_field(text, r"^  title: .*(?:\n    .*)*", f"  title: {quoted(title)}")
    if issued:
        block = "  issued:\n    date-parts:\n    - - " + "\n      - ".join(str(part) for part in issued)
        if "issued" in record["citation"]:
            text = set_field(text, r"^  issued:\n    date-parts:\n    - - \d+(?:\n      - \d+)*", block)
        else:
            text = set_field(text, r"^  URL: .*", re.search(r"^  URL: .*", text, re.MULTILINE)[0] + "\n" + block)
    if author:
        text = set_field(text, r"^  author:\n  - literal: .*", f"  author:\n  - literal: {quoted(author)}")
    if nations:
        text = set_field(text, r"^tribes:\n(?:- .*\n)+", "tribes:\n" + "".join(f"- {nation}\n" for nation in nations))
    return text


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--library", required=True, help="the local text library (library.sqlite)")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    library = sqlite3.connect(f"file:{Path(args.library).expanduser()}?mode=ro", uri=True)
    changed = left = 0
    for path in sorted((SOURCES / "u").glob(f"{PREFIX}*.yaml")):
        text = path.read_text(encoding="utf-8")
        record = yaml.safe_load(text)
        name = path.stem.removeprefix(PREFIX)
        if record["kind"] != "other":
            continue  # the library's constitutions are tribal-constitution records, titled elsewhere
        if name in SPECIAL:
            special = SPECIAL[name]
            title, issued = special["title"], special.get("issued")
            author, nations = special.get("author"), special.get("nations")
        else:
            author = nations = None
            cover = COVER.search(stored_text(library, path.stem)[:1200])
            if not cover or cover[3].lower() not in MONTHS:
                print(f"{path.stem}: no cover title and date; left as it is")
                left += 1
                continue
            title = title_case(cover[1])
            issued = DAYS.get(name) or (int(cover[5]), MONTHS.index(cover[3].lower()) + 1, int(cover[4]))
            year = record["citation"]["issued"]["date-parts"][0][0]
            if year != issued[0]:
                print(f"{path.stem}: the cover says {issued[0]}, the record {year}; left as it is")
                left += 1
                continue
        new = fixed(text, record, title, issued, author, nations)
        if new != text:
            changed += 1
            print(f"{name}: {record['citation']['title']} -> {title} {issued}")
            if not args.dry_run:
                path.write_text(new, encoding="utf-8")
    print(f"{changed} records changed, {left} left")
    return 0


if __name__ == "__main__":
    sys.exit(main())
