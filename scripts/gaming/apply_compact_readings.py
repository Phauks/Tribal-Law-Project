#!/usr/bin/env python3
"""Correct the gaming compact records from the documents themselves.

    python3 scripts/gaming/apply_compact_readings.py [--skip KEYS.txt]

The Office of Indian Gaming list gives each document a nation's name, the word
"Compact" and a date that is usually the Federal Register's. The files in
research/gaming/compact-readings/ hold what the documents say: their printed
titles, what they do, and the date the Interior Department acted. This script
carries that into three places:

  content/sources/c/compact-*.yaml     title, what the Department did, notes
  content/documents/*/*-compact.yaml   event, status, approval and its date
  content/tribes/*/*.yaml              status and approval date of each compact

and brings research/gaming/compact-history-versions into step. It can run any
number of times. Run it again after build_documents.py or build_histories.py.
DECISIONS below are the cases a person or a lead reviewer settled one by one,
each with its reason.
"""
import argparse
import collections
import datetime
import json
import pathlib
import re
import sys
import urllib.parse

import yaml

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts" / "gaming"), str(ROOT / "scripts")]
from record_facts import clause_change_gaps, key_date  # noqa: E402

READINGS = ROOT / "research" / "gaming" / "compact-readings"
SOURCES = ROOT / "content" / "sources"
FULL_TEXTS = {"original", "replacement", "restatement", "revision"}
CHANGES = {"amendment", "extension", "renewal"}
MONTHS = ("Jan.", "Feb.", "Mar.", "Apr.", "May", "June", "July", "Aug.", "Sept.", "Oct.", "Nov.", "Dec.")
COUNT_NOUNS = {"original": ("original", "originals"), "replacement": ("replacement", "replacements"),
               "amendment": ("amendment", "amendments"), "extension": ("extension", "extensions"),
               "disapproval": ("disapproved compact", "disapproved compacts"),
               "restatement": ("restatement", "restatements"), "other": ("other document", "other documents")}
DUPLICATE_READER = "read whole by an AI reader; no person has checked it yet"

BLACKJACK = "The Office of Indian Gaming lists this under the same title as the nation's other compact with the State; the document itself is the {} compact."
STITT = ("The Governor of Oklahoma signed this compact in 2020. The Oklahoma Supreme Court held it invalid under "
         "Oklahoma law in Treat v. Stitt, {} (source {}). Whether anything in it still has effect under federal law "
         "is not settled in the sources found.")

# Key ending -> what was settled. Each entry says what the document or a notice shows.
DECISIONS = {
    # Files that turn out to be something else than the list says.
    "wa-nisqually-indian-tribe-1998-03-30": {
        "event": "original", "note": "The document is the nation's whole compact of 1995; the list calls it an amendment."},
    "ok-united-keetoowah-band-of-cherokee-indians-in-oklahoma-2020-06-17": {
        "event": "original", "action": "deemed-approved", "status": "in-effect",
        "note": "The document is the State's model compact with an extension of its term; the Federal Register notice announces both as taking effect."},
    "nm-pueblo-of-tesuque-2001-12-14": {
        "approved": "2001-11-30", "action": "approved",
        "note": "The file the list gives for this row is a copy of the compact sent to the Department in 2015, not the 2001 compact. The approval date is from the Department's letter on the San Felipe and Tesuque compacts, in the San Felipe file (source compact-nm-pueblo-of-san-felipe-2001-12-14)."},
    "ca-middletown-rancheria-of-pomo-indians-of-california-2022-06-30": {
        "source": "federal-register-2022-14054", "locator": "87 Fed. Reg. 39115 (June 30, 2022)", "published": "2022-06-30",
        "citation": "87 FR 39115", "label": "2022 extension", "status": "expired", "ended": "2023-06-30",
        "note": "The file the list gives for this row is the 2023 extension; the 2022 extension, which ran to June 30, 2023, is described there and in the Federal Register notice."},
    "ca-middletown-rancheria-of-pomo-indians-of-california-2023-06-30": {
        "status": "unknown",
        "note": "The extension runs to Dec. 31, 2024. The list, as of Nov. 21, 2026, has no later document, so whether the compact is still in effect is not known."},
    "ca-middletown-rancheria-of-pomo-indians-of-california-2000-05-16": {
        "status": "unknown",
        "note": "The last extension on the list ran to Dec. 31, 2024; whether the compact is still in effect is not known."},
    # Letters filed as amendments.
    "la-chitimacha-tribe-of-louisiana-2025-03-20": {"event": "other"},
    "la-coushatta-tribe-of-louisiana-2001-02-12": {"event": "other"},
    "nm-pueblo-of-sandia-1997-08-29": {"event": "other"},
    "nm-pueblo-of-nambe-1997-11-05": {"event": "other"},
    "wi-oneida-nation-2025-06-30-2": {"event": "other"},
    # An extension of another agreement, and an amendment that is not one.
    "sd-oglala-sioux-tribe-2016-04-22": {"event": "amendment"},
    # Federal Register notices that are about another compact.
    "sd-standing-rock-sioux-tribe-of-north-and-south-dakota-2019-10-15": {
        "source": "federal-register-2019-22452", "locator": "84 Fed. Reg. 55171 (Oct. 15, 2019)", "published": "2019-10-15",
        "citation": "84 FR 55171", "action": "not-required"},
    "wa-upper-skagit-indian-tribe-1995-04-20": {
        "source": None, "citation": None,
        "note": "The notice the list links, 60 Fed. Reg. 19822 (Apr. 20, 1995), is about the Chehalis amendment."},
    # What the Department did, where the letter and the notice need reading together.
    "nv-pyramid-lake-paiute-tribe-of-the-pyramid-lake-reservation-2012-05-23": {
        "action": "approved", "note": "The Federal Register notice says the Department approved this extension."},
    "nv-washoe-tribe-of-nevada-and-california-2004-07-16": {
        "note": "Interior's letter says the compact was considered approved on May 6, 2004, because the Department did not act within 45 days."},
    "nv-reno-sparks-indian-colony-1996-02-06": {
        "note": "Interior's letter says the 45 days ran out on Jan. 10, 1996."},
    "ca-federated-indians-of-graton-rancheria-2012-07-12": {
        "note": "The Department's signature on the compact is dated July 6, 2012, but its letter of July 13, 2012, says it took no action within 45 days."},
    "ok-cherokee-nation-2010-10-05": {
        "note": "Page 20 of the file, signed July 29, 2010, says another compact dated May 6, 2010, was approved by operation of law."},
    "la-chitimacha-tribe-of-louisiana-2000-09-11": {"note": "Interior's letter approves the compact except section 12(C)."},
    "ok-comanche-nation-2005-01-27": {"status": "in-effect", "note": "Interior's letter approves the compact except part 15(D)."},
    "ok-kialegee-tribal-town-2011-07-19": {"status": "in-effect", "note": "Interior's letter approves the compact except part 15(D)."},
    "ok-quapaw-nation-2005-02-08": {"note": "Interior's letter approves the compact except part 15(D)."},
    "ok-shawnee-tribe-2018-06-08": {"note": "Interior's letter approves the compact except part 15(D)."},
    "nm-pueblo-of-taos-2001-12-20": {"note": "The Department signed the compact on Dec. 7, 2001; its letter is dated Dec. 11."},
    "wa-swinomish-indian-tribal-community-2024-08-22": {"approved": "2024-05-12"},
    "wi-forest-county-potawatomi-community-2003-09-08": {"approved": None},
    "wa-cowlitz-indian-tribe-2021-01-12": {
        "approved": None,
        "note": "Interior's letter approving it is dated Jan. 14, 2021, two days after the Federal Register notice of the approval."},
    # Four compacts of 2020 that a state court held invalid, and those they were said to replace.
    "ok-comanche-nation-2020-06-29": {"status": "unknown", "replaces_nothing": True, "note": STITT.format("2020 OK 64", "treat-v-stitt-2020")},
    "ok-otoe-missouria-tribe-of-indians-2020-06-29": {"status": "unknown", "replaces_nothing": True, "note": STITT.format("2020 OK 64", "treat-v-stitt-2020")},
    "ok-kialegee-tribal-town-2020-09-08": {"status": "unknown", "replaces_nothing": True, "note": STITT.format("2021 OK 3", "treat-v-stitt-2021")},
    "ok-united-keetoowah-band-of-cherokee-indians-in-oklahoma-2020-09-08": {
        "event": "replacement", "status": "unknown", "replaces_nothing": True, "note": STITT.format("2021 OK 3", "treat-v-stitt-2021")},
    "ok-comanche-nation-2018-09-18": {"status": "in-effect"},
    "ok-otoe-missouria-tribe-of-indians-2005-06-23": {"status": "in-effect"},
    "ok-otoe-missouria-tribe-of-indians-2018-08-27": {"status": "in-effect"},
}
# New Mexico signature pages of 2001 carry a later stamp than the letter that approves them.
for pueblo in ("ohkay-owingeh", "pueblo-of-acoma", "pueblo-of-isleta", "pueblo-of-laguna", "pueblo-of-sandia",
               "pueblo-of-santa-ana", "pueblo-of-santa-clara"):
    DECISIONS[f"nm-{pueblo}-2001-12-14"] = {
        "note": "Interior's letter approving the compact is dated Nov. 21, 2001; the Department's signature page is stamped Nov. 30, 2001."}

# Oklahoma model compacts that Interior's letters of 2004 to 2006 approve "with the exception of Part 15D."
for name in (
        "absentee-shawnee-tribe-of-indians-of-okl-2005", "apache-tribe-of-oklahoma-2005",
        "caddo-nation-of-oklahoma-2006", "cherokee-nation-2005", "cheyenne-and-arapaho-tribes-oklahoma-2005",
        "fort-sill-chiricahua-warm-springs-apache-2007", "kiowa-tribe-2006", "miami-tribe-of-oklahoma-2005",
        "pawnee-nation-of-oklahoma-2005", "the-chickasaw-nation-2005", "the-muscogee-nation-2005",
        "the-osage-nation-2005", "the-seminole-nation-of-oklahoma-2005"):
    DECISIONS[f"ok-{name}"] = {"note": "Interior's letter approves the compact except part 15(D)."}

# Documents filed with the wrong one of a nation's two Minnesota compacts.
LOWER, FOND, SHAKOPEE = ("lower-sioux-indian-community-in-the-state-of-minnesota", "fond-du-lac-band",
                         "shakopee-mdewakanton-sioux-community-of-minnesota")
MOVES = {f"mn-{LOWER}-2023-10-04-{number}": (LOWER, "video-games-of-chance") for number in range(3, 10)}
MOVES[f"mn-{FOND}-1991-10-03"] = (FOND, "blackjack")
MOVES[f"mn-{SHAKOPEE}-1991-10-03"] = (SHAKOPEE, "blackjack")
for name in (FOND, SHAKOPEE):
    DECISIONS[f"mn-{name}-1991-10-03"] = {"event": "original", "note": BLACKJACK.format("blackjack")}

# Extensions whose printed end date has passed and that a later extension followed.
ENDED = {
    "sd-yankton-sioux-tribe-of-south-dakota": {
        "2013-09-05": "2013-10-31", "2013-12-26": "2014-04-29", "2014-05-16": "2014-10-25", "2014-11-14": "2015-04-23",
        "2015-06-04": "2015-10-20", "2015-11-24": "2016-04-19"},
    "nv-pyramid-lake-paiute-tribe-of-the-pyramid-lake-reservation": {
        "2012-05-23": "2013-02-23", "2013-03-21": "2015-02-23", "2015-10-23": "2017-02-23", "2019-08-20": "2021-02-23",
        "2021-07-28": "2023-02-23", "2023-04-10": "2025-02-23"},
    "ca-picayune-rancheria-of-chukchansi-indians-of-california": {
        "2022-06-30": "2023-12-31", "2023-12-15": "2024-12-31", "2025-02-20": "2025-12-31"},
}
for name, ends in ENDED.items():
    for listed, end in ends.items():
        DECISIONS.setdefault(f"{name}-{listed}", {}).update(status="expired", ended=end)

ACTIONS = {"approved": "approved", "deemed-approved": "deemed-approved", "disapproved": "disapproved",
           "no-approval-needed": "not-required"}
LETTER_KINDS = {"disapproval-letter", "approval-letter-only"}


def readable(date):
    parts = [int(part) for part in str(date).split("-")]
    if len(parts) == 1:
        return str(parts[0])
    if len(parts) == 2:
        return f"{MONTHS[parts[1] - 1]} {parts[0]}"
    return f"{MONTHS[parts[1] - 1]} {parts[2]}, {parts[0]}"


def valid_date(value):
    if not re.fullmatch(r"\d{4}(-\d{2}(-\d{2})?)?", str(value or "")):
        return False
    try:
        datetime.date.fromisoformat((str(value) + "-01-01")[:10])
    except ValueError:
        return False
    return True


def decision(key):
    return DECISIONS.get(key.removeprefix("compact-"), {})


def settled(key, reading, listed_action, listed):
    """What the Interior Department did with a document and when: action, date, and the sentence that says so."""
    choice = decision(key)
    action = ACTIONS.get(reading.get("action"))
    date = reading.get("action_date") or reading.get("approved")
    letter = reading.get("letter") if isinstance(reading.get("letter"), str) else None
    if not action:
        if reading.get("what") == "extension" and reading.get("notice_says_no_approval_needed"):
            action = "not-required"
        elif reading.get("notice") == "taking effect":
            action = "deemed-approved"
        else:
            action = listed_action
    if choice.get("action"):
        action = choice["action"]
    if "approved" in choice:
        date = choice["approved"]
    date = date if valid_date(date) else None
    acted = date
    if action == "deemed-approved" and reading.get("what") and "approved" not in choice:
        # A letter saying no action was taken, or a stamp put on later, is not the day the compact came to be approved.
        if reading.get("letter") is True or (date and listed and date > listed):
            letter, date = date, None
    if action in ("disapproved", "not-required"):
        date = None
    if action == "approved":
        said = f"The Interior Department approved it on {readable(date)}." if date and len(date) == 10 else (
            f"The Interior Department approved it in {readable(date)}; the day is not readable in the document." if date else
            "The document does not show the day the Interior Department approved it.")
    elif action == "deemed-approved":
        said = "The Interior Department did not act within 45 days, so it is considered approved (25 U.S.C. § 2710(d)(8)(C))"
        said += f", as of {readable(date)}." if date else "."
        if letter and letter != date and valid_date(letter):
            said += f" Its letter saying so is dated {readable(letter)}."
    elif action == "disapproved":
        said = "The Interior Department disapproved it" + (f" by a letter dated {readable(acted)}." if acted else ".")
    elif action == "not-required":
        said = "It only extends the term of a compact, which needs no approval by the Interior Department (25 C.F.R. § 293.5)."
    else:
        said = None
    return action, date, acted, said


def dump_field(name, value, indent=0, width=110):
    text = yaml.safe_dump({name: value}, sort_keys=False, allow_unicode=True, width=width - indent)
    return "".join(" " * indent + line if line.strip() else line for line in text.splitlines(keepends=True))


def set_field(text, name, value, indent=0, after=None):
    """Replace one field of a YAML mapping at the given indent, or add it; every other line stays as it is."""
    pad = " " * indent
    pattern = re.compile(rf"^{pad}{re.escape(name)}:.*\n(?:(?:{pad} +.*|{pad}- .*|\s*)\n)*", re.M)
    block = dump_field(name, value, indent)
    if pattern.search(text):
        return pattern.sub(lambda _: block, text, count=1)
    if after:
        found = re.compile(rf"^{pad}{re.escape(after)}:.*\n(?:(?:{pad} +.*|{pad}- .*)\n)*", re.M).search(text)
        return text[:found.end()] + block + text[found.end():]
    return text.rstrip("\n") + "\n" + block


RIGHTS = {
    "approved": "after the Secretary of the Interior's approval under the Indian Gaming Regulatory Act (25 U.S.C. § 2710(d))",
    "deemed-approved": "after it came to be considered approved under the Indian Gaming Regulatory Act because the Secretary of the Interior did not act within 45 days (25 U.S.C. § 2710(d)(8)(C))",
    "disapproved": "with the Secretary of the Interior's decision disapproving it under the Indian Gaming Regulatory Act (25 U.S.C. § 2710(d)(8)(B))",
    "not-required": "after notice in the Federal Register; an extension of a compact's term alone needs no approval by the Secretary of the Interior (25 C.F.R. § 293.5)",
}
KIND_WORDS = {"amendment": "An amendment to a tribal-state gaming compact", "extension": "An extension of a tribal-state gaming compact",
              "disapproval-letter": "A letter of the Interior Department on a tribal-state gaming compact",
              "approval-letter-only": "A letter of the Interior Department on a tribal-state gaming compact"}


def correct_source(key, reading, action, acted, said, whole, choice, moved_to):
    path = SOURCES / key[0] / f"{key}.yaml"
    before = text = path.read_text(encoding="utf-8")
    record = yaml.safe_load(text)
    citation = record["citation"]
    if whole:
        text = set_field(text, "title", reading["title"], indent=2)
        if reading["what"] == "disapproval-letter":
            text = set_field(text, "author", [{"literal": "United States Department of the Interior"}], indent=2)
            if acted and len(acted) == 10:
                text = set_field(text, "issued", {"date-parts": [[int(part) for part in acted.split("-")]]}, indent=2)
    if "tribal-state gaming compact" in record["rights"].get("basis_note", "").lower() and action in RIGHTS:
        kind = KIND_WORDS.get(reading.get("what"), "A tribal-state gaming compact")
        note = record["rights"]["basis_note"]
        tail = note[note.index("Served on the same terms"):] if "Served on the same terms" in note else ""
        text = set_field(text, "basis_note", f"{kind}, as the Bureau of Indian Affairs publishes it {RIGHTS[action]}. {tail}".strip(), indent=2)
    notes = record.get("notes") or ""
    base = notes.split(" What the document shows: ")[0]
    shown = said or ""
    if whole:
        shown += f" The title is the document's own. It was {DUPLICATE_READER}."
    if choice.get("note"):
        shown += " " + choice["note"]
    if shown.strip():
        text = set_field(text, "notes", f"{base} What the document shows: {shown.strip()}")
    if moved_to and record["document_version"]["document"] != moved_to:
        text = text.replace(f"  document: {record['document_version']['document']}\n", f"  document: {moved_to}\n", 1)
    after = yaml.safe_load(text)
    for field in set(record) | set(after):
        if field not in ("citation", "rights", "notes", "document_version"):
            assert record.get(field) == after.get(field), (key, field)
    assert {k: v for k, v in after["citation"].items() if k not in ("title", "author", "issued")} == {
        k: v for k, v in citation.items() if k not in ("title", "author", "issued")}, key
    if text != before:
        path.write_text(text, encoding="utf-8")
    return text != before


ORDINALS = ("First", "Second", "Third", "Fourth", "Fifth", "Sixth", "Seventh", "Eighth", "Ninth", "Tenth", "Eleventh", "Twelfth")


def label(version, reading):
    year = version["dates"]["listed"][:4]
    event, number = version["event"], str(reading.get("number") or "").strip()
    if event == "restatement":
        return f"{year} amended and restated compact"
    if event in ("original", "replacement"):
        return f"{year} compact"
    if event == "other":
        return f"{year} letter" if reading.get("what") in LETTER_KINDS or reading.get("title", "").startswith("Letter") else version["label"]
    if event not in ("amendment", "extension"):
        return version["label"]
    if number in ("1", "2", "3", "One (1)", "Three"):
        number = {"1": "First", "2": "Second", "3": "Third", "One (1)": "First", "Three": "Third"}[number]
    if number in ORDINALS:
        return f"{number} {event} ({year})"
    if re.fullmatch(r"[IVX]+", number):
        return f"{event.capitalize()} {number} ({year})"
    return f"{year} {event}" if version["label"].endswith(("amendment", "extension")) else version["label"]


EVENTS = {"extension": "extension", "amended-and-restated-compact": "restatement"}


def correct_event(version, reading, choice):
    event = version["event"]
    if choice.get("event"):
        return choice["event"]
    if event in ("amendment", "extension"):
        if reading.get("what") in EVENTS:
            return EVENTS[reading["what"]]
        if reading.get("what") == "compact" and reading.get("action") != "disapproved":
            return "replacement"
    return event


def relink(versions):
    """What each version amends or takes the place of, from the order and kind of the versions."""
    base, live = None, []
    for version in versions:
        version.pop("amends", None)
        version.pop("supersedes", None)
        if version["event"] in FULL_TEXTS:
            if live:
                version["supersedes"] = [item["id"] for item in live]
            for item in live:
                if item["status"] == "in-effect":
                    item["status"] = "superseded"
            base, live = version, [version]
        elif version["event"] in CHANGES:
            if base:
                version["amends"] = [base["id"]]
            live.append(version)
        elif version["event"] == "other" and base:
            live.append(version)  # a letter about the compact goes out of date with it


def add_missing_changes(versions):
    """Say `not-compared` for each clause topic that a version's new links leave with no comparison."""
    by_id = {version["id"]: version for version in versions}
    for version in versions:
        earlier = [*version.get("amends", []), *version.get("supersedes", [])]
        for topic in clause_change_gaps(version, by_id):
            holding = [name for name in earlier if any(
                clause.get("topic") == topic for clause in by_id.get(name, {}).get("clauses") or [])]
            version.setdefault("changes", []).append({"topic": topic, "compared_with": (holding or earlier)[-1],
                                                      "change": "not-compared", "verification": "inferred"})


ORDER = ("id", "label", "event", "status", "amends", "supersedes", "dates", "approval")
DATE_ORDER = ("proposed", "adopted", "signed", "approved", "listed", "published", "effective", "ended")


def ordered(version):
    dates = version["dates"]
    version["dates"] = {name: dates[name] for name in sorted(dates, key=lambda n: DATE_ORDER.index(n) if n in DATE_ORDER else 9)}
    return {**{name: version[name] for name in ORDER if name in version},
            **{name: value for name, value in version.items() if name not in ORDER}}


def count_words(counts):
    parts = [f"{n} {COUNT_NOUNS[event][0 if n == 1 else 1]}" for event, n in counts.items()]
    return parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]


def histories():
    found = {}
    for path in sorted((ROOT / "content" / "documents").glob("*/*-compact.yaml")):
        text = path.read_text(encoding="utf-8")
        found[path] = (text, yaml.safe_load(text))
    return found


def correct_version(version, reading, whole):
    key = version["source"]
    choice = decision(key)
    listed_action = (version.get("approval") or {}).get("action")
    action, date, acted, said = settled(key, reading, listed_action, version["dates"].get("listed"))
    approval, dates = version.setdefault("approval", {"authority": "secretary-of-the-interior"}), version["dates"]
    if action:
        approval["action"] = action
    dates.pop("approved", None)
    if date:
        dates["approved"] = date
    if action == "disapproved":
        # The Department publishes no notice of a disapproval; the notices matched to these rows announce other compacts.
        approval.update(source=key)
        approval.pop("locator", None)
        if acted:
            approval["locator"] = f"Interior's letter of {readable(acted)}"
        dates.pop("published", None)
    if "source" in choice:
        for name in ("source", "locator"):
            approval.pop(name, None)
        dates.pop("published", None)
        if choice["source"]:
            approval.update(source=choice["source"], locator=choice["locator"])
            dates["published"] = choice["published"]
    if choice.get("ended"):
        dates["ended"] = choice["ended"]
    if whole:
        version["verification"] = "read-in-full"
    version["event"] = correct_event(version, reading, choice)
    if whole or version["event"] == "original":
        version["label"] = choice.get("label") or (label(version, reading) if whole else version["label"])
    note = version.get("note") or ""
    if choice.get("note") and choice["note"] not in note:
        version["note"] = f"{note} {choice['note']}".strip()
    return action, date, acted, said


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--skip", type=pathlib.Path, help="a file of source keys to leave alone, one on a line")
    arguments = parser.parse_args()
    skip = set(arguments.skip.read_text(encoding="utf-8").split()) if arguments.skip else set()
    whole = {row["key"]: row for row in json.loads((READINGS / "amendments-extensions-and-letters.json").read_text(encoding="utf-8"))}
    dates = {row["key"]: row for row in json.loads((READINGS / "approval-dates.json").read_text(encoding="utf-8"))}
    unknown = [name for name in list(DECISIONS) + list(MOVES) if f"compact-{name}" not in whole and f"compact-{name}" not in dates]
    assert not unknown, unknown

    found = histories()
    by_id = {record["id"]: (path, record) for path, (text, record) in found.items()}
    touched, home, results = set(), {}, {}
    for path, (text, record) in found.items():
        for version in list(record["versions"]):
            key = version["source"]
            place = MOVES.get(key.removeprefix("compact-"))
            if place and f"-{place[1]}-compact" not in record["id"]:
                target = by_id[f"{place[0]}-minnesota-{place[1]}-compact"][1]
                record["versions"].remove(version)
                version.pop("changes", None)
                target["versions"].append(version)
                target["versions"].sort(key=lambda item: item["dates"]["listed"])
                touched |= {record["id"], target["id"]}
                home[key] = target["id"]
    for path, (text, record) in found.items():
        shape = [(v["id"], v["event"]) for v in record["versions"]]
        for version in record["versions"]:
            key = version["source"]
            reading = whole.get(key) or dates.get(key)
            if not reading or not version["dates"].get("listed"):  # the Ak-Chin history was recorded by hand from the texts
                continue
            results[key] = correct_version(version, reading, key in whole) + (version, record["id"])
        if [(v["id"], v["event"]) for v in record["versions"]] != shape or record["id"] in touched or any(
                "status" in decision(v["source"]) for v in record["versions"]):
            relinked = record["id"] in touched or [(v["id"], v["event"]) for v in record["versions"]] != shape
            if relinked:
                if record["id"] in touched:
                    for version in record["versions"]:
                        version["status"] = "in-effect" if version["status"] == "superseded" else version["status"]
                relink(record["versions"])
            for version in record["versions"]:
                choice = decision(version["source"])
                if choice.get("status"):
                    version["status"] = choice["status"]
                if choice.get("replaces_nothing"):
                    version.pop("supersedes", None)
        ids = {version["id"] for version in record["versions"]}
        for version in record["versions"]:
            if version.get("changes"):
                version["changes"] = [change for change in version["changes"] if change.get("compared_with") in ids]
                if not version["changes"]:
                    version.pop("changes")
        if all(key_date(version) for version in record["versions"]):
            record["versions"].sort(key=key_date)
        add_missing_changes(record["versions"])
        words = count_words(collections.Counter(version["event"] for version in record["versions"]))
        record["summary"] = re.sub(r"(as of [^:]+: ).*?(\. The order, the kind)", lambda m: m[1] + words + m[2], record["summary"], count=1)
        record["versions"] = [ordered(version) for version in record["versions"]]
        if yaml.safe_load(text) != record or [list(v) for v in yaml.safe_load(text)["versions"]] != [list(v) for v in record["versions"]]:
            path.write_text(yaml.safe_dump(record, sort_keys=False, allow_unicode=True, width=110), encoding="utf-8")

    changed = sum(correct_source(key, whole.get(key) or dates.get(key), action, acted, said, key in whole, decision(key), home.get(key))
                  for key, (action, date, acted, said, version, document) in results.items() if key not in skip)
    facts = correct_profiles(results)
    correct_table(found)
    print(f"{len(results)} versions, {changed} source records, {facts} profile facts")


LIST_STATUS = {"approved": "approved", "deemed-approved": "deemed-approved", "disapproved": "disapproved"}
SAID = " Approval date read in the document"


def file_links():
    links = {}
    for path in [*SOURCES.glob("c/compact-*.yaml"), *SOURCES.glob("*/*-gaming-compact-*.yaml")]:
        record = yaml.safe_load(path.read_text(encoding="utf-8"))
        link = record.get("original_link") or record["citation"].get("URL")
        if link:
            links[urllib.parse.unquote(link).lower()] = record["key"]
    return links


def correct_profiles(results):
    links, count = file_links(), 0
    for path in sorted((ROOT / "content" / "tribes").glob("*/*.yaml")):
        text = path.read_text(encoding="utf-8")
        if not re.search(r"^  compacts:", text, re.M):
            continue
        record = yaml.safe_load(text)
        head, tail = re.split(r"(?<=\n)(?=  compacts:\n)", text, maxsplit=1)
        end = re.search(r"\n(?=  [a-z_]|[a-z_])", tail[13:])
        block, rest = (tail[:13 + end.end()], tail[13 + end.end():]) if end else (tail, "")
        items = re.split(r"(?m)^(?=  - )", block)
        assert len(items) - 1 == len(record["gaming"]["compacts"]), path
        for number, fact in enumerate(record["gaming"]["compacts"], 1):
            link = re.search(r"Document:\s+(\S+?)\.?(\s|$)", fact.get("note") or "")
            key = links.get(urllib.parse.unquote(link[1]).lower()) if link else fact["source"]
            if key not in results or fact["status"] == "secretarial-procedures":
                continue
            action, date, acted, said, version, document = results[key]
            status = LIST_STATUS.get(action) or ("in-effect" if version["status"] == "in-effect" else "expired")
            new = {**fact, "status": status}
            new.pop("approved", None)
            if date:
                new["approved"] = date
            choice = decision(key)
            if "citation" in choice or action == "disapproved":
                new.pop("federal_register_citation", None)
                if choice.get("citation"):
                    new["federal_register_citation"] = choice["citation"]
            if fact["source"] != key:
                base = (fact.get("note") or "").split(SAID)[0].split(" What the document shows:")[0]
                new["note"] = f"{base} What the document shows: {said} (source {key})" if said else base
            if "document_version" in fact and document != fact["document_version"].get("document"):
                new["document_version"] = {**fact["document_version"], "document": document}
            if new != fact:
                items[number] = write_item(items[number], fact, new)
                count += 1
        after = head + "".join(items) + rest
        if after != text:
            path.write_text(after, encoding="utf-8")
    return count


def write_item(item, old, new):
    """Change only the fields that differ, keeping the layout of the rest."""
    lines = re.sub(r"^  - ", "    ", item)
    for name in list(old):
        if name not in new:
            lines = re.sub(rf"(?m)^    {name}:.*\n(?:      .*\n)*", "", lines, count=1)
    for name, value in new.items():
        if old.get(name) != value:
            block = dump_field(name, value, indent=4, width=104)
            pattern = re.compile(rf"(?m)^    {name}:.*\n(?:      .*\n)*")
            if pattern.search(lines):
                lines = pattern.sub(lambda _: block, lines, count=1)
            else:
                place = re.search(r"(?m)^    status:.*\n", lines)
                lines = lines[:place.end()] + block + lines[place.end():]
    result = re.sub(r"^    ", "  - ", lines, count=1)
    assert yaml.safe_load(result)[0] == new, (yaml.safe_load(result)[0], new)
    return result


FEDERAL_REGISTER = re.compile(r"\d+ Fed\. Reg\. \d+ \([^)]+, \d{4}\)")
TABLE_EVENTS = {"restatement": "replacement", "revision": "replacement"}


def correct_table(found):
    """Bring research/gaming/compact-history-versions into step with the corrected histories."""
    from build_catalog import write_table
    folder = ROOT / "research" / "gaming"
    links = file_links()
    keys = {row["id"]: links.get(urllib.parse.unquote(row["document_link"]).lower())
            for row in json.loads((folder / "compact-documents.json").read_text(encoding="utf-8")) if row.get("document_link")}
    rows_of = {key: row for row, key in keys.items() if key}
    versions = {version["source"]: (version, record) for text, record in found.values() for version in record["versions"]}
    rows = json.loads((folder / "compact-history-versions.json").read_text(encoding="utf-8"))
    for row in rows:
        version, record = versions.get(keys.get(row["id"]), (None, None))
        if not version:
            continue
        sources = {item["id"]: rows_of.get(item["source"]) for item in record["versions"]}
        event = TABLE_EVENTS.get(version["event"], version["event"])
        row["event"] = "letter" if event == "other" else event
        for track in ("blackjack", "video-games-of-chance", "off-track-wagering"):
            if f"-{track}-compact" in record["id"]:
                row["track"] = track
        row["amends"] = sources.get((version.get("amends") or [None])[-1])
        row["supersedes"] = sources.get((version.get("supersedes") or [None])[0])
        row["status"] = {"superseded": "superseded", "disapproved": "disapproved"}.get(version["status"], "approved-or-in-effect")
        locator = (version.get("approval") or {}).get("locator")
        if version["event"] == "disapproval" or not locator:
            row["approval_citation"] = None
        elif FEDERAL_REGISTER.fullmatch(locator):  # the Ak-Chin history also names letters and pages here
            row["approval_citation"] = locator
        row["published"] = version["dates"].get("published")
    write_table("compact-history-versions", rows, list(rows[0]))


if __name__ == "__main__":
    main()
