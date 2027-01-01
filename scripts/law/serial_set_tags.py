#!/usr/bin/env python3
"""Subjects, topics and nation links for the Serial Set documents, from a model's reading of each whole document
(thread "Make the Serial Set documents findable", Dec. 2026; Trevor: "I think most important is making it so the
documents can be found").

Qwen3.8-27B read every document under 400,000 characters whole on a rented GPU on Dec. 18, 2026
(scripts/law/serial_set_gpu_reader.py, research/serial-set/reading-shorter.csv), and the 50 pilot documents the same
way, long volumes in consecutive pieces of whole pages. Each answer names the document's subjects of Indian law (the
schema's closed `subjects` list), its topics (scripts/law/serial_set_reading.py TOPICS, a closed list), and the
nations, people and places it is about, as the document names them.

  table    joins the answers into research/serial-set/tags.csv: one row a document. A document read in pieces keeps
           every subject any piece found, and its five topics found in the most pieces. Each nation the document names
           is linked to the federally recognized nations whose profiles carry that name as their official, alternate,
           former or own name, once case, plurals and words such as "Indians", "tribe" and "nation" are set aside;
           failing that, to the nations whose profiles link a treaty with a party of that name ("Creek Indians"); and
           failing that, to the one nation whose official name holds it ("Umatilla", "Flathead"). A name that links
           none that way, such as an older spelling ("Camanches", "Moqui"), is linked to the nations of the people it
           names (content/search/nation-names.yaml), unless the document is already linked to one of them. A name that
           fits more than four nations, or that many nations share today (GENERIC: "Sioux", "Chippewa", "Apache"),
           links none, so no document is tied to one nation that another was meant.
  nations  links the table's names again, after names were added to the nations' profiles or to nation-names.yaml.

  records  writes the subjects, the topics (beside the free tags a record has) and the nation links into the records.
           People and places stay in the table: records have no field for them yet.

  titles   lists the model's titles that replace ours: research/serial-set/model-titles.csv. Only a title of ours the
           rules could not finish was put forward (scripts/law/serial_set_titles.py's "needs-reader"; a clerk's line or
           sentence fragment; one that ends mid-phrase; a bare subject with no kind of paper; a scan misreading such as
           "Committee on Indian Adairs"), and each was checked by a reader (a Claude subagent, Dec. 23, 2026) against
           the document's title page: the model's title goes in only where every name, committee, officer and kind of
           paper in it is on the page, spelled as the page prints it, and the reader kept ours whenever in doubt.
           scripts/law/serial_set_titles.py records writes those titles, with a note naming the listing's title.

Types keep the rule's labels. The records stay Unverified.

Usage:
  python3 scripts/law/serial_set_tags.py table --answers DIR [--pilot FILE]
  python3 scripts/law/serial_set_tags.py titles --checked DIR
  python3 scripts/law/serial_set_tags.py nations
  python3 scripts/law/serial_set_tags.py records
"""
from __future__ import annotations

import argparse
import collections
import csv
import json
import re
import sys
import unicodedata
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from nation_names import people_names  # noqa: E402
from serial_set_reading import SUBJECTS, TOPICS  # noqa: E402
from serial_set_titles import collection_records  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
TRIBES = ROOT / "content" / "tribes"
OUT = ROOT / "research" / "serial-set" / "tags.csv"
TITLES_OUT = ROOT / "research" / "serial-set" / "model-titles.csv"
MOST_PROFILES = 4
MOST_TOPICS = 5
# Names many of today's nations share: a document's "Chippewa" or "Apache" cannot say which of them it means.
GENERIC = {"chippewa", "ojibwa", "ojibway", "ojibwe", "apache", "sioux", "dakota", "lakota", "nakota", "paiute", "pah ute",
           "shoshone", "shoshonee", "potawatomi", "pottawatomie", "pottawatamie", "pottawattamie", "pueblo", "mission",
           "digger", "snake", "yuma", "california", "pima maricopa", "six", "new york", "christian", "five civilized", "chippewa cree"}
# A treaty party's spelling that is another nation's name today: the 1815 "Treaty with the Makah" is the Omaha's.
NOT_THIS_NATION = {("omaha-tribe-of-nebraska", "makah")}
# Words after a name that make it a place in a nation's official name: "Crow Creek", "Cheyenne River".
PLACE_WORDS = {"river", "creek", "lake", "mountain", "valley", "spring", "springs", "point", "island", "bay"}
STATES = ["alabama", "alaska", "arizona", "arkansas", "california", "colorado", "connecticut", "delaware", "florida",
          "georgia", "idaho", "illinois", "indiana", "iowa", "kansas", "kentucky", "louisiana", "maine", "maryland",
          "massachusetts", "michigan", "minnesota", "mississippi", "missouri", "montana", "nebraska", "nevada",
          "new hampshire", "new jersey", "new mexico", "new york", "north carolina", "north dakota", "ohio", "oklahoma",
          "oregon", "pennsylvania", "rhode island", "south carolina", "south dakota", "tennessee", "texas", "utah",
          "vermont", "virginia", "washington", "west virginia", "wisconsin", "wyoming"]
SET_ASIDE = {"the", "of", "and", "indian", "indians", "tribe", "tribes", "nation", "nations", "band", "bands", "people",
             "peoples", "inc", "confederated", "certain"}


def normal(name: str) -> str:
    """A name with case, accents, punctuation, plurals and the words in SET_ASIDE set aside."""
    text = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    words = []
    for word in re.sub(r"[^a-z0-9 ]+", " ", text).split():
        if word in SET_ASIDE:
            continue
        if len(word) > 4 and word.endswith("oes"):  # Navajoes, Arapahoes
            word = word[:-2]
        elif len(word) > 3 and word.endswith("s") and not word.endswith(("ss", "us", "ux")):  # Cherokees, Creeks; not Sioux
            word = word[:-1]
        words.append(word)
    return " ".join(words)


def without_state(name: str) -> str:
    for state in sorted(STATES, key=len, reverse=True):
        if name.endswith(" " + state):
            return name[: -len(state) - 1]
    return name


def profile_names() -> tuple[dict[str, set[str]], dict[str, set[str]], dict[str, str]]:
    """Each normalized name to the federally recognized nations whose profiles carry it as a name, the same for the
    parties of the treaties the profiles link, and each nation's official name, normalized and without a trailing
    state. A treaty's spelling can be another nation's name today (the 1815 "Treaty with the Makah" is the Omaha's),
    so a profile's own names come first."""
    found: dict[str, set[str]] = collections.defaultdict(set)
    by_treaty: dict[str, set[str]] = collections.defaultdict(set)
    officials: dict[str, str] = {}
    for path in sorted(TRIBES.glob("*/*.yaml")):
        profile = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        if not any(entry.get("type") == "federal" for entry in profile.get("recognition") or []):
            continue
        names = profile.get("names") or {}
        officials[profile["id"]] = without_state(normal(names.get("official") or ""))
        listed = [names.get("official")]
        for group in ("alternate", "former", "self_designation"):
            for entry in names.get(group) or []:
                listed.append(entry.get("name") if isinstance(entry, dict) else entry)
        for name in listed:
            if name and normal(name):
                found[normal(name)].add(profile["id"])
        for treaty in profile.get("treaties") or []:
            if treaty.get("signatory") and normal(treaty["signatory"]) and (profile["id"], normal(treaty["signatory"])) not in NOT_THIS_NATION:
                by_treaty[normal(treaty["signatory"])].add(profile["id"])
    return found, by_treaty, officials


def names_of_peoples() -> dict[str, set[str]]:
    """Each normalized name of a people, singular or plural, to the nations it links (nation_names.people_names)."""
    found: dict[str, list[set[str]]] = collections.defaultdict(list)
    for name, nations in people_names():
        for key in {normal(name), normal(name + "s")}:
            found[key].append(nations)
    return {key: set.union(*groups) for key, groups in found.items() if all(a & b for a in groups for b in groups)}


def nations_for(name: str, names: dict[str, set[str]], by_treaty: dict[str, set[str]], officials: dict[str, str]) -> list[str]:
    """The nations a document's name for a nation links by the nations' own records, or none (see the module's note)."""
    key = normal(name)
    if not key or key in GENERIC or key.split()[0] in GENERIC:
        return []
    fits = names.get(key) or by_treaty.get(key, set())
    if not fits and len(key) >= 5:
        holds = re.compile(r"(^| )" + re.escape(key) + r"(?! (?:" + "|".join(PLACE_WORDS) + r")\b)( |$)")
        fits = {nation for nation, official in officials.items() if holds.search(official)}
        if len(fits) > 1:
            return []
    return sorted(fits) if 0 < len(fits) <= MOST_PROFILES else []


# Documents whose "Warm Springs" are the Apache of New Mexico, not the Confederated Tribes of the Warm Springs Reservation.
NOT_IN_DOCUMENT = {
    "serial-set-02030-00-00-053-0173-0000": "warm spring",
    "serial-set-02449-00-00-008-0117-0000": "warm spring",
    "serial-set-02743-00-00-027-0132-0000": "warm spring",
}


def document_nations(key: str, listed: list[str], records: tuple[dict, dict, dict], peoples: dict[str, set[str]],
                     linked: list[str] | None = None) -> tuple[list[str], int]:
    """The nations a document's list of names links, added to those it has, and how many of the names link one."""
    found = list(linked or [])
    unlinked = []
    for name in listed:
        fits = nations_for(name, *records)
        found += fits
        if not fits:
            unlinked.append(name)
    links = len(listed) - len(unlinked)
    for name in unlinked:
        word = normal(name)
        fits = peoples.get(word, set())
        if not 0 < len(fits) <= MOST_PROFILES or word in GENERIC or word.split()[0] in GENERIC or NOT_IN_DOCUMENT.get(key) == word:
            continue
        links += 1
        if not fits & set(found):
            found += sorted(fits)
    return list(dict.fromkeys(found)), links


def joined(answers: list[dict]) -> dict:
    """One answer for a document read in pieces: every subject, the topics most pieces found, the names in order."""
    if len(answers) == 1:
        return answers[0]
    topic_counts = collections.Counter(topic for answer in answers for topic in dict.fromkeys(answer.get("topics") or []))
    first_seen = {topic: n for n, topic in enumerate(dict.fromkeys(t for a in answers for t in a.get("topics") or []))}
    result = {"subjects": list(dict.fromkeys(s for a in answers for s in a.get("subjects") or [])),
              "topics": sorted(topic_counts, key=lambda topic: (-topic_counts[topic], first_seen[topic]))[:MOST_TOPICS]}
    for field in ("nations", "people", "places"):
        counts = collections.Counter(name for answer in answers for name in dict.fromkeys(answer.get(field) or []))
        result[field] = [name for name, _ in counts.most_common(10)]
    return result


def table(args: argparse.Namespace) -> None:
    answers: dict[str, tuple[str, list[dict]]] = {}
    for path in sorted(Path(args.answers).glob("part-*.jsonl")):
        for line in path.read_text(encoding="utf-8").splitlines():
            record = json.loads(line)
            answers[record["key"]] = (record["model"], [piece["answer"] for piece in record["answers"]])
    if args.pilot:
        for key, record in json.loads(Path(args.pilot).read_text(encoding="utf-8")).items():
            answers.setdefault(key, (record["model"], [piece["answer"] for piece in record["answers"]]))
    profiles, peoples = profile_names(), names_of_peoples()
    keys = {record["key"] for _, record in collection_records()}
    rows, skipped, linked = [], collections.Counter(), collections.Counter()
    for key, (model, pieces) in sorted(answers.items()):
        if key not in keys:
            skipped["not in the collection"] += 1
            continue
        if not all(pieces):  # a piece the model could not answer: the document was not read whole, so it waits
            skipped["a piece unanswered"] += 1
            continue
        answer = joined(pieces)
        subjects = [s for s in answer.get("subjects") or [] if s in SUBJECTS]
        topics = [t for t in answer.get("topics") or [] if t in TOPICS]
        listed = answer.get("nations") or []
        tribes, links = document_nations(key, listed, profiles, peoples)
        linked["linked"] += links
        linked["not linked"] += len(listed) - links
        rows.append([key, ";".join(subjects), ";".join(topics), ";".join(listed), ";".join(tribes),
                     ";".join(answer.get("people") or []), ";".join(answer.get("places") or []), model])
    with OUT.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["key", "subjects", "topics", "nations", "tribes", "people", "places", "model"])
        writer.writerows(rows)
    print(f"{len(rows)} documents; skipped {dict(skipped)}; nation names {dict(linked)}", file=sys.stderr)


def nations(args: argparse.Namespace) -> None:
    """Link the names the table already holds again, after nations' names were added. A link is only added: one the
    table has stays, so a corrected name is corrected in the table by hand."""
    profiles, peoples = profile_names(), names_of_peoples()
    with OUT.open(encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    gained = first = 0
    for row in rows:
        before = [nation for nation in row["tribes"].split(";") if nation]
        after, _ = document_nations(row["key"], [name for name in row["nations"].split(";") if name], profiles, peoples, before)
        gained += after != before
        first += bool(after and not before)
        row["tribes"] = ";".join(after)
    with OUT.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(f"{gained} documents gained a nation, {first} of them their first", file=sys.stderr)


# Records whose scan, read by the checker, is a different paper from the one their listing names: the scan's title is
# not put on them until someone settles which is right.
LISTING_AND_SCAN_DIFFER = {
    "serial-set-oklahoma-1254", "serial-set-oklahoma-1292", "serial-set-oklahoma-1443", "serial-set-oklahoma-2232",
    "serial-set-oklahoma-8525", "serial-set-oklahoma-8575",
}


def titles(args: argparse.Namespace) -> None:
    """Keep the model's title where its reader answered "new", with two rules the readers did not all apply alike: a
    resolution one member only submitted is not "of the Senate" or "of the House", and a hedged kind ("Memorial or
    petition") is no kind. A later batch file overrides an earlier one for the same document (the second round)."""
    folder = Path(args.checked)
    lines, verdicts = {}, {}
    for path in sorted(folder.glob("batch-*.jsonl")):
        for line in path.read_text(encoding="utf-8").splitlines():
            item = json.loads(line)
            lines[item["key"]] = item
    for path in sorted(folder.glob("verdict-*.json")):
        for verdict in json.loads(path.read_text(encoding="utf-8")):
            verdicts[verdict["key"]] = verdict
    missing = sorted(set(lines) - set(verdicts))
    if missing:
        sys.exit(f"{len(missing)} titles have no verdict, such as {missing[:3]}")
    rows = []
    for key, item in sorted(lines.items()):
        title = item["proposed_title"]
        if verdicts[key]["verdict"] != "new" or key in LISTING_AND_SCAN_DIFFER:
            continue
        if re.search(r"Resolution of the (Senate|House)", title) and not re.search(
                r"Resolved by the (Senate|House)|agreed to|adopted", item["document_start"], flags=re.I):
            continue
        if re.search(r"\bor (petition|resolution)\b", title, flags=re.I):
            continue
        rows.append([key, title, item["current_title"], ";".join(item["why_proposed"]), verdicts[key]["reason"]])
    with TITLES_OUT.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["key", "title", "replaces", "why", "checked"])
        writer.writerows(rows)
    print(f"{len(rows)} of {len(lines)} titles replace ours", file=sys.stderr)


def records(args: argparse.Namespace) -> None:
    with OUT.open(encoding="utf-8") as handle:
        table_rows = {row["key"]: row for row in csv.DictReader(handle)}
    changed = 0
    for path, record in collection_records():
        row = table_rows.get(record["key"])
        if not row:
            continue
        before = yaml.safe_dump(record, sort_keys=False, allow_unicode=True, width=float("inf"))
        if row["subjects"]:
            record["subjects"] = list(dict.fromkeys((record.get("subjects") or []) + row["subjects"].split(";")))
        if row["topics"]:
            record["topics"] = list(dict.fromkeys((record.get("topics") or []) + row["topics"].split(";")))
        if row["tribes"]:
            record["tribes"] = list(dict.fromkeys((record.get("tribes") or []) + row["tribes"].split(";")))
        after = yaml.safe_dump(record, sort_keys=False, allow_unicode=True, width=float("inf"))
        if after != before:
            path.write_text(after, encoding="utf-8")
            changed += 1
    print(f"{changed} records changed", file=sys.stderr)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    steps = parser.add_subparsers(dest="step", required=True)
    step = steps.add_parser("table")
    step.add_argument("--answers", required=True, help="the folder of part-*.jsonl answers")
    step.add_argument("--pilot", help="the pilot's answers, one JSON object keyed by document")
    step.set_defaults(run=table)
    step = steps.add_parser("titles")
    step.add_argument("--checked", required=True, help="the folder of batch-*.jsonl lines and the readers' verdict-*.json")
    step.set_defaults(run=titles)
    steps.add_parser("nations").set_defaults(run=nations)
    steps.add_parser("records").set_defaults(run=records)
    args = parser.parse_args()
    args.run(args)


if __name__ == "__main__":
    main()
