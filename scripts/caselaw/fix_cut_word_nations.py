#!/usr/bin/env python3
"""Take off case records the nations a script matched to part of a word.

Nations.propose() in supreme_court_native_cases.py read "First Nation" out of "First National Bank" and linked such
cases to the Mashpee Wampanoag Tribe, a party to none of them. The pattern now stops at the end of a word; this
removes the links and the unlinked names the old pattern left. It edits the record as text. Run it from anywhere:

    python3 scripts/caselaw/fix_cut_word_nations.py [--check]
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]


def cut(name: str, caption: str) -> bool:
    """The caption holds the name only as the start of a longer word."""
    return bool(re.search(re.escape(name) + r"[a-z]", caption)) and not re.search(re.escape(name) + r"(?![a-z])", caption)


def main() -> None:
    changed = 0
    for path in sorted((ROOT / "content/sources").rglob("*.yaml")):
        text = path.read_text(encoding="utf-8")
        if "nations_in_case:" not in text or not re.search(r"named_as: .*(?:Nation|Band|Tribe|Pueblo|Village|Community|Reservation)\s*$", text, re.M):
            continue
        head = text.split("\nnations_in_case:")[0]
        if not re.search(r"Nation(?:al|wide|ality)|Band[a-z]|Pueblo[a-z]|Village[a-z]", head):
            continue
        record = yaml.load(text, Loader=getattr(yaml, "CSafeLoader", yaml.SafeLoader))
        caption = " ".join(filter(None, [record["citation"].get("title"), (record.get("caption") or {}).get("printed")]))
        block = record["nations_in_case"]
        gone = [entry for entry in block.get("named") or [] if (entry.get("note") or "").startswith("Matched by the script") and cut(entry["named_as"], caption)]
        lost = [entry for entry in block.get("not_linked") or [] if cut(entry["named_as"], caption)]
        if not gone and not lost:
            continue
        changed += 1
        print(record["key"], [entry["named_as"] for entry in gone + lost])
        if "--check" in sys.argv:
            continue
        for entry in gone:
            text = re.sub(rf"(?m)^  - nation: {re.escape(entry['nation'])}\n(?:    .*\n)+", "", text, count=1)
            text = re.sub(rf"(?m)^- {re.escape(entry['nation'])}\n", "", text, count=1)
        for entry in lost:
            text = re.sub(rf"(?m)^  - named_as: ['\"]?{re.escape(entry['named_as'])}['\"]?\n(?:    .*\n)+", "", text, count=1)
        text = re.sub(r"(?m)^  named:\n(?!  - )", "  named: []\n", text)
        text = re.sub(r"(?m)^  not_linked:\n(?!  - )", "", text)
        text = re.sub(r"(?m)^tribes:\n(?!- )", "", text)
        path.write_text(text, encoding="utf-8")
    print(changed, "records", "would change" if "--check" in sys.argv else "changed")


if __name__ == "__main__":
    main()
