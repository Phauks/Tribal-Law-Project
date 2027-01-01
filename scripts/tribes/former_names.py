#!/usr/bin/env python3
"""Add to each nation's profile the names the Federal Register lists of recognized tribes printed for it before.

The Bureau of Indian Affairs has published the list since 1979. Nations change the names they are listed under: the
Tohono O'odham Nation was the Papago Tribe, Ohkay Owingeh the Pueblo of San Juan. Records, hearings and opinions of
the time use the earlier name, so the site search and the scripts that link documents to nations need it.

research/nation-names/former-official-names.csv holds the names, one row per nation and name, chosen from the lists'
own "previously listed as" notes and, for names dropped before the lists carried such notes, from the entries matched
to each nation by scripts/tribes/first_recognition.py. This script finds every name in the lists' text and stops if a
list does not print it, so no name rests on memory. The fact cites the newest list that prints the name, with its page.

  python3 scripts/tribes/first_recognition.py fetch --work DIR     (downloads the lists and reads their text)
  python3 scripts/tribes/former_names.py --work DIR [--write]
"""
from __future__ import annotations

import argparse
import csv
import re
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import first_recognition as lists  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
NAMES = ROOT / "research/nation-names/former-official-names.csv"
TRIBES = ROOT / "content/tribes"


def profile_path(nation: str) -> Path:
    return TRIBES / (nation[0] if nation[0].isalpha() else "_other") / f"{nation}.yaml"


def printed_in(work: Path, records: list[dict], name: str, longer: list[str]) -> list[tuple[dict, int | None]]:
    """The lists that print the name, oldest first, each with the page that holds it (None where it runs over two).

    `longer` holds the other names in the lists, any nation's: "Village of Afognak" inside "Native Village of Afognak",
    or "Native Village of Chignik" inside "Native Village of Chignik Lagoon", is not that name."""
    wanted = lists.plain_letters(name)
    inside = [letters for letters in map(lists.plain_letters, longer) if wanted in letters and letters != wanted]
    found = []
    for record in records:
        pages = list(lists.list_pages(work, record["key"]))
        for letters in inside:
            pages = [page.replace(letters, "|") for page in pages]
        page = next((index for index, text in enumerate(pages) if wanted in text), None)
        if page is not None or wanted in "".join(pages):
            found.append((record, page))
    return found


def fact(name: str, printed: list[tuple[dict, int | None]]) -> dict:
    record, page = printed[-1]
    citation = record["citation"]
    first = int(str(citation["page"]).split("-")[0].replace(",", ""))
    years = [entry["_date"][:4] for entry, _ in (printed[0], printed[-1])]
    when = f"list of {years[0]}" if years[0] == years[1] else f"lists from {years[0]} to {years[1]}"
    return {"name": name, "source": record["key"], "confidence": "high", "verification": "bulk-import", "as_of": record["_date"],
            "locator": f"{citation['volume']} Fed. Reg. {first + (page or 0)}", "note": f"An earlier name, printed in the federal {when}."}


def with_former(text: str, facts: list[dict]) -> str:
    """The profile's text with the facts at the end of names.former, every other line untouched."""
    lines = text.split("\n")
    start = lines.index("names:")
    end = next(index for index in range(start + 1, len(lines)) if re.match(r"\S", lines[index]))
    block = yaml.safe_dump(facts, allow_unicode=True, sort_keys=False, width=float("inf")).rstrip("\n").split("\n")
    added = [f"  {line}" for line in block]
    if "  former:" in lines[start:end]:
        at = lines.index("  former:", start, end) + 1
        while at < end and re.match(r"  (- |  )", lines[at]):
            at += 1
    else:
        at = end
        added = ["  former:", *added]
    return "\n".join([*lines[:at], *added, *lines[at:]])


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--write", action="store_true")
    options = parser.parse_args()
    records = lists.list_records()
    wanted: dict[str, list[str]] = {}
    with NAMES.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            wanted.setdefault(row["nation"], []).append(row["name"])
    officials = [record["names"]["official"] for record in lists.federal_nations()]
    missing = []
    added = 0
    for nation, names in wanted.items():
        path = profile_path(nation)
        text = path.read_text(encoding="utf-8")
        recorded = yaml.safe_load(text)["names"]
        known = {lists.plain_letters(recorded["official"]),
                 *(lists.plain_letters(entry["name"]) for kind in ("former", "alternate") for entry in recorded.get(kind) or [])}
        facts = []
        for name in names:
            if lists.plain_letters(name) in known:
                continue
            printed = printed_in(options.work, records, name, [*officials, *names, *(entry["name"] for entry in recorded.get("former") or [])])
            if printed:
                facts.append(fact(name, printed))
            else:
                missing.append(f"{nation}: {name}")
        if facts and options.write:
            path.write_text(with_former(text, facts), encoding="utf-8")
        added += len(facts)
    print(f"{added} former names for {len(wanted)} nations{'' if options.write else ' (not written)'}")
    for line in missing:
        print("no list prints", line)
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
