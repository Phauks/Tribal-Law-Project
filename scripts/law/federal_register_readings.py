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
  native      how far the document is about Native people or nations: about, affects, mention, none, or unsure where Haiku
              alone said none or mention and the document's text still names Indians or tribes (ask again before relying on it)
  subjects    the subjects of Indian law it deals with, from the schema's closed list
  topics      up to four topics, from TOPICS
  nations     each Native nation, village or corporation it deals with, as printed (none kept for a list of over forty)
  tribes      today's nation profiles those names mean (scripts/law/federal_register_nations.py), and each nation the
              record was already linked to that the document's own text names
  read_from   recut (the document cut again from its own pages, column by column) or stored (the text already kept)
  read_by     who read it
  read_on     the day it was read

`table` joins the readers' answer files (one JSON object a line, a file a batch) into readings.csv, keeping the rows of
documents the files do not cover. An answer marked "checked": "sonnet" was read again by Claude Sonnet and corrected; "twice" was
read by Haiku two times, and "opus" was read and titled by Claude Opus.
Haiku missed Native provisions in long documents, so its word alone neither calls a document non-Native nor unlinks a
nation: --texts is the folder of texts they read (year__number.txt), and the text has to agree. Subjects, topics and nations are kept only where the document reaches Native people.

`records` writes the title and author on the record, adds its subjects and topics, links its nations, rebuilds its notes,
and gives the same title to the document's two rows in the capture index. The nation links the cutter made from the page's
first lines give way to the reading's unless the document's own text names the nation; where the reading names no nation of today's, a document that reaches Native people
keeps the cutter's. The record keeps the kind its page's running head gives. A second run changes nothing.
federal_register_issues.py leaves every record named here alone, so a later run of it does not put the old titles back.

  python3 scripts/law/federal_register_readings.py table --answers DIR --texts DIR --read-on 2026-12-24
  python3 scripts/law/federal_register_readings.py records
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
sys.path.insert(0, str(ROOT / "scripts/law"))
sys.path.insert(0, str(ROOT / "scripts/captures"))
import capture_index  # noqa: E402
import nation_names  # noqa: E402
from federal_register_documents import dump  # noqa: E402

READINGS = ROOT / "research/acquisition/federal-register-1936-1993/readings.csv"
SOURCES = ROOT / "content/sources"
LOADER = getattr(yaml, "CSafeLoader", yaml.SafeLoader)
FIELDS = ["id", "title", "author", "kind", "native", "subjects", "topics", "nations", "tribes", "read_from", "read_by", "read_on"]
SUBJECTS = ("land treaties jurisdiction criminal family gaming environment religion culture government citizenship taxation trust sovereign-immunity "
            "tribal-courts dispute-resolution").split()
TOPICS = ("appropriations-and-grants judgment-funds land-withdrawals land-sales-and-leases reservations allotment recognition tribal-government enrollment "
          "elections liquor law-enforcement courts education health child-welfare housing employment business-and-loans roads-and-rights-of-way mining "
          "oil-and-gas timber water-and-irrigation irrigation-charges grazing fisheries hunting-and-wildlife religious-freedom graves-and-remains "
          "historic-preservation arts-and-crafts gaming claims alaska-native-corporations hawaiian-homes environmental-review taxation "
          "voting-and-civil-rights statistics agency-organization information-collection meetings").split()
KINDS = {"Rule", "Proposed Rule", "Notice", "Presidential Document"}
NATIVE = {"about", "affects"}
READER = "Claude Haiku 5.5"
CHECKED = "Claude Haiku 5.5, corrected by Claude Sonnet"
TWICE = "Claude Haiku 5.5, read twice"
LARGEST = "Claude Opus 5.6"
CUTTER = "scripts/law/federal_register_issues.py"
UNREAD = "Federal Register document (heading not read from the scan)"
# The record's place in the Federal Register and in the scan, as federal_register_issues.py wrote them in its notes.
PLACE = re.compile(r", (\d+ Fed\. Reg\.(?: [\d,]+)? \([^()]+\))\. Cut from the day's issue on GovInfo \((FR-[\d-]+, pages \d+-\d+ of the scan)\)")
NATIVE_WORDS = re.compile(
    r"\b(?:American Indians?|Indian (?:trib\w+|lands?|reservations?|country|nations?|affairs|self-determination|child\w*|health|education|housing|"
    r"organizations?|communit\w+|pueblos?|allot\w*)|Indians|trib(?:e|es|al)|Alaska Natives?|Native (?:Americans?|Hawaiians?|villages?)|Eskimos?|Aleuts?|"
    r"Pueblos?)\b", re.I)
# A paper these offices issued is about Native people even when its own words do not name them (an order delegating authority).
NATIVE_OFFICES = re.compile(r"Indian (?:Affairs|Health Service|Arts and Crafts|Gaming|Claims Commission|Education)|Navajo and Hopi|Native Hawaiian")
PASSING = 5  # a document said only to mention Native people, whose text names them more often than this, is unsure
KEPT = {
    "about": "kept because it is about Native people or nations",
    "affects": "kept because part of it reaches Native people or nations",
    "mention": "kept because its pages name Indians or tribes, though the document itself names them only in passing",
    "none": "kept because its pages name Indians or tribes, though the document itself does not",
    "unsure": "kept because its pages name Indians or tribes",
}


def readings() -> dict[str, dict]:
    if not READINGS.exists():
        return {}
    with READINGS.open(encoding="utf-8", newline="") as handle:
        return {row["id"]: row for row in csv.DictReader(handle)}


def author_of(agency: str) -> str:
    text = re.sub(r"\s+", " ", agency or "").strip().rstrip(".")
    text = re.sub(r"^(?:United States|US) ", "U.S. ", text)
    if text.startswith("Bureau of Land Management"):
        text = "Department of the Interior, " + text
    return "U.S. " + text if text.startswith("Department of") else text


def one_spelling(rows: dict[str, dict]) -> None:
    """An office printed both with and without "U.S." gets the spelling most rows have."""
    count = collections.Counter(row["author"] for row in rows.values())
    for row in rows.values():
        author = row["author"]
        other = author[5:] if author.startswith("U.S. ") else "U.S. " + author
        if author and (count[other], other) > (count[author], author):
            row["author"] = other


def own_text(folder: Path, identifier: str) -> str:
    """The document's text with words broken at a line's end joined; "" when the folder has none."""
    path = folder / f"{identifier.replace('/', '__')}.txt"
    text = path.read_text(encoding="utf-8", errors="replace") if path.exists() else ""
    return re.sub(r"\s+", " ", re.sub(r"[\u00ad-]\s*\n\s*", "", text))


def agreed(native: str, text: str) -> str:
    """Haiku's own "none" or "mention", or "unsure" where the text does not bear it out (or there is no text to ask)."""
    if native in NATIVE:
        return native
    count = len(NATIVE_WORDS.findall(text))
    return native if text and count <= (PASSING if native == "mention" else 0) else "unsure"


def linked_before() -> dict[str, list[str]]:
    """The nations each stored document's record is linked to now."""
    linked = {}
    for row in capture_index.read_rows():
        match = re.match(r"federal-register/(\d{4}/.+)\.pdf$", row["key"])
        path = SOURCES / row["records"][:1] / f"{row['records']}.yaml"
        if match and row["records"] and path.exists():
            linked[match.group(1)] = yaml.load(path.read_text(encoding="utf-8"), Loader=LOADER).get("tribes") or []
    return linked


def table(args: argparse.Namespace) -> None:
    from federal_register_nations import Nations  # noqa: PLC0415  (only this step needs the nation profiles)

    nations, names, linked, texts = Nations(), nation_names.NationNames(), linked_before(), Path(args.texts)
    stored = {row["key"][len("federal-register/"):-len(".pdf")] for row in capture_index.read_rows()
              if re.match(r"federal-register/\d{4}/.+\.pdf$", row["key"])}
    recut = set(Path(args.recut).read_text(encoding="utf-8").split()) if args.recut else set()
    rows = readings()
    by_hand = {identifier for identifier, row in rows.items() if row["read_by"] not in {READER, CHECKED, TWICE}}
    for path in sorted(Path(args.answers).glob("*.jsonl")):
        for line in path.read_text(encoding="utf-8").splitlines():
            answer = json.loads(line)
            identifier = answer["id"]
            if identifier not in stored:
                continue  # a notice found beside another, not stored on its own yet
            checked = {"sonnet": CHECKED, "twice": TWICE, "opus": LARGEST}.get(answer.get("checked"), "")
            text = own_text(texts, identifier)
            author = author_of(answer.get("agency", ""))
            native = "about" if NATIVE_OFFICES.search(author) else answer["native"] if checked else agreed(answer["native"], text)
            reaches = native in NATIVE
            printed = [re.sub(r"\s+", " ", name).strip().replace(";", ",") for name in answer.get("nations") or []] if reaches else []
            tags = {
                "subjects": ";".join(s for s in dict.fromkeys(answer.get("subjects") or []) if s in SUBJECTS) if reaches else "",
                "topics": ";".join(t for t in dict.fromkeys(answer.get("topics") or []) if t in TOPICS) if reaches else "",
                "nations": ";".join(dict.fromkeys(printed)),
            }
            meant = {name: nations.nations_named(name) for name in printed}
            tribes = list(dict.fromkeys(nation for found in meant.values() for nation in found))
            # A nation found only inside another's name ("Apache Tribe of the Mescalero Reservation") was the rule's mistake.
            inside = {nation for name, found in meant.items() if found for nation in names.find(name)}
            unlinked = [nation for nation in linked.get(identifier, []) if nation not in tribes and nation not in inside]
            if unlinked and not checked:
                named = names.find(text)
                tribes += [nation for nation in unlinked if nation in named or not text]
            tags["tribes"] = ";".join(tribes)
            if identifier in by_hand:  # titled by hand from the whole document; the reader's tags still apply
                rows[identifier].update(tags if rows[identifier]["native"] in NATIVE else {"tribes": tags["tribes"]})
                continue
            kind = "Notice" if answer["kind"] == "Sunshine Act Meeting" else answer["kind"]
            rows[identifier] = {
                "id": identifier, "title": re.sub(r"\s+", " ", answer["title"]).strip(), "author": author,
                "kind": kind if kind in KINDS else "", "native": native, **tags,
                "read_from": "recut" if identifier in recut else "stored", "read_by": checked or READER, "read_on": args.read_on}
    one_spelling(rows)
    with READINGS.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, FIELDS, lineterminator="\n", restval="")
        writer.writeheader()
        writer.writerows(rows[identifier] for identifier in sorted(rows))
    print(f"{len(rows)} readings: {dict(collections.Counter(row['native'] for row in rows.values()))}")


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


def tagged(record: dict, reading: dict) -> dict:
    """The record with the reading's nations, subjects and topics, placed before its access block or else its notes."""
    tags = {field: [value for value in (reading.get(field) or "").split(";") if value] for field in ("tribes", "topics", "subjects")}
    if not tags["tribes"] and reading["native"] in NATIVE:
        tags["tribes"] = record.get("tribes") or []
    for field in ("topics", "subjects"):
        tags[field] = list(dict.fromkeys((record.get(field) or []) + tags[field]))
    before = next(field for field in ("access", "found_in", "notes") if field in record)
    result = {}
    for field, value in record.items():
        if field == before:
            result.update({name: values for name, values in tags.items() if values})
        if field not in tags:
            result[field] = value
    return result


def write_records(args: argparse.Namespace) -> None:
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
        record = yaml.load(before, Loader=LOADER)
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
        record = tagged(record, reading)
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


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.strip().split("\n\n")[0])
    steps = parser.add_subparsers(dest="step", required=True)
    step = steps.add_parser("table", help="join the readers' answer files into readings.csv")
    step.add_argument("--answers", required=True, help="the folder of answer files, *.jsonl, a later name winning")
    step.add_argument("--texts", required=True, help="the folder of the texts the readers read, year__number.txt")
    step.add_argument("--recut", help="a file naming the documents read from their recut text, one id a line")
    step.add_argument("--read-on", required=True, help="the day they were read")
    step.set_defaults(run=table)
    steps.add_parser("records", help="write the readings on the records").set_defaults(run=write_records)
    args = parser.parse_args()
    args.run(args)


if __name__ == "__main__":
    main()
