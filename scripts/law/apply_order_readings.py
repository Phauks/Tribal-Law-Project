#!/usr/bin/env python3
"""Put what reading each executive order and proclamation found into the records.

On December 23 and 24, 2026, AI readers read the whole text of the 740 executive orders, proclamations and presidential
memorandums the project held and wrote down which nations each concerns and which earlier orders it changes
(research/order-readings/2026-12-24-readings.jsonl). Only 5 of the records named a nation before.

This does four things:

- A record that names no nation gets the nations the reader matched with high or medium confidence, and its note says so.
- An earlier order that a later one names and changes gets a note naming the later order. The earlier order is found by its
  number, or by its date when one record alone has that date and the two orders share a nation.
- Three orders get the date printed in their text, where the database that supplied the record had another day.
- Slips in titles and citations are corrected (TITLES, and proclamations cited as Acts).

Running this twice changes nothing.

    python3 scripts/law/apply_order_readings.py
"""
from __future__ import annotations

import collections
import json
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
READINGS = ROOT / "research/order-readings/2026-12-24-readings.jsonl"
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
SHORT = ["Jan.", "Feb.", "Mar.", "Apr.", "May", "June", "July", "Aug.", "Sept.", "Oct.", "Nov.", "Dec."]
MATCHED = "Nations matched from the order's whole text by an AI reader on Dec. 24, 2026; no person has checked the match."

# The day the order's own text gives: key, (year, month, day in the record, day printed), why.
DAYS = {
    "executive-order-1866-02-26-niobrara-reserve": (1866, 2, 26, 27, "The Secretary of the Interior asked for the reservation on Feb. 26, 1866, and the President signed the order on Feb. 27. The database's title has the first date."),
    "executive-order-1877-08-26-mission-indian-reserves": (1877, 8, 26, 25, "The order's text is dated Aug. 25, 1877. The database's title says Aug. 26."),
    "executive-order-344-a": (1905, 7, 28, 29, "The President's order is dated July 29, 1905. July 28 is the date of the recommendation it approved."),
}
TITLES = {
    "executive-order-3637": ("the  Zia", "the Zia"),
    "executive-order-9500": ("Expiring the During Calendar Year", "Expiring During the Calendar Year"),
    "executive-order-7079": ("Department of the Interior 1939", "Department of the Interior"),
    "executive-order-1877-03-31-white-mountain-or-san-carolos-reserve-march-31-1877": ("White Mountain or San Carolos Reserve, March 31,1877", "White Mountain or San Carlos Reserve"),
    "presidential-memorandum-2021-tribal-consultation-and-strengthening-nation-to-nation": ("Nation-to- Nation", "Nation-to-Nation"),
    "proclamation-1-39-stat-1721": ("March 15, 1915", "March 18, 1915"),
    "proclamation-10-40-stat-1655": ("April 7,1917", "April 7, 1917"),
    "proclamation-10816": ("Islander- Serving", "Islander-Serving"),
}


def path_of(key: str) -> Path:
    return ROOT / "content/sources" / key[0] / f"{key}.yaml"


def add_to_note(text: str, sentence: str) -> str:
    """The record with a sentence at the end of its note, once."""
    match = re.search(r"^notes: (.*)$", text, re.M)
    if not match:
        return re.sub(r"\n*\Z", "\n", text) + f"notes: {json.dumps(sentence, ensure_ascii=False)}\n"
    value = yaml.safe_load(match.group(1))
    if not isinstance(value, str) or not yaml.safe_load(text)["notes"] == value:
        raise ValueError("a note on more than one line")
    if sentence in value:
        return text
    quoted = "'" + f"{value.rstrip()} {sentence}".replace("'", "''") + "'"
    return text[:match.start()] + f"notes: {quoted}" + text[match.end():]


def add_nations(text: str, nations: list[str]) -> str:
    """The record with its nations, after the jurisdictions as the schema orders them elsewhere."""
    block = "tribes:\n" + "".join(f"- {nation}\n" for nation in nations)
    for field in ("jurisdictions", "topics", "subjects", "found_in", "notes"):
        if re.search(rf"^{field}:", text, re.M):
            return re.sub(rf"^{field}:", lambda match: block + match.group(0), text, count=1, flags=re.M)
    return text.rstrip("\n") + "\n" + block


def dates_in(order: str) -> set[tuple[int, int, int]]:
    names = {name[:3].lower(): number for number, name in enumerate(MONTHS, 1)}
    return {(int(year), names[month[:3].lower()], int(day))
            for month, day, year in re.findall(r"\b([A-Z][a-z]{2,8})\.? (\d{1,2}), (\d{4})", order) if month[:3].lower() in names}


def main() -> None:
    readings = {}
    for line in READINGS.read_text(encoding="utf-8").splitlines():
        reading = json.loads(line)
        readings[reading["key"]] = reading
    records = {key: yaml.load(path_of(key).read_text(encoding="utf-8"), Loader=yaml.CSafeLoader) for key in readings}
    for key, (year, month, wrong, printed, _) in DAYS.items():
        records[key]["citation"]["issued"]["date-parts"][0] = [year, month, printed]
        records[key]["citation"]["title"] = records[key]["citation"]["title"].replace(f" of {SHORT[month - 1]} {wrong}, {year}", f" of {SHORT[month - 1]} {printed}, {year}")
    nations = {key: list(dict.fromkeys(nation for named in reading["nations_concerned"] if named["confidence"] in ("high", "medium") for nation in named["ids"]))
               for key, reading in readings.items()}
    by_number, by_date = {}, collections.defaultdict(list)
    for key, record in records.items():
        if match := re.match(r"(?:Executive Order|Exec\. Order)(?: No\.)? (\d+(?:-[A-Z])?)\b", record["citation"]["title"]) or re.match(r"executive-order-(\d{1,5}(?:-[a-z])?)$", key):
            by_number[match.group(1).upper()] = key
        parts = record["citation"].get("issued", {}).get("date-parts", [[]])[0]
        if len(parts) == 3:
            by_date[tuple(parts)].append(key)

    count = collections.Counter()
    notes: dict[str, list[str]] = collections.defaultdict(list)
    for key, reading in readings.items():
        later = records[key]["citation"]
        parts = later.get("issued", {}).get("date-parts", [[]])[0]
        day = f" of {SHORT[parts[1] - 1]} {parts[2]}, {parts[0]}" if len(parts) == 3 else ""
        name = later["title"] if day[4:] and day[4:] in later["title"] else f"{later['title']}{day.replace(' of ', ', ')}"
        for change in reading["changes_earlier_orders"]:
            numbers = [] if change["order"].startswith("Proclamation") else re.findall(r"(?:Order|Orders|No\.|Numbers|,|and)\s+(?:No\.\s+)?(\d{3,5}(?:-[A-Z])?)\b(?!,? \d{4})", change["order"])
            found = {by_number[number] for number in numbers if number in by_number}
            if not numbers:
                for date in dates_in(change["order"]):
                    near = [earlier for earlier in by_date.get(date, []) if set(nations[earlier]) & set(nations[key])]
                    if len(near) == 1:
                        found.add(near[0])
            found.discard(key)
            count["changes named"] += 1
            count["changes placed"] += bool(found)
            for earlier in sorted(found):
                sentence = f"{name} ({key}) {change['how']} this order, in whole or in part."
                if sentence not in notes[earlier]:
                    notes[earlier].append(sentence)

    for key in sorted(readings):
        path = path_of(key)
        before = text = path.read_text(encoding="utf-8")
        if nations[key] and not records[key].get("tribes"):
            text = add_to_note(add_nations(text, nations[key]), MATCHED)
            count["records given nations"] += 1
        for sentence in notes[key]:
            text = add_to_note(text, sentence)
        count["records given a later change"] += bool(notes[key])
        if key in DAYS:
            year, month, wrong, printed, why = DAYS[key]
            text = text.replace(f"    - - {year}\n      - {month}\n      - {wrong}\n", f"    - - {year}\n      - {month}\n      - {printed}\n", 1)
            for form in ("Exec. Order of {}", "Executive Order of {}", "Exec. Order No. 344-A ({}", "Executive Order No. 344-A of {}"):
                text = text.replace(form.format(f"{SHORT[month - 1]} {wrong}, {year}"), form.format(f"{SHORT[month - 1]} {printed}, {year}"))
            text = add_to_note(text, why)
        if key in TITLES:
            text = text.replace(*TITLES[key])
        text = re.sub(r"Indigo Book citation: Act of ([A-Z][a-z]+\.? \d+, \d{4}), (Proclamation No\. \d+, \d+ Stat\. \d+) \(\d{4}\)", r"Indigo Book citation: \2 (\1)", text)
        if text != before:
            path.write_text(text, encoding="utf-8")
            count["records changed"] += 1
    for what, number in count.items():
        print(f"{number} {what}")


if __name__ == "__main__":
    main()
