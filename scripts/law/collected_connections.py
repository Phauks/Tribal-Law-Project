#!/usr/bin/env python3
"""Connect the documents internet_archive_volumes.py collected to nations, subjects, topics and laws, and correct them.

The January 2027 collections (research/acquisition/<collection>/selection.csv) took their titles, dates and numbers
from catalog entries, and only the few titles that name a nation linked one. On Jan. 1, 2027 an AI model (Claude Haiku)
read every document of the collections below from first page to last, in pieces of whole pages (about 90 KB each), and
answered the questions in research/acquisition/reading-brief.md. This turns those answers, and what scripts can read
from the scans by themselves, into tables, and the tables into the records:

  table    joins the answers into research/acquisition/<collection>/connections.csv, one row a document:
             spoke     nations whose own officers, members or representatives testify, write or sign in the document
             about     nations the document, or a whole article, chapter or section of it, is about
             subjects, topics   the ones found in the most pieces (at most four and five)
             dates     the days a hearing was held, or a paper's own date
             bills     the bills the title page prints, and laws, the records of the laws those bills became
             names     the names that link no one nation ("Chippewa"), left out of the record
           A nation counts only where the words the reader quoted for it stand in the text. Names are linked by the
           nations' own records (nation_names.py, serial_set_tags.py) and by names-in-documents.csv, the printed names
           those do not link.
  records  writes the tables, and research/acquisition/corrections.csv, into the records. Nothing a record lists is
           taken off unless corrections.csv says so. Rerunning it changes nothing. internet_archive_volumes.py records
           writes its records anew, so run this after it.

A hearing's days are the ones selection.csv gives (`held`, or the year, month and day), which were checked by eye
against the scans where the catalog and the scan disagreed. Where it gives none, they come from the title page and from
the weekday line that opens each sitting ("THURSDAY, JUNE 21, 1984"), kept only where the weekday is right for the
date. corrections.csv covers nations and bills alone. Bills since 1973 were looked up at Congress.gov; a law is
linked when the document's own bill became it, or when a bill Congress.gov calls identical, or a related bill with the
same title, did (bills.csv).

No person has checked the answers, so every record stays Unverified.

Usage:
  python3 scripts/law/collected_connections.py table --collection NAME --answers DIR --texts DIR
  python3 scripts/law/collected_connections.py records
"""
from __future__ import annotations

import argparse
import collections
import csv
import datetime as dt
import json
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "law"))
ACQUISITION = ROOT / "research" / "acquisition"
SOURCES = ROOT / "content" / "sources"
SCRIPT = "scripts/law/collected_connections.py"
COLLECTIONS = ("interior-tribal-consultations", "reform-and-policy-records", "congressional-committees")
FIELDS = ["key", "spoke", "about", "subjects", "topics", "dates", "bills", "laws", "names"]
MOST_SUBJECTS, MOST_TOPICS = 4, 5
LOADER = getattr(yaml, "CSafeLoader", yaml.SafeLoader)
MONTHS = "january february march april may june july august september october november december".split()
DAYS = "monday tuesday wednesday thursday friday saturday sunday".split()
MONTH = "|".join(MONTHS)
NOTE = ("Nations, subjects and topics from an AI model's reading of the whole document on Jan. 1, 2027, each nation checked by script against the words quoted for it "
        f"({SCRIPT}).")


def read_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: Path, fields: list[str], rows: list[dict]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def several(cell: str) -> list[str]:
    return [part.strip() for part in cell.split(" | ") if part.strip()]


# Nations -------------------------------------------------------------------------------------------------------------
class Linker:
    """The nations a printed name links: a listed name first, then the nations' own records, then the people it names."""

    def __init__(self) -> None:
        import serial_set_tags as tags
        from nation_names import NationNames
        self.tags, self.matcher = tags, NationNames()
        self.records, self.peoples = tags.profile_names(), tags.names_of_peoples()
        self.listed = {self.plain(row["name"]): several(row["nations"]) for row in read_csv(ACQUISITION / "names-in-documents.csv")}

    @staticmethod
    def plain(name: str) -> str:
        name = re.sub(r"\s*\([^)]*\)?", "", name).lower().replace("’", "'")
        return " ".join(re.sub(r"[^a-z0-9' ]+", " ", name).split())

    def nations(self, name: str) -> tuple[list[str], bool]:
        """The nations, and whether the name is a people's rather than one nation's."""
        plain = self.plain(name)
        if plain in self.listed:
            return self.listed[plain], False
        bare = re.sub(r"\s*\([^)]*\)?", "", name).strip(" ,;")
        found = self.matcher.find(bare)
        if 0 < len(found) <= self.tags.MOST_PROFILES:
            return found, len(found) > 1
        for part in dict.fromkeys([bare, bare.split(",")[0]]):
            found = self.tags.nations_for(part, *self.records)
            if found:
                return found, len(found) > 1
            found, _ = self.tags.document_nations("", [part], self.records, self.peoples)
            if found:
                return found, len(found) > 1
        return [], False


def letters(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def stands_in(quote: str, text: str) -> bool:
    """Whether the quoted words stand in the text (both as letters()), allowing for a few corrected scan errors."""
    quote = letters(quote)
    if len(quote) < 8:
        return False
    parts = [quote[i:i + 8] for i in range(len(quote) - 7)]
    return quote in text or sum(part in text for part in parts) / len(parts) >= .7


def linked(answers: list[tuple[dict, str]], linker: Linker) -> tuple[dict[str, list[str]], list[str]]:
    """The nations that speak and that the document is about, and the names that link none."""
    exact: dict[str, list[str]] = {"spoke": [], "about": []}
    peoples: list[tuple[str, list[str]]] = []
    unlinked: list[str] = []
    for answer, text in answers:
        for field in exact:
            for entry in answer.get(field) or []:
                if not isinstance(entry, dict) or not entry.get("name") or not stands_in(str(entry.get("words") or ""), text):
                    continue
                nations, people = linker.nations(entry["name"])
                if not nations:
                    unlinked.append(Linker.plain(entry["name"]))
                elif people:
                    peoples.append((field, nations))
                else:
                    exact[field] += nations
    # A people's name ("Ute") adds nothing where the document names one of its nations.
    named = set(exact["spoke"] + exact["about"])
    for field, nations in peoples:
        if not named & set(nations):
            exact[field] += nations
    return {field: list(dict.fromkeys(nations)) for field, nations in exact.items()}, list(dict.fromkeys(unlinked))


def most_found(answers: list[dict], field: str, known: set[str], most: int) -> list[str]:
    counts = collections.Counter(tag for answer in answers for tag in dict.fromkeys(answer.get(field) or []) if tag in known)
    order = {tag: n for n, tag in enumerate(dict.fromkeys(tag for answer in answers for tag in answer.get(field) or []))}
    # In a long document, a tag found in one piece of many is a passing one.
    least = max(1, round(len(answers) * .15))
    return [tag for tag in sorted(counts, key=lambda tag: (-counts[tag], order[tag])) if counts[tag] >= least][:most]


# Dates ---------------------------------------------------------------------------------------------------------------
SITTING = re.compile(rf"\b({'|'.join(DAYS)})\s*[,.]?\s+({MONTH})\s*[,.]?\s*(\d{{1,2}})\s*[,.]?\s*((?:1[789]|20)\d\d)\b", re.I)
MET = re.compile(r"\bmet\b|convened|came to order|assembled", re.I)
MEETING = re.compile(r"consultation|session|meeting|held|conducted|received|comment|day,|year end|letter of", re.I)
WEEKDAY = re.compile("|".join(DAYS), re.I)
SEATED = re.compile(r"committee|commission|senate|representatives", re.I)
RUN = re.compile(rf"((?:\b(?:{MONTH})\b[\s,.]*(?:\d{{1,2}}[\s,;]*(?:and|&|-)?[\s,;]*)+)+)((?:1[789]|20)\d\d)\b", re.I)
PART = re.compile(rf"({MONTH})\b[\s,.]*((?:\d{{1,2}}[\s,;]*(?:and|&|-)?[\s,;]*)+)", re.I)


def day(year: str | int, month: str, number: str | int) -> str:
    try:
        return dt.date(int(year), MONTHS.index(month.lower()) + 1, int(number)).isoformat()
    except ValueError:
        return ""


def printed_dates(text: str) -> list[str]:
    """Every date in the words, with runs such as "February 21 and 23, 1984" taken apart."""
    found = []
    for run in RUN.finditer(re.sub(r"\s+", " ", text)):
        for part in PART.finditer(run[1]):
            found += [day(run[2], part[1], number) for number in re.findall(r"\d{1,2}", part[2])]
    return sorted(set(filter(None, found)))


def full_dates(words: str) -> list[str]:
    """The full dates in a few words: 2021-09-15, September 15, 2021 or SEP 15 2021."""
    found = ["-".join(parts) for parts in re.findall(r"\b(\d{4})[-.](\d\d)[-.](\d\d)\b", words)]
    for month, number, year in re.findall(r"\b([A-Za-z]{3,9})[\s.-]+(\d{1,2})\s*[,.]?\s*(\d{4})\b", words):
        name = next((name for name in MONTHS if name.startswith(month.lower())), "")
        if name:
            found.append(day(year, name, number))
    return sorted(set(filter(None, found)))


def sittings(text: str) -> list[str]:
    """The days on which the text says the committee met, where the weekday printed is the date's own."""
    text = re.sub(r"\s+", " ", text)
    found = set()
    for match in SITTING.finditer(text):
        date = day(match[4], match[2], match[3])
        if date and DAYS[dt.date.fromisoformat(date).weekday()] == match[1].lower() and MET.search(text, match.end(), match.end() + 500) and SEATED.search(text, match.end(), match.end() + 120):
            found.add(date)
    return sorted(found)


def years_of(congress: int | None) -> set[int]:
    return set(range(1787 + 2 * congress, 1790 + 2 * congress)) if congress else set()


TITLE_PAGE = re.compile(r"hearings?\s+(?:before|held|on)|hearings?\b[\s\S]{0,40}\bbefore|to\s+accompany|CONGRESS[\s\S]{0,200}SESSION", re.I)
CONTENTS = re.compile(r"^\s*(?:T\s?A\s?B\s?L\s?E\s+O\s?F\s+)?C\s?O\s?N\s?T\s?E\s?N\s?T\s?S\s*\.?\s*$", re.M | re.I)


def title_page(text: str) -> str:
    """The words of the title pages: of the first 12 pages, up to three that say what the paper is, before its contents."""
    found = []
    for page in text.split("\f")[:12]:
        if CONTENTS.search(page):
            break
        if TITLE_PAGE.search(page) and not re.search(r"A\s+BILL\s*\n|Be it enacted|ordered to be printed in", page):
            found.append(page)
        if len(found) == 3:
            break
    return "\n".join(found)


def dates_of(selected: dict, answers: list[dict], text: str) -> list[str]:
    """The days a hearing was held, or the paper's own date, where the catalog entry gave none or missed some."""
    issued = [selected[part] for part in ("year", "month", "day") if selected[part]]
    years = years_of(int(selected["congress"] or 0))
    def fits(date: str) -> bool:
        return not years or int(date[:4]) in years
    if selected["genre"] == "Hearing":
        if selected["held"] or len(issued) == 3:
            return []
        found = [date for date in sittings(text) if fits(date)]
        if not found:
            found = [date for date in printed_dates(title_page(text)) if fits(date)]
            found = found if len(found) <= 6 else []
        words = str(answers[0].get("date_words") or "")
        if not found and not WEEKDAY.match(words):  # a weekday line opens one sitting, perhaps of several
            opening = letters(" ".join(text.split("\f")[:30]))
            found = [date for date in printed_dates(words) if fits(date) and f"{MONTHS[int(date[5:7]) - 1]}{int(date[8:])}" in opening]
        # One day in a book of a thousand pages is not the whole hearing's.
        return [] if len(found) == 1 and len(text) > 2_000_000 else found
    if len(issued) == 3:
        return []
    # A paper that is not a hearing: the one full date the reader gave, or its title, where the opening pages print it.
    # The day of a meeting the paper only announces or reports is not its own date.
    opening = letters(" ".join(text.split("\f")[:12]))
    dated_title = " ".join(re.findall(r"[Ll]etter - (.*)", selected["title"]))
    for words in (answers[0].get("date"), answers[0].get("date_words"), dated_title):
        given = full_dates(str(words or ""))
        if MEETING.search(str(answers[0].get("date_words") or "")) and words != dated_title:
            continue
        if len(given) == 1 and fits(given[0]) and (not issued or issued[0] == given[0][:4]):
            year, month, number = given[0][:4], MONTHS[int(given[0][5:7]) - 1], str(int(given[0][8:]))
            if words == dated_title or re.search(rf"{month[:3]}[a-z0-9]{{0,10}}{year}|{year}0?{int(given[0][5:7])}0?{number}", opening):
                return given
    return []


# The table -----------------------------------------------------------------------------------------------------------
def record_path(key: str) -> Path:
    return SOURCES / key[0] / f"{key}.yaml"


def table(args: argparse.Namespace) -> None:
    from serial_set_reading import SUBJECTS
    topics_known = {row["topic"] for row in read_csv(ACQUISITION / "reading-topics.csv")}
    linker = Linker()
    selection = {row["key"]: row for row in read_csv(ACQUISITION / args.collection / "selection.csv") if row["decision"] == "take"}
    laws = collections.defaultdict(list)
    for row in read_csv(ACQUISITION / "congressional-committees" / "bills.csv"):
        laws[row["key"]].append(row)
    rows, unread = [], []
    for plan in json.loads((Path(args.answers) / "plan.json").read_text(encoding="utf-8")):
        if plan["collection"] != args.collection:
            continue
        pieces = [Path(args.answers) / "out" / f"{unit}.json" for unit in plan["units"]]
        record = yaml.load(record_path(plan["key"]).read_text(encoding="utf-8"), LOADER)
        if not all(piece.exists() for piece in pieces):  # a document not read whole waits
            unread.append(plan["key"])
            continue
        answers = [json.loads(piece.read_text(encoding="utf-8")) for piece in pieces]
        texts = [letters((Path(args.answers) / "units" / f"{unit}.txt").read_text(encoding="utf-8")) for unit in plan["units"]]
        whole = (Path(args.texts) / re.sub(r"\.\w+$", ".txt", record["file"]["storage_key"])).read_text(encoding="utf-8", errors="replace")
        nations, unlinked = linked(list(zip(answers, texts)), linker)
        bills = laws[plan["key"]]
        rows.append({
            "key": plan["key"], "spoke": " | ".join(nations["spoke"]), "about": " | ".join(nations["about"]),
            "subjects": " | ".join(most_found(answers, "subjects", set(SUBJECTS), MOST_SUBJECTS)),
            "topics": " | ".join(most_found(answers, "topics", topics_known, MOST_TOPICS)),
            "dates": " | ".join(dates_of(selection[plan["key"]], answers, whole)), "bills": " | ".join(row["bill"] for row in bills),
            "laws": " | ".join(dict.fromkeys(law for row in bills for law in several(row["laws"]))), "names": " | ".join(unlinked)})
    write_csv(ACQUISITION / args.collection / "connections.csv", FIELDS, sorted(rows, key=lambda row: row["key"]))
    print(f"{len(rows)} documents, {sum(bool(row['spoke'] or row['about']) for row in rows)} with nations, {sum(bool(row['laws']) for row in rows)} with laws; "
          f"{len(unread)} not read whole", *unread[:20], file=sys.stderr)


# The records ---------------------------------------------------------------------------------------------------------
def added(old: list[str] | None, new: list[str]) -> list[str]:
    return list(dict.fromkeys([*(old or []), *new]))


def with_fields(record: dict, fields: dict, after: str) -> dict:
    """The record with the fields set, new ones put after the field named."""
    record = {name: fields.pop(name, value) for name, value in record.items()}
    out = {}
    for name, value in record.items():
        out[name] = value
        if name == after:
            out |= fields
    return {name: value for name, value in out.items() if value not in (None, [], "")}


def connect(record: dict, row: dict, fixes: list[dict]) -> dict:
    citation, legislative = dict(record["citation"]), dict(record.get("legislative") or {})
    drop = collections.defaultdict(set)
    for fix in fixes:
        drop[fix["field"]].add(fix["was"])
        into = "about" if fix["field"] == "nations" else fix["field"]
        row = row | {into: " | ".join(added(several(row[into]), several(fix["now"])))}
    dates = several(row["dates"])
    if dates:
        citation["issued"] = {"date-parts": [[int(part) for part in dates[0].split("-")]]}
        if citation.get("genre") == "Hearing":
            legislative["held"] = dates
    bills = [bill for bill in added(legislative.get("bills"), several(row["bills"])) if bill not in drop["bills"]]
    for field, values in (("bills", bills), ("laws", added(legislative.get("laws"), several(row["laws"])))):
        if values:
            legislative[field] = values
        else:
            legislative.pop(field, None)
    tribes = [nation for nation in added(record.get("tribes"), several(row["spoke"]) + several(row["about"])) if nation not in drop["nations"]]
    fields = {"citation": citation, "tribes": tribes, "subjects": added(record.get("subjects"), several(row["subjects"])), "topics": added(record.get("topics"), several(row["topics"]))}
    if legislative:
        fields["legislative"] = legislative
    return with_fields(record, fields, "jurisdictions")


def records(args: argparse.Namespace) -> None:
    fixes = collections.defaultdict(list)
    for fix in read_csv(ACQUISITION / "corrections.csv"):
        fixes[fix["key"]].append(fix)  # field is nations or bills; "was" is dropped, "now" added
    changed = collections.Counter()
    for collection in args.collection or COLLECTIONS:
        rows = {row["key"]: row for row in read_csv(ACQUISITION / collection / "connections.csv")}
        for selected in read_csv(ACQUISITION / collection / "selection.csv"):
            key = selected["key"]
            if selected["decision"] != "take" or not record_path(key).exists() or not (key in rows or key in fixes):
                continue
            path = record_path(key)
            before = yaml.load(path.read_text(encoding="utf-8"), LOADER)
            after = connect(before, rows.get(key) or dict.fromkeys(FIELDS, ""), fixes[key])
            remarks = " ".join(fix["note"] for fix in fixes[key] if fix["note"] and fix["note"] not in before["notes"])
            if after == before and not remarks:
                continue
            kept = after["notes"].split(" Generated by ")
            if NOTE not in after["notes"] and any(rows.get(key, {}).get(field) for field in ("spoke", "about", "subjects", "topics")):
                remarks = f"{remarks} {NOTE}".strip()
            after["notes"] = f"{kept[0]} {remarks}".strip() + "".join(f" Generated by {part}" for part in kept[1:])
            after["review"] = after["review"] | {"by": SCRIPT, "date": args.date}
            path.write_text(yaml.safe_dump(after, sort_keys=False, allow_unicode=True, width=float("inf")), encoding="utf-8")
            changed[collection] += 1
    print(dict(changed), file=sys.stderr)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    steps = parser.add_subparsers(dest="step", required=True)
    one = steps.add_parser("table")
    one.add_argument("--collection", required=True, choices=COLLECTIONS)
    one.add_argument("--answers", required=True, help="folder with plan.json, units/ and out/")
    one.add_argument("--texts", required=True, help="folder with the stored texts, by storage key")
    two = steps.add_parser("records")
    two.add_argument("--collection", action="append", choices=COLLECTIONS, help="only this collection (may be repeated)")
    two.add_argument("--date", default=dt.date.today().isoformat())
    args = parser.parse_args()
    {"table": table, "records": records}[args.step](args)


if __name__ == "__main__":
    main()
