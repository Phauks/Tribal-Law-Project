#!/usr/bin/env python3
"""Link federal documents to the nation their title names, where the record links none.

Laws, reports, hearings and agencies' opinions often name a nation by a name it has since changed or by its
people's name alone ("Papago Indians", "the Kaw Reservation"), so the scripts that added them linked no nation. This
reads only the title, and links a nation when the title gives

  1. a name one nation's record carries (scripts/law/nation_names.py), or
  2. the name of a people of one nation only (content/search/nation-names.yaml), or a name in TITLE_NAMES, followed by a
     word such as Tribe, Indians or Reservation ("Navajo and Hopi Indian"), or
  3. a name in TITLE_NAMES.

Names several nations share ("Sioux", "Chippewa", "Winnebago Indians") link none, nor does a federal agency named for a
nation ("Yankton Agency"), which served others too. Federal Register documents and cases are left out: the nations they
name are matched from their whole text (scripts/law/federal_register_nations.py; nations_in_case).

Steps:
  table    writes research/nation-names/title-links.csv: each record, its title's words and the nations.
  records  writes the nations into the records that still have none.

Usage:
  python3 scripts/law/title_nations.py table
  python3 scripts/law/title_nations.py records
"""
from __future__ import annotations

import argparse
import csv
import re
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from nation_names import NationNames, people_names  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
SOURCES = ROOT / "content" / "sources"
OUT = ROOT / "research" / "nation-names" / "title-links.csv"
KINDS = {"congressional-document", "federal-statute", "federal-agency-document", "federal-regulation", "executive-order"}
# The first of a record's fields that come after its nations (schemas/source.schema.json).
AFTER_TRIBES = re.compile(r"^(?:jurisdictions|methods|topics|subjects|annotation|access|sensitivity|found_in|notes|review):", re.M)
# Words of a title that mean one nation although its people's name is shared, each searched for in the whole title.
TITLE_NAMES = [(re.compile(pattern), nation) for pattern, nation in [
    (r"\bPapagos?\b", "tohono-oodham-nation-of-arizona"),
    (r"\bNez Perc[eé]s? (?:Indian |Tribe|Nation|Reservation)", "nez-perce-tribe"),
    (r"\bChoctaws?(?:,| and| or) (?:and )?Chickasaws?\b|\bChickasaws?(?:,| and| or) (?:and )?Choctaws?\b|(?<!Mississippi )\bChoctaw Nation\b", "the-choctaw-nation-of-oklahoma"),
    (r"\bSeminole Nation\b|\bCreek,? and Seminole\b", "the-seminole-nation-of-oklahoma"),
    (r"\bSeminole (?:Tribe|Indians) (?:of|in) Florida\b", "seminole-tribe-of-florida"),
    (r"\bCreek Nation\b", "the-muscogee-nation"),
    (r"\bWinnebago (?:Indian )?Reservation,? (?:in )?Nebr", "winnebago-tribe-of-nebraska"),
]]
# Another nation, a state or a place: "Kansas Indian lands" are lands in Kansas, and the Miami Nation of Indiana is not the Miami Tribe of Oklahoma.
NOT_THE_NATION = re.compile(
    r"\bIndiana Miami|\bMiami (?:Indians?|Nation|Tribe) (?:of|in) Indiana|\bMiami Indians of Eel|\bKansas (?!Indians|Tribe|and Sac and Fox)[^.]*Indian|\bPoarch|\bEastern (?:Band of )?Creek|"
    r"\bWestern Cherokee|^(?!.*Mississippi).*\bCherokee Tribe\b|\bKickapoo Tribe\b(?! of)|\bDakota Indian|\ba Miami Indian|"
    r"\bCreek Nation East|\bKlamath (?:and Trinity|River)|\bEastern Pequot|\bLower Muskogee", re.I)
# Before a people's name, a word that makes it another nation's.
OTHER_BEFORE = r"(?<!Absentee )(?<!Eastern )(?<!Western )(?<!Northern )(?<!Southern )(?<!Upper )(?<!Lower )(?<!Little )(?<!Fort )(?<!San )(?<!United )"
LIST = r"(?:(?:,| and|, and) (?:the )?[A-Z][\w'’]+(?: [A-Z][\w'’]+)?)*"
AFTER = r"(?= ?" + LIST + r" (?:Tribes?|Nation|Bands?|Indians?|Reservation|Pueblos?|Allotte|Rancheria|Village|Community)\b)"


def single_names() -> dict[str, str]:
    """Each name of a people that one nation alone has, to the nation."""
    return {name: next(iter(nations)) for name, nations in people_names() if len(nations) == 1 and len(name) > 3}


def title_links(title: str, records: NationNames, single: dict[str, str], pattern: re.Pattern[str]) -> list[tuple[str, str]]:
    """Each nation the title names, with the title's words."""
    if NOT_THE_NATION.search(title):
        return []
    found: dict[str, str] = {}
    for nation, words in records.named(title):
        if re.search(re.escape(words) + r" Agency", title) or words in ("Apache Tribe", "Dakota"):
            continue
        found.setdefault(nation, words)
    for name, nation in TITLE_NAMES:
        match = name.search(title)
        if match:
            found.setdefault(nation, match.group(0).strip())
    for match in pattern.finditer(title):
        found.setdefault(single[match.group(1)], match.group(0))
    return [(words, nation) for nation, words in found.items()]


def without_nations() -> list[tuple[Path, str, str]]:
    """Each record of KINDS that links no nation: its file, key and title."""
    found = []
    for path in sorted(SOURCES.glob("*/*.yaml")):
        text = path.read_text(encoding="utf-8")
        kind = re.search(r"^kind: (.*)$", text, re.M)
        if not kind or kind.group(1) not in KINDS or re.search(r"^tribes:", text, re.M):
            continue
        title = re.search(r"^  title: (.*(?:\n    .*)*)", text, re.M)
        if title:
            found.append((path, path.stem, yaml.safe_load("title: " + title.group(1))["title"]))
    return found


def table(_: argparse.Namespace) -> None:
    records, single = NationNames(), single_names()
    pattern = re.compile(OTHER_BEFORE + r"(?<![\w-])(" + "|".join(sorted(map(re.escape, single), key=len, reverse=True)) + r")(?:e?s)?" + AFTER)
    rows = []
    for _path, key, title in without_nations():
        links = title_links(str(title), records, single, pattern)
        if links:
            rows.append([key, ";".join(words for words, _nation in links), ";".join(nation for _words, nation in links)])
    with OUT.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["key", "words", "nations"])
        writer.writerows(rows)
    print(f"{len(rows)} records name a nation in their title and link none", file=sys.stderr)


def records(_: argparse.Namespace) -> None:
    with OUT.open(encoding="utf-8") as handle:
        links = {row["key"]: row["nations"].split(";") for row in csv.DictReader(handle)}
    written = 0
    for path, key, _title in without_nations():
        if key not in links:
            continue
        text = path.read_text(encoding="utf-8")
        after = AFTER_TRIBES.search(text)
        at = after.start() if after else len(text)
        path.write_text(text[:at] + "tribes:\n" + "".join(f"- {nation}\n" for nation in links[key]) + text[at:], encoding="utf-8")
        written += 1
    print(f"{written} records linked to the nation their title names", file=sys.stderr)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    steps = parser.add_subparsers(dest="step", required=True)
    steps.add_parser("table").set_defaults(run=table)
    steps.add_parser("records").set_defaults(run=records)
    args = parser.parse_args()
    args.run(args)


if __name__ == "__main__":
    main()
