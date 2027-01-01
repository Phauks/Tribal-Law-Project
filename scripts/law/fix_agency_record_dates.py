#!/usr/bin/env python3
"""Give agency records the date their own document prints.

The Indian Health Manual, Indian Affairs Manual, and National Indian Gaming Commission records took
their dates from each agency's listing page, and some listings are off by days, months, or years.
printed-dates.csv names each record whose document was checked and the date it prints. This script
puts that date in `issued` and in the citation in `notes`, and keeps the listing's date in `notes`.
Run it again after the generators (indian_health_manual.py, indian_affairs_manual.py,
nigc_documents.py); a record that already has the printed date is left alone.
"""
from __future__ import annotations

import csv
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATES = ROOT / "research/acquisition/agency-records/printed-dates.csv"
MONTHS = ["Jan.", "Feb.", "Mar.", "Apr.", "May", "June", "July", "Aug.", "Sept.", "Oct.", "Nov.", "Dec."]
ISSUED = re.compile(r"(?m)^  issued:\n    date-parts:\n    - - (\d+)\n((?:      - \d+\n)*)")


def written(parts: list[int]) -> str:
    """The date as a citation writes it: Oct. 3, 2003, or Feb. 2013."""
    if len(parts) == 3:
        return f"{MONTHS[parts[1] - 1]} {parts[2]}, {parts[0]}"
    return f"{MONTHS[parts[1] - 1]} {parts[0]}"


def corrected(text: str, printed: list[int], where: str) -> str:
    found = ISSUED.search(text)
    if not found:
        raise ValueError("no issued date to correct")
    listed = [int(found.group(1)), *(int(part) for part in re.findall(r"\d+", found.group(2)))]
    if listed == printed:
        return text
    block = f"  issued:\n    date-parts:\n    - - {printed[0]}\n" + "".join(f"      - {part}\n" for part in printed[1:])
    text = text[:found.start()] + block + text[found.end():]
    head, notes, rest = text.partition("\nnotes:")
    if f"({written(listed)})" not in rest:
        raise ValueError(f"the citation in notes does not give {written(listed)}")
    rest = rest.replace(f"({written(listed)}).", f"({written(printed)}). The agency's listing gives {written(listed)}; "
                        f"this record uses the {where}.".replace("'", "''" if rest.lstrip().startswith("'") else "'"), 1)
    return head + notes + rest


def main() -> None:
    changed, problems = 0, []
    for row in csv.DictReader(DATES.open(encoding="utf-8")):
        path = ROOT / "content/sources" / row["key"][0] / f"{row['key']}.yaml"
        before = path.read_text(encoding="utf-8")
        try:
            after = corrected(before, [int(part) for part in row["printed_date"].split("-")], row["where"])
        except ValueError as error:
            problems.append(f"{row['key']}: {error}")
            continue
        if after != before:
            path.write_text(after, encoding="utf-8")
            changed += 1
    print(f"{changed} records corrected")
    if problems:
        sys.exit("\n".join(problems))


if __name__ == "__main__":
    main()
