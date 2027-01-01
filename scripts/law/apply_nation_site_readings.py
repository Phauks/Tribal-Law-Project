#!/usr/bin/env python3
"""Correct the records of documents found on nations' websites from a reading of the whole texts.

The December 2026 sweep of nations' websites (scripts/law/nation_site_documents.py) took each document's kind and title
from the link and the file name, so a code chapter could be titled "Download" and a blank court form could be filed as
a law. From Dec. 24, 2026 to Jan. 1, 2027 AI readers read every one of those documents in full. What they found about
each record is in research/acquisition/nation-sites/readings.csv, after these checks: every quoted date was found in
the text by script, every title was compared with the words the document prints, and the doubtful ones were settled by
a second AI reader. No person has checked them, so every record stays Unverified.

    python3 scripts/law/apply_nation_site_readings.py

It changes the title, kind, genre, date, subjects, topics, rights, notes and review of each record, and the title and
kind of the nation page entry that cites it. A record it has already changed is left alone.
"""

from __future__ import annotations

import csv
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
SOURCES = ROOT / "content" / "sources"
TRIBES = ROOT / "content" / "tribes"
READINGS = ROOT / "research" / "acquisition" / "nation-sites" / "readings.csv"
SESSION = "2027-01-01-nation-laws-reading"
LOADER = getattr(yaml, "CSafeLoader", yaml.SafeLoader)
DUMPER = getattr(yaml, "CSafeDumper", yaml.SafeDumper)
SCRIPTED = re.compile(r"(?:;|\.) the kind \([^)]*\) and title were taken from the link and the document's opening text by script, and nobody has read the document against the record yet \(Unverified\)\.")
DATE_IS = {"adopted": "the day it was adopted", "amended": "the day it was last amended", "effective": "the day it took effect, the only date it prints"}
STATUS = {
    "draft": "The copy is marked as a draft.",
    "proposed": "The copy is a proposal and does not show that it was adopted.",
    "unsigned": "The adoption lines of this copy are blank, so it does not show whether or when it was adopted.",
    "marked-changes": "The copy shows added and struck words.",
    "repealed": "The text says it was repealed.",
}
UNITED_STATES = {"Federal law": "United States Congress", "Bill": "United States Congress", "Senate report": "United States Senate", "Treaty": "United States"}
NO_AUTHOR = {"State law", "Local law", "Article", "Letter", "Grant document"}
OUTSIDE = "A work by an outside author or publisher that the nation's website carries; cited and linked only. The project's copy is private."
PRIVATE = "Names a private person. Cited and linked only; the project's copy is held back for a privacy review."
NOT_LAW = "Published on the nation's own website, and not a law. The copy is served on this site (decision record 0031); the nation can ask to have it taken down."


def correct(record: dict, row: dict, rows: dict) -> dict:
    citation, genre = dict(record["citation"]), row["genre"]
    citation["title"] = row["title"]
    author = citation.pop("author", None)
    if genre in UNITED_STATES:
        author = [{"literal": UNITED_STATES[genre]}]
    elif genre in NO_AUTHOR or row["hold"] == "outside work":
        author = None
    elif row["enacted_by"]:
        author = [{"literal": "Minnesota Chippewa Tribe"}]
        record["tribes"] = [row["enacted_by"], *record["tribes"]]
    new = {"type": citation.pop("type"), "title": citation.pop("title")}
    if author:
        new["author"] = author
    genre = genre or citation.get("genre", "")
    citation.pop("genre", None)
    if genre:
        new["genre"] = genre
    if row["date"]:
        citation.pop("issued", None)
        new["issued"] = {"date-parts": [[int(part) for part in row["date"].split("-")]]}
    record["citation"] = {**new, **citation}
    record["kind"] = row["kind"]
    if genre in ("Federal law", "Bill", "Senate report"):
        record["jurisdictions"] = [{"level": "federal"}]
    if row["hold"]:
        record["rights"] = {"status": "no-permission-needed", "basis": "link-only", "basis_note": PRIVATE if row["hold"] == "private person" else OUTSIDE, "redistribution": False}
    elif genre in ("Federal law", "Bill", "Senate report", "Treaty"):
        record["rights"] = {**record["rights"], "basis": "us-government-work", "basis_note": "A work of the United States government, not subject to copyright (17 U.S.C. § 105)."}
    elif row["not_law"] and record["rights"].get("redistribution"):
        record["rights"]["basis_note"] = NOT_LAW
    record["topics"] = list(dict.fromkeys([*record["topics"], *filter(None, row["topics"].split(";"))]))
    if row["subjects"]:
        record = {field: value for name, item in record.items() for field, value in
                  ([(name, item)] if name != "topics" else [(name, item), ("subjects", row["subjects"].split(";"))])}
    record["found_in"] = list(dict.fromkeys([*record["found_in"], SESSION]))
    if row["unreadable"]:
        said = "; the scan is upside down and could not be read, so the title is the nation's link text and no person has checked the record (Unverified)."
    else:
        when = f" (the date is {DATE_IS[row['date_is']]})" if row["date"] else ""
        said = f"; an AI reader read the whole document, and its title, kind and date{when} were taken from the text and checked against it by script. No person has checked them (Unverified)."
        if not row["date"]:
            said = said.replace("its title, kind and date", "its title and kind")
    words, count = SCRIPTED.subn(lambda _: said, record["notes"])
    if count != 1:
        raise SystemExit(f"{record['key']}: the notes do not hold the sentence this script replaces")
    if row["status"]:
        words += " " + ("Some adoption lines of this copy are blank." if row["status"] == "unsigned" and row["date"] else STATUS[row["status"]])
    if row["not_law"] and row["about"]:
        words += f" It is not a law of the nation. An AI reader describes it this way: {row['about']}"
    if row["replaced_by"]:
        later = rows[row["replaced_by"]]
        words += f" This is an older edition: the nation's website also has one dated {later['date']} ({later['key']})."
    record["notes"] = words
    checks = [dict(check, detail=check["detail"].replace("; the document was not read", "")) if check["check"] == "listing" else check for check in record["review"]["checks"]]
    if not row["unreadable"]:
        checks.insert(0, {"check": "title-page", "result": "settled", "detail": f"Title{', kind and date' if row['date'] else ' and kind'} taken from the whole text by an AI reader and checked against it by script, Jan. 1, 2027"})
    record["review"] = {**record["review"], "checks": checks}
    return record


def correct_profile(text: str, rows: dict, old_titles: dict) -> str:
    """Give each governing document entry that cites a corrected record its new title and kind, and drop the ones that are not laws."""
    found = re.search(r"^governing_documents:\n((?:[- ] .*\n)+)", text, re.MULTILINE)
    if not found:
        return text
    kept = []
    for item in re.split(r"(?m)^(?=- )", found.group(1))[1:]:
        entry = yaml.load(item, Loader=LOADER)[0]
        row = rows.get(entry.get("source"))
        if row and entry.get("title") == old_titles.get(entry["source"]):
            if row["not_law"]:
                continue
            entry["title"] = row["title"]
            if row["kind"] == "tribal-code" and entry["kind"] in ("constitution", "court-rules"):
                entry["kind"] = "law-code"
            entry["locator"] = "the document itself"
            entry["note"] = entry.get("note", "").replace("by script (Unverified)", "by script; the title was read from the text by an AI reader (Unverified)")
            if row["hold"]:
                entry["note"] = entry["note"].replace(" The site serves our copy (decision record 0031).", "")
            item = yaml.safe_dump([entry], sort_keys=False, allow_unicode=True, width=10**6)
        kept.append(item)
    block = "governing_documents:\n" + "".join(kept) if kept else ""
    return text[: found.start()] + block + text[found.end():]


def main() -> int:
    rows = {row["key"]: row for row in csv.DictReader(READINGS.open(encoding="utf-8"))}
    old_titles, changed = {}, 0
    for key, row in rows.items():
        path = SOURCES / key[0] / f"{key}.yaml"
        record = yaml.load(path.read_text(encoding="utf-8"), Loader=LOADER)
        if SESSION in record["found_in"]:
            continue
        old_titles[key] = record["citation"]["title"]
        record = correct(record, row, rows)
        path.write_text(yaml.dump(record, Dumper=DUMPER, sort_keys=False, allow_unicode=True, width=110), encoding="utf-8")
        changed += 1
    profiles = 0
    for path in sorted(TRIBES.glob("*/*.yaml")):
        before = path.read_text(encoding="utf-8")
        after = correct_profile(before, rows, old_titles)
        if after != before:
            path.write_text(after, encoding="utf-8")
            profiles += 1
    print(f"{changed} records and {profiles} profiles changed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
