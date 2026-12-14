#!/usr/bin/env python3
"""File the University of Oklahoma's Serial Set scans that came in through Intake (thread "Get the Serial Set
documents scripts can't reach", Dec. 13, 2026; Trevor: "If we cannot script, I will allow using my laptop and computer
as proxy").

1,806 Serial Set records link only the University of Oklahoma Law Library's copy (digitalcommons.law.ou.edu), whose
file downloads answer scripts with a bot challenge; GovInfo, the Internet Archive and HathiTrust were checked again on
Dec. 13, 2026 and hold none of them (research/serial-set/2026-12-13-oklahoma-download-list.csv lists them). The files
were saved from the university's site in the lead author's own browser, one about every 10 seconds, into folders by
Congress, named "<article>-<file name>", and sent through the website's Intake page (docs/uploads.md, "Intake"),
which checks each one for malware. This script fills the intake plan and, once the plan is applied, rewrites each
record's note.

  fill   Reads the plan scripts/captures/mirror_captures.py intake wrote, finds each upload's record by its file
         name in the download list, and sets the entry to file it at serial-set/oklahoma/<article>-<file name>, unchanged,
         with the record, its title, the university's link and the rights of a document of Congress. A file that is not
         a PDF, or whose SHA-256 differs from the one the browser recorded (--manifest, optional), is left as skip.
  notes  For each record whose file field now names serial-set/oklahoma/, replaces the note that said no copy was
         stored with one that says where the copy comes from.

Usage:
  python3 scripts/captures/mirror_captures.py intake --captures DIR --plan PLAN          (writes the plan)
  python3 scripts/law/serial_set_oklahoma.py fill --plan PLAN [--manifest MANIFEST.json]
  python3 scripts/captures/mirror_captures.py intake --captures DIR --apply PLAN --obtained "..."
  python3 scripts/law/serial_set_oklahoma.py notes
"""
from __future__ import annotations

import argparse
import csv
import json
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
SOURCES = ROOT / "content" / "sources"
LIST = ROOT / "research" / "serial-set" / "2026-12-13-oklahoma-download-list.csv"
LOADER = getattr(yaml, "CSafeLoader", yaml.SafeLoader)
RIGHTS = "Public domain: a document of the United States Congress, 1817-1899 (17 U.S.C. § 105)."
PREFIX = "serial-set/oklahoma/"
OLD_NOTE = re.compile(r"Linked to the university(?:'|'')s copy, which refuses automated downloads; no copy is stored because [^.]+\.")
NEW_NOTE = ("The copy is the University of Oklahoma Law Library's own scan, saved unchanged from the university's site "
            "through a web browser on {day}, because the site refuses automated downloads; no other public copy was found "
            "at GovInfo, the Internet Archive or HathiTrust.")


def wanted() -> dict[str, dict]:
    """The download list, by the name each file was saved under: "<article>-<file name>"."""
    return {f"{row['article']}-{row['file_name']}": row for row in csv.DictReader(LIST.open(encoding="utf-8"))}


def record(key: str) -> dict:
    return yaml.load((SOURCES / key[0] / f"{key}.yaml").read_text(encoding="utf-8"), Loader=LOADER)


def fill(args) -> None:
    plan_path = Path(args.plan)
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    by_name = wanted()
    manifest = json.loads(Path(args.manifest).read_text(encoding="utf-8")) if args.manifest else {}
    counts: dict[str, int] = {}
    # Only the listed files stay in the plan, so applying it files nothing else waiting on Intake.
    kept = [entry for entry in plan["entries"] if Path((entry.get("file_name") or "").replace("\\", "/")).name in by_name]
    if len(kept) < len(plan["entries"]):
        print(f"left out {len(plan['entries']) - len(kept)} other waiting uploads")
    plan["entries"] = kept
    for entry in plan["entries"]:
        name = Path((entry.get("file_name") or "").replace("\\", "/")).name
        row = by_name[name]
        outcome = "filed"
        browser = manifest.get(row["article"], {}).get("sha256")
        if entry.get("media_type") != "application/pdf":
            entry.update(action="skip", reason=f"not a PDF ({entry.get('media_type')})")
            outcome = "not a PDF"
        elif browser and browser != entry["sha256"]:
            entry.update(action="skip", reason="SHA-256 differs from the one the browser recorded")
            outcome = "checksum differs"
        elif entry.get("action") == "held":
            outcome = "already held"
        else:
            source = record(row["key"])
            link = source.get("original_link") or (source.get("citation") or {}).get("URL")
            entry.update(action="file", topic="serial-set", key=PREFIX + name, record=row["key"],
                         title=(source.get("citation") or {}).get("title") or row["key"], link=[link] if link else [],
                         nations=None, redistribution="yes", rights=RIGHTS, pull_list_item=None)
        counts[outcome] = counts.get(outcome, 0) + 1
    plan_path.write_text(json.dumps(plan, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{sum(counts.values())} of {len(by_name)} listed files are in the plan: {counts}")


def notes(args) -> None:
    changed = 0
    for row in csv.DictReader(LIST.open(encoding="utf-8")):
        path = SOURCES / row["key"][0] / f"{row['key']}.yaml"
        text = path.read_text(encoding="utf-8")
        if f"storage_key: {PREFIX}" not in text:
            continue
        note = NEW_NOTE.format(day=args.day)
        if re.search(r"(?m)^notes: '", text):  # a single-quoted YAML string doubles its apostrophes
            note = note.replace("'", "''")
        text, count = OLD_NOTE.subn(lambda _: note, text, count=1)
        if count:
            path.write_text(text, encoding="utf-8")
            changed += 1
    print(f"{changed} record notes rewritten")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    step = sub.add_parser("fill")
    step.add_argument("--plan", required=True)
    step.add_argument("--manifest")
    step = sub.add_parser("notes")
    step.add_argument("--day", default="Dec. 13-14, 2026")
    args = parser.parse_args()
    {"fill": fill, "notes": notes}[args.command](args)


if __name__ == "__main__":
    main()
