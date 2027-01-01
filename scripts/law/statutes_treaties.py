#!/usr/bin/env python3
"""The treaties printed in the Statutes at Large that scripts/law/indian_statutes.py stored and left for matching
(33 slips, research/acquisition/statutes-at-large/not-written.csv, Dec. 13, 2026).

Each slip was read on Dec. 23, 2026 and settled in the table below:
  same file   the treaty record already serves the same file, byte for byte
  part        the slip prints a part of a treaty a record already holds (a supplementary article, a schedule, an
              amendment, a second printing): it is filed as another copy of that record
  new         no record held it: one is written

Safe to run again: it changes nothing the second time.

Usage: python3 scripts/law/statutes_treaties.py
"""
from __future__ import annotations

import csv
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/captures"))
sys.path.insert(0, str(ROOT / "scripts/law"))
import capture_index  # noqa: E402
from federal_register_documents import dump  # noqa: E402

SOURCES = ROOT / "content/sources"
FOLDER = ROOT / "research/acquisition/statutes-at-large"
SETTLED = FOLDER / "treaties-settled.csv"
SESSION = "2026-12-23-statutes-at-large-treaties"
TODAY = "2026-12-23"
RIGHTS = {"status": "no-permission-needed", "basis": "us-government-work",
          "basis_note": "A work of the United States government, not subject to copyright (17 U.S.C. § 105).", "redistribution": True}

# slip -> (record that holds the treaty, what the slip prints)
PARTS = {
    "STATUTE-7-Pg103": ("treaty-with-the-cherokee-1806", "the Elucidation of Sept. 11, 1807, which explains the cession in Article 1 (7 Stat. 103)"),
    "STATUTE-7-Pg393": ("treaty-with-the-kickapoo-1832", "the supplemental article of Nov. 26, 1832 (7 Stat. 393)"),
    "STATUTE-7-Pg442": ("treaty-with-the-chippewa-etc-1833", "the supplementary articles of Sept. 27, 1833 (7 Stat. 442)"),
    "STATUTE-7-Pg462": ("treaty-with-the-miami-1834", "the articles of agreement of July 31, 1837, by which the chiefs assented to changes in the treaty (7 Stat. 462)"),
    "STATUTE-7-Pg463": ("treaty-with-the-miami-1834", "the Senate's resolution of Oct. 12, 1837 and the text it put in place of the original (7 Stat. 463)"),
    "STATUTE-7-Pg472": ("treaty-with-the-caddo-1835", "the supplementary articles of July 1, 1835 (7 Stat. 472)"),
    "STATUTE-7-Pg561": ("treaty-with-the-new-york-indians-1838", "the supplemental article of Feb. 13, 1838 with the St. Regis (7 Stat. 561)"),
    "STATUTE-7-Pg601": ("agreement-with-the-seneca-1797", "the contract between Robert Morris and the Seneca Nation, Sept. 15, 1797, as the appendix to volume 7 prints it (7 Stat. 601)"),
    "STATUTE-7-Pg603": ("treaty-with-the-potawatomi-1828", "the schedule of claims its fourth article refers to (7 Stat. 603)"),
    "STATUTE-7-Pg604": ("treaty-with-the-chippewa-etc-1829", "the schedule of claims and debts under its fifth article (7 Stat. 604)"),
    "STATUTE-7-Pg605": ("treaty-with-the-choctaw-and-chickasaw-1837", "the convention as the appendix to volume 7 prints it (7 Stat. 605)"),
    "STATUTE-11-Pg577": ("treaty-with-the-stockbridge-and-munsee-1839", "the treaty with its proclamation, printed again in volume 11 (11 Stat. 577)"),
    "STATUTE-11-Pg605": ("treaty-with-the-confederated-oto-and-missouri-1854", "the treaty with its proclamation, printed again in volume 11 (11 Stat. 605)"),
    "STATUTE-12-Pg991": ("treaty-with-the-seneca-tonawanda-band-1857", "the treaty with its supplementary articles and proclamation, printed again in volume 12 (12 Stat. 991)"),
    "STATUTE-18-PgC685": ("treaty-with-the-eastern-shoshoni-1863", "the treaty itself, in part 3 of volume 18 (18 Stat. (pt. 3) 685)"),
    "STATUTE-18-PgC689": ("treaty-with-the-western-shoshoni-1863", "the treaty itself, in part 3 of volume 18 (18 Stat. (pt. 3) 689)"),
}

NEW = {
    "STATUTE-9-Pg871": {
        "key": "treaty-with-the-cherokee-1846", "kind": "intergovernmental-agreement", "type": "treaty",
        "title": "Treaty with the Cherokee, Aug. 6, 1846, 9 Stat. 871", "date": [1846, 8, 6], "author": "United States",
        "tribes": [],
        "topics": ["treaties"],
        "notes": "Indigo Book citation: Treaty with the Cherokee, Aug. 6, 1846, 9 Stat. 871. Ratified treaty (Kappler vol. 2, p. 561), made with delegates of the Cherokee "
                 "Nation, of the \"Treaty Party\" and of the \"Western Cherokees,\" or \"Old Settlers\"; the Senate consented with amendments on Aug. 8, 1846, the delegates "
                 "assented on Aug. 13 and it was proclaimed Aug. 17, 1846 (all from the Statutes at Large slip). The Oklahoma State University list the treaty records were made from left it out. "
                 "The Cherokee Nation's page lists it."},
    "STATUTE-22-Pg934": {
        "key": "agreement-with-mexico-on-crossing-the-boundary-1882", "kind": "intergovernmental-agreement", "type": "treaty",
        "title": "Agreement Between the United States and Mexico Establishing the Reciprocal Right to Pursue Savage Indians Across the Boundary Line, July 29, 1882, 22 Stat. 934",
        "date": [1882, 7, 29], "author": "United States", "tribes": [], "topics": ["treaties", "international"],
        "notes": "Indigo Book citation: Agreement Establishing the Reciprocal Right to Pursue Savage Indians Across the Boundary Line, U.S.-Mex., July 29, 1882, 22 Stat. 934. "
                 "The title is the one the Statutes at Large print. An agreement between two governments about Native people, not with a Native nation; it names no nation. "
                 "A protocol of Sept. 21, 1882 changed its Article VIII (22 Stat. 939)."},
    "STATUTE-22-Pg939": {
        "key": "protocol-with-mexico-on-crossing-the-boundary-1882", "kind": "intergovernmental-agreement", "type": "treaty",
        "title": "Protocol Modifying Article VIII of the Agreement with Mexico of July 29, 1882, Sept. 21, 1882, 22 Stat. 939",
        "date": [1882, 9, 21], "author": "United States", "tribes": [], "topics": ["treaties", "international"],
        "notes": "Indigo Book citation: Protocol Modifying Article VIII of the Agreement of July 29, 1882, U.S.-Mex., Sept. 21, 1882, 22 Stat. 939. "
                 "It changes Article VIII of the agreement on crossing the boundary in pursuit of Indians (22 Stat. 934)."},
    "STATUTE-56-Pg1303": {
        "key": "convention-on-the-inter-american-indian-institute-1940", "kind": "intergovernmental-agreement", "type": "treaty",
        "title": "Convention Providing for the Creation of an Inter-American Indian Institute, Nov. 29, 1940, 56 Stat. 1303",
        "date": [1940, 11, 29], "author": "United States", "tribes": [], "topics": ["treaties", "international"],
        "notes": "Indigo Book citation: Convention Providing for the Creation of an Inter-American Indian Institute, Nov. 29, 1940, 56 Stat. 1303. "
                 "Opened for signature at Mexico City from Nov. 1 to Dec. 31, 1940; signed for the United States Nov. 29, 1940; the Senate consented May 26, 1941; proclaimed Feb. 12, 1942 "
                 "(from the heading in the Statutes at Large). A convention among American republics, not with a Native nation."},
    "STATUTE-7-Pg1": {
        "key": "peters-indian-treaties-introduction-1846", "kind": "other", "type": "chapter",
        "title": "Indian Treaties: The Editor's Introduction to Volume 7 of the Statutes at Large, 7 Stat. 1", "date": [1846],
        "author": "", "tribes": [], "topics": ["treaties", "legal-history"],
        "notes": "Indigo Book citation: Indian Treaties, 7 Stat. 1 (1846). The editor's opening note to the volume of Indian treaties: the principles the Supreme Court had recognized about the "
                 "Indian tribes and their title to land, quoted from Johnson v. M'Intosh and later opinions. It is commentary, not a treaty."},
}


def slips() -> list[dict]:
    with (FOLDER / "not-written.csv").open(encoding="utf-8") as handle:
        return [row for row in csv.DictReader(handle) if row["outcome"].startswith("treaty")]


def path_of(key: str) -> Path:
    return SOURCES / key[0] / f"{key}.yaml"


def details(slip: str) -> str:
    return f"https://www.govinfo.gov/app/details/{slip.split('-Pg')[0]}/{slip}"


def main() -> None:
    with (FOLDER / "manifest.csv").open(encoding="utf-8") as handle:
        manifest = {row["id"]: row for row in csv.DictReader(handle)}
    index = capture_index.read_rows()
    by_key = {row["key"]: row for row in index}
    by_checksum: dict[str, list[dict]] = {}
    for row in index:
        by_checksum.setdefault(row["sha256"], []).append(row)
    settled = []
    for slip in slips():
        name = slip["granule"]
        stored = manifest[name]
        row = by_key.get(stored["r2_key"])
        if name in PARTS:
            key, what = PARTS[name]
            path = path_of(key)
            record = yaml.safe_load(path.read_text(encoding="utf-8"))
            if name not in record["notes"]:
                record["notes"] += f" The Statutes at Large slip {name} on GovInfo ({details(name)}), stored as another copy, prints {what} (Dec. 23, 2026)."
                if name.startswith("STATUTE-18-"):
                    record["notes"] = record["notes"].replace("GovInfo has no copy of 18 Stat., pt. 3, where Kappler places this treaty: its link", "GovInfo's short link")
                    record["notes"] = record["notes"].replace("the Statutes at Large do not print this treaty", "GovInfo's short link does not reach the Statutes at Large printing")
                record["found_in"] = record["found_in"] + [SESSION] * (SESSION not in record["found_in"])
                path.write_text(dump(record), encoding="utf-8")
            row.update({"records": key, "record_kinds": "source", "orphan": "no"})
            settled.append({"slip": name, "outcome": "part of a treaty already held: filed as another copy", "record": key, "prints": what})
        elif name in NEW:
            item = NEW[name]
            key, path = item["key"], path_of(item["key"])
            citation = {"type": item["type"], "title": item["title"]}
            if item["author"]:
                citation["author"] = [{"literal": item["author"]}]
            citation.update({"URL": details(name), "issued": {"date-parts": [item["date"]]}, "accessed": {"date-parts": [[2026, 12, 23]]}})
            record = {"key": key, "kind": item["kind"], "citation": citation, "original_link": details(name), "retrieved": "2026-12-13",
                      "file": {"storage_key": row["key"], "checksum": row["sha256"], "media_type": row["media_type"], "bytes": int(row["bytes"])},
                      "rights": RIGHTS, "jurisdictions": [{"level": "federal"}]}
            if item["tribes"]:
                record["tribes"] = item["tribes"]
            record.update({"topics": item["topics"], "found_in": [SESSION],
                           "notes": item["notes"] + f" The stored copy is the Statutes at Large slip {name} on GovInfo. Written by scripts/law/statutes_treaties.py from a reading of the slip; Unverified."})
            if not path.exists():
                path.write_text(dump(record), encoding="utf-8")
            row.update({"records": key, "record_kinds": "source", "orphan": "no"})
            settled.append({"slip": name, "outcome": "new record", "record": key, "prints": item["title"]})
        else:
            held = [other for other in by_checksum.get(stored["sha256"], []) if other["key"].startswith("treaties/") and other["records"]]
            if not held:
                raise SystemExit(f"{name}: not settled")
            settled.append({"slip": name, "outcome": "same file as the treaty record's copy", "record": held[0]["records"], "prints": slip["title"]})
    with SETTLED.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, ["slip", "outcome", "record", "prints"], lineterminator="\n")
        writer.writeheader()
        writer.writerows(settled)
    capture_index.write_rows(index)
    print(f"{len(settled)} slips settled: {sum(1 for row in settled if row['outcome'] == 'new record')} new records, "
          f"{sum(1 for row in settled if row['outcome'].startswith('part'))} filed with a record, {sum(1 for row in settled if row['outcome'].startswith('same'))} already held")


if __name__ == "__main__":
    main()
