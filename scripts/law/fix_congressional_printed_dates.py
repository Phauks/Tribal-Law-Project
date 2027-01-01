#!/usr/bin/env python3
"""Give congressional documents the date they print (records against sources, Dec. 23, 2026).

GovInfo dates many reports January 1 when its own metadata lacks the day, and the generators copied that as a real
date. research/reviews/2026-12-23-congressional-printed-dates.csv holds, for each such record, the date the document's
heading prints beside "Ordered to be printed" or "Committed to ..." (the calendar day, not the legislative day), or
the year alone when no printed day was safely found. The dates were found by a script in the stored text, kept only
inside the right Congress and in order with neighboring report numbers. This step writes them into the records as
text edits; running it again changes nothing. Run it after congressional_documents.py records or serial_set.py records.

Usage: python3 scripts/law/fix_congressional_printed_dates.py
"""
from __future__ import annotations

import csv
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATES = ROOT / "research/reviews/2026-12-23-congressional-printed-dates.csv"
ISSUED = re.compile(r"(?m)^  issued:\n    date-parts:\n    - - \d{4}\n(?:      - \d+\n){0,2}")


def main() -> None:
    changed = 0
    for row in csv.DictReader(DATES.open(encoding="utf-8")):
        path = ROOT / "content/sources" / row["key"][0] / f"{row['key']}.yaml"
        text = path.read_text(encoding="utf-8")
        year, *rest = (int(part) for part in row["date"].split("-"))
        block = f"  issued:\n    date-parts:\n    - - {year}\n" + "".join(f"      - {part}\n" for part in rest)
        new, count = ISSUED.subn(block, text)
        if count != 1:
            raise SystemExit(f"{row['key']}: {count} issued dates found, expected 1")
        if new != text:
            path.write_text(new, encoding="utf-8")
            changed += 1
    print(f"{changed} records given their printed date")


if __name__ == "__main__":
    main()
