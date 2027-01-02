#!/usr/bin/env python3
"""Connect the Repatriation Review Committee's minutes to the nations they name, by script alone.

The minutes print nations under their full names, in the lists of people present, the headings and the discussion.
A nation is linked to a meeting when its minutes print a full name of that nation at least twice. A name that fits
more than one nation ("Apache Tribe", "Iowa Tribe") links none. The nations go to the minutes' row of
research/acquisition/repatriation-review-committee/selection.csv and to the meeting's record.

Usage:
  python3 scripts/law/nations_in_minutes.py --work DIR [--dry-run]     (needs the bucket's credentials)
"""
from __future__ import annotations

import argparse
import collections
import re
import sys
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(REPO / "scripts" / "captures"), str(REPO / "scripts" / "law")]
import capture_index  # noqa: E402
import collected_connections as connections  # noqa: E402
import mirror_captures  # noqa: E402

COLLECTION = "repatriation-review-committee"
SELECTION = connections.ACQUISITION / COLLECTION / "selection.csv"
LEAST = 2
NOTE = f"Nations linked by scripts/law/nations_in_minutes.py on Jan. 2, 2027: those whose full names the minutes print at least {LEAST} times."
WORD = r"(?:[A-Z][A-Za-z'’\-]+|of|the|and|&|St\.|de|del)"
NAME = re.compile(
    r"\b((?:[A-Z][A-Za-z'’\-]+ )(?:" + WORD + r" ){0,6}?(?:Tribes?|Nation|Pueblo|Band|Community|Rancheria|Indians)\b"
    r"(?: of(?: the)?(?:(?: and| &)? [A-Z][a-z\-]+){1,5})?|Pueblo of (?:[A-Z][a-z\-]+ ?){1,3}|Native Village of [A-Z][a-z]+)")
# Names that the minutes use for one nation though the lists of names do not hold them, or that fit several nations.
FALLON = "paiute-shoshone-tribe-of-the-fallon-reservation-and-colony"
SETTLED = {
    "Fallon Paiute-Shoshone Tribe": FALLON, "Fallon Paiute Indian Tribe": FALLON, "Paiute-Shoshone Tribe of the Fallon Reservation": FALLON,
    "Onieda Tribe of Wisconsin": "oneida-nation", "Onieda Nation of New York": "oneida-indian-nation",
    "Sac and Fox Tribe of the Mississippi": "sac-and-fox-tribe-of-the-mississippi-in-iowa",
    "Sac and Fox Tribe of the Mississippi and Iowa": "sac-and-fox-tribe-of-the-mississippi-in-iowa",
    "Sac & Fox Nation of Missouri": "sac-and-fox-nation-of-missouri-in-kansas-and-nebraska",
    "Sac and Fox Nation of Missouri and Kansas and Nebraska": "sac-and-fox-nation-of-missouri-in-kansas-and-nebraska",
    "Seminole Tribe of Oklahoma": "the-seminole-nation-of-oklahoma", "Tachi Yokut Tribe": "santa-rosa-indian-community-of-the-santa-rosa-rancheria",
    "Tonawanda Seneca Nation": "tonawanda-band-of-seneca", "Tonawanda Nation": "tonawanda-band-of-seneca",
    "Lac Vieux Desert Chippewa Tribe": "lac-vieux-desert-band-of-lake-superior-chippewa-indians-of-michigan",
}
SEVERAL_NATIONS = {"Apache Tribe", "Chairman of the Apache Tribe", "Chumash Tribe", "Iowa Tribe", "Kickapoo Tribe of Kansas", "Kootenai Tribe", "Miami Tribe of Indiana",
                   "Miami Tribe of Ohio", "Micmac Nation", "Micmac Tribe", "Mohawk Nation", "Oneida Nation", "Pottawatomi Tribe", "Seminole Tribe"}


def nations_in(text: str, linker: connections.Linker) -> collections.Counter:
    text = re.sub(r"\s+", " ", text).replace("(Creek) ", "")
    counted: collections.Counter = collections.Counter()
    for match in NAME.finditer(text):
        name = re.sub(r"^(The|And|Of) ", "", match.group(1).strip())
        if name in SEVERAL_NATIONS:
            continue
        found = [SETTLED[name]] if name in SETTLED else linker.nations(name)[0]
        if len(found) == 1:
            counted[found[0]] += 1
    return counted


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--work", type=Path, required=True, help="folder for the minutes' texts, kept between runs")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    args.work.mkdir(parents=True, exist_ok=True)
    linker, store, bucket = connections.Linker(), mirror_captures.client(), mirror_captures.bucket_name()
    served = {row["key"] for row in capture_index.read_rows() if row["key"].startswith(COLLECTION + "/") and row["redistribution"] == "yes"}
    rows = connections.read_csv(SELECTION)
    linked: collections.Counter = collections.Counter()
    for row in rows:
        key = f"{COLLECTION}/{row['item']}.txt"
        if row["decision"] != "take" or "-minutes-" not in row["item"] or key not in served:
            continue
        copy = args.work / Path(key).name
        if not copy.exists():
            store.download_file(bucket, key, str(copy))
        nations = sorted(nation for nation, times in nations_in(copy.read_text(encoding="utf-8", errors="replace"), linker).items() if times >= LEAST)
        linked.update(nations)
        row["nations"] = " | ".join(nations)
        path = connections.record_path(row["key"])
        if not nations or args.dry_run or not path.exists():
            continue
        before = yaml.load(path.read_text(encoding="utf-8"), connections.LOADER)
        after = connections.with_fields(dict(before), {"tribes": connections.added(before.get("tribes"), nations)}, "jurisdictions")
        if NOTE not in after["notes"]:
            kept, _, rest = after["notes"].partition(" Generated by ")
            after["notes"] = f"{kept} {NOTE} Generated by {rest}"
        if after != before:
            path.write_text(yaml.safe_dump(after, sort_keys=False, allow_unicode=True, width=float("inf")), encoding="utf-8")
    if not args.dry_run:
        connections.write_csv(SELECTION, list(rows[0]), rows)
    print(f"{sum(bool(row['nations']) for row in rows)} minutes name {len(linked)} nations, {sum(linked.values())} links", file=sys.stderr)


if __name__ == "__main__":
    main()
