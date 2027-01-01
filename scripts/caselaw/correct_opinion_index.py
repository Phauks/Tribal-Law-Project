#!/usr/bin/env python3
"""Correct the case names, courts, dates and docket numbers in the Tribal court opinions index.

Makes the corrections marked "yes" in the made column of
research/tribal-court-opinions/readings/corrections.csv, which a full reading
of the opinions found. It changes, with no download:

- research/tribal-court-opinions/opinions.csv: the case name, court, date or docket number.
- research/tribal-court-opinions/cites-to-records.csv: the dates, to match.
- research/tribal-court-opinions/counts.json: the totals by court and the dates covered.
- research/capture-index/: the name, court and year in each corrected opinion's title.

A case name is corrected only after someone has checked that the opinion names
no child or protected person. An opinion held for the privacy review is left
as it is. Running it twice changes nothing more.
scripts/caselaw/tribal_court_opinions.py makes the same corrections when it
rebuilds the index.

Run from the repository root:

    python3 scripts/caselaw/correct_opinion_index.py
"""

from __future__ import annotations

import csv
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import tribal_court_opinions as opinions_script  # noqa: E402
from tribal_court_opinions import FOLDER, HELD_NAME, capture_index  # noqa: E402


def read_table(name: str) -> list[dict]:
    with (FOLDER / name).open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def main() -> int:
    corrections = opinions_script.load_corrections()
    opinions, cites = read_table("opinions.csv"), read_table("cites-to-records.csv")
    unknown = set(corrections) - {row["copy_key"] for row in opinions}
    if unknown:
        sys.exit(f"corrections.csv names pages that opinions.csv does not: {', '.join(sorted(unknown))}")
    changed: Counter = Counter()
    for row in opinions:
        if row["name"] != HELD_NAME:
            changed.update(opinions_script.correct(row, corrections))

    dates = {row["case_id"]: row["decision_date"] for row in opinions}
    for cite in cites:
        cite["decision_date"] = dates[cite["case_id"]]
    opinions_script.write_tables(opinions, cites)

    counts = json.loads((FOLDER / "counts.json").read_text(encoding="utf-8"))
    counts.update(date_range=opinions_script.date_range(opinions), courts=opinions_script.court_totals(opinions))
    opinions_script.write_counts(counts)

    titles = {row["copy_key"]: opinions_script.capture_title(row) for row in opinions if row["copy_key"] in corrections}
    captures = list(capture_index.read_rows())
    retitled = 0
    for capture in captures:
        title = titles.get(capture["key"])
        if title and capture["title"] != title:
            capture["title"] = title
            retitled += 1
    if retitled:
        capture_index.write_rows(captures)
    print(f"corrected {', '.join(f'{number} {field}' for field, number in changed.items()) or 'nothing'}; {retitled} capture titles", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
