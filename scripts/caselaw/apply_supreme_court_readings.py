#!/usr/bin/env python3
"""Put the nations and subjects found by reading each Supreme Court opinion into its record.

On December 23, 2026, AI readers read every opinion of the 631 Supreme Court cases the project holds, start to
finish, and wrote down which nations each one concerns, with the page and the words that name them
(research/supreme-court-readings/2026-12-23-readings.jsonl). The records had been matched from the caption alone, so
512 of them named no nation.

For each case this replaces the nations a script matched with the nations the reader found, keeps any nation or note
a person or an earlier careful reading wrote, keeps `tribes` the same list, and adds `subjects` to a record that has
none. Every nation it adds carries a note that an AI reader matched it, so the site shows it as Unverified until a
person checks it. It edits the record as text and changes no other line. Running it twice changes nothing.

    python3 scripts/caselaw/apply_supreme_court_readings.py [--skip KEYS.txt] [--check]
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
READINGS = ROOT / "research/supreme-court-readings/2026-12-23-readings.jsonl"
CHECKED = "2026-12-23"
BY_READER = "Matched by an AI reader who read the whole case"
BY_SCRIPT = re.compile(r"^Matched by (?:the script|an AI reader)\b")


def quoted(text: str) -> str:
    """A YAML scalar on one line, quoted only where YAML needs it."""
    return yaml.safe_dump(text, allow_unicode=True, width=10**9).strip().removesuffix("\n...").strip()


def merged(record: dict, reading: dict) -> tuple[list[dict], list[dict]]:
    old = record.get("nations_in_case") or {}
    kept = {entry["nation"]: entry for entry in old.get("named") or [] if not BY_SCRIPT.match(entry.get("note") or "Matched by the script")}
    named: list[dict] = []
    for found in reading["nations"]:
        if found["confidence"] == "low":  # the reader asked for a person to decide first
            continue
        for nation in found["ids"]:
            if any(entry["nation"] == nation for entry in named):
                continue
            if nation in kept:
                named.append(kept.pop(nation))
                continue
            page = f" (p. {found['page']})" if re.fullmatch(r"[\d]+(?:[-–, ]+\d+)*", str(found.get("page") or "")) else ""
            sure = "" if found["confidence"] == "high" else ", though which nation of today is meant is likely rather than certain"
            named.append({"nation": nation, "named_as": found["named_as"], "role": found["role"], **({"historical": True} if found["historical"] else {}),
                          "note": f"{BY_READER}{page}{sure}. {found.get('note') or ''}".strip()})
    named += list(kept.values())
    linked = {entry["named_as"].lower() for entry in named}
    not_linked = [{"named_as": entry["named_as"], "reason": entry["reason"]} for entry in reading["not_linked"] if entry["named_as"].lower() not in linked]
    return named, not_linked


def block(named: list[dict], not_linked: list[dict]) -> str:
    lines = ["nations_in_case:", f"  checked: '{CHECKED}'", "  named:" if named else "  named: []"]
    for entry in named:
        lines += [f"  {'- ' if field == 'nation' else '  '}{field}: {str(value).lower() if isinstance(value, bool) else quoted(str(value))}" for field, value in entry.items()]
    if not_linked:
        lines.append("  not_linked:")
        for entry in not_linked:
            lines += [f"  - named_as: {quoted(entry['named_as'])}", f"    reason: {quoted(entry['reason'])}"]
    return "\n".join(lines) + "\n"


def apply(text: str, reading: dict) -> str:
    record = yaml.safe_load(text)
    named, not_linked = merged(record, reading)
    nations = [entry["nation"] for entry in named]
    tribes = "tribes:\n" + "".join(f"- {nation}\n" for nation in nations) if nations else ""
    text, found = re.subn(r"(?m)^nations_in_case:\n(?:[ -].*\n|\n(?= ))*", lambda _: block(named, not_linked), text)
    if found != 1:
        raise ValueError(f"{reading['key']}: {found} nations_in_case blocks")
    text = re.sub(r"(?m)^tribes:.*\n(?:[ -].*\n)*", "", text)
    if not record.get("subjects") and reading["subjects"]:
        text = text.replace("nations_in_case:\n", f"subjects: [{', '.join(dict.fromkeys(reading['subjects']))}]\nnations_in_case:\n", 1)
    return text.replace("nations_in_case:\n", tribes + "nations_in_case:\n", 1)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--skip", help="a file of record keys to leave alone, one per line")
    parser.add_argument("--check", action="store_true", help="count the records that would change, and write nothing")
    args = parser.parse_args()
    skip = set(Path(args.skip).read_text().split()) if args.skip else set()
    changed = 0
    for line in READINGS.read_text(encoding="utf-8").splitlines():
        reading = json.loads(line)
        if reading["key"] in skip:
            continue
        path = ROOT / "content/sources" / reading["key"][0] / f"{reading['key']}.yaml"
        before = path.read_text(encoding="utf-8")
        after = apply(before, reading)
        if after != before:
            changed += 1
            if not args.check:
                path.write_text(after, encoding="utf-8")
    print(f"{changed} records {'would change' if args.check else 'changed'}")


if __name__ == "__main__":
    main()
