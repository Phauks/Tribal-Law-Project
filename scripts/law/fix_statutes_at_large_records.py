#!/usr/bin/env python3
"""Correct titles, dates, law numbers and pages of Statutes at Large records against the stored Acts.

GovInfo's metadata often gives a bill's list title, a cut title, a resolution number as the chapter,
or a wrong day. Each correction in research/acquisition/statutes-at-large/corrections.csv was read from
the Act's own heading or approval line. This script writes them into the records (the citation and the
"Indigo Book citation" in notes), as text edits that keep each file's layout. Running it again changes
nothing. Run it after scripts/law/indian_statutes.py or scripts/law/title_25_acts.py.
"""
import csv
import pathlib
import re

import yaml

ROOT = pathlib.Path(__file__).resolve().parents[2]
CORRECTIONS = ROOT / "research/acquisition/statutes-at-large/corrections.csv"
MONTHS = "Jan. Feb. Mar. Apr. May June July Aug. Sept. Oct. Nov. Dec.".split()


def quoted(value):
    """The value as YAML would write it on one line."""
    return yaml.safe_dump({"v": value}, allow_unicode=True, width=10**9)[3:].rstrip("\n")


def replace_value(text, field, value):
    """Replace one line-long citation field, or return None where it is laid out another way."""
    pattern = re.compile(rf"^  {field}: (?P<value>.+(?:\n    \S.*)*)$", re.M)
    if len(pattern.findall(text)) != 1:
        return None
    return pattern.sub(lambda match: f"  {field}: {quoted(value)}", text)


def short_date(day):
    year, month, number = map(int, day.split("-"))
    return f"{MONTHS[month - 1]} {number}, {year}"


def replace_date(text, day):
    year, month, number = map(int, day.split("-"))
    parts = f"  issued:\n    date-parts:\n    - - {year}\n      - {month}\n      - {number}\n"
    if re.search(r"^  issued:\n", text, re.M):
        return re.sub(r"^  issued:\n    date-parts:\n    - - \d+\n(?:      - \d+\n){0,2}", parts, text, count=1, flags=re.M)
    return re.sub(r"^(?=  accessed:\n)", parts, text, count=1, flags=re.M)


def replace_in_notes(text, was, now):
    """Replace a value in the notes line, where an apostrophe is written twice inside single quotes."""
    start = text.rfind("\nnotes:")
    if start < 0 or not was:
        return text
    head, notes = text[:start], text[start:]
    if notes.startswith("\nnotes: '"):
        was, now = was.replace("'", "''"), now.replace("'", "''")
    return head + notes.replace(was, now, 1)


def corrected(text, record, field, was, now):
    citation = record["citation"]
    volume = citation.get("volume")
    if field == "date":
        fixed = replace_date(text, now)
        return replace_in_notes(fixed, short_date(was), short_date(now)) if was else fixed
    fixed = replace_value(text, field, now)
    if fixed is None:
        return None
    if field == "page":
        fixed = replace_in_notes(fixed, f"{volume} Stat. {was}", f"{volume} Stat. {now}")
        fixed = replace_in_notes(fixed, f"volume {volume}, page {was}", f"volume {volume}, page {now}")
        return replace_in_notes(fixed, f"volume {volume}, pages {was}", f"volume {volume}, page {now}")
    return replace_in_notes(fixed, was, now)


def main():
    paths = {path.stem: path for path in (ROOT / "content/sources").rglob("*.yaml")}
    changed, left = set(), []
    for row in csv.DictReader(CORRECTIONS.open(encoding="utf-8")):
        path = paths[row["key"]]
        text = path.read_text(encoding="utf-8")
        record = yaml.load(text, Loader=getattr(yaml, "CSafeLoader", yaml.SafeLoader))
        citation = record["citation"]
        if row["field"] == "date":
            parts = (citation.get("issued") or {}).get("date-parts", [[]])[0]
            present = "-".join(f"{int(part):02d}" for part in parts)
        else:
            present = str(citation.get(row["field"]) or "")
        if present == row["now"]:
            continue
        fixed = corrected(text, record, row["field"], row["was"], row["now"]) if present == row["was"] else None
        if fixed is None:
            left.append(f"{row['key']} {row['field']}: record has {present!r}")
            continue
        path.write_text(fixed, encoding="utf-8")
        changed.add(row["key"])
    print(len(changed), "records corrected")
    for line in left:
        print("left:", line)


if __name__ == "__main__":
    main()
