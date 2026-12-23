#!/usr/bin/env python3
"""Correct facts already written in nation profiles, and remember each correction.

Reads research/jurisdiction/corrections.json, a list of entries:

  {"profiles": ["<id>", ...], "key": "jurisdiction",
   "before": {...the fact as it stood...}, "after": {...the fact as it should be...} or null,
   "reason": "what the source says"}

For each profile, the item of the list `key` equal to `before` is changed to
`after` (or taken out when `after` is null). Only the fields that differ are
rewritten; every other line of the profile keeps its layout, and each written
file is read back and compared with the intended record. A profile whose list
already holds `after` (or no longer holds `before`, for a removal) is left as
it is, so the script can run any number of times. A profile that holds neither
stops the run, because someone has changed the fact since.

apply.py reads the same file, so running an older batch again adds the
corrected fact and not the one it replaced.

Usage: python3 scripts/jurisdiction/correct_facts.py
"""
import json
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
TRIBES = ROOT / "content" / "tribes"
CORRECTIONS = ROOT / "research" / "jurisdiction" / "corrections.json"


def read_corrections() -> list[dict]:
    return json.loads(CORRECTIONS.read_text(encoding="utf-8"))


def profile_path(identifier: str) -> Path:
    return TRIBES / (identifier[0] if identifier[0].isalpha() else "_other") / f"{identifier}.yaml"


def item_ranges(lines: list[str], key: str) -> list[tuple[int, int]]:
    """The first and last (exclusive) line of each item of a top-level list."""
    start = next(index for index, line in enumerate(lines) if line.rstrip() == f"{key}:")
    end = next((index for index in range(start + 1, len(lines)) if re.match(r"[a-z_]+:", lines[index])), len(lines))
    marker = next(re.match(r" *- ", line).group() for line in lines[start + 1:end] if re.match(r" *- ", line))
    starts = [index for index in range(start + 1, end) if lines[index].startswith(marker)]
    return list(zip(starts, starts[1:] + [end]))


def field_lines(name: str, value, indent: str) -> list[str]:
    text = yaml.safe_dump({name: value}, allow_unicode=True, sort_keys=False, width=float("inf"))
    return [indent + line for line in text.splitlines(keepends=True)]


def rewrite_item(lines: list[str], before: dict, after: dict) -> list[str]:
    """The item's lines with the fields that differ written anew, in the order of `after`."""
    marker = re.match(r" *- ", lines[0]).group()
    indent = " " * len(marker)
    body = [indent + lines[0][len(marker):]] + lines[1:]
    starts = [index for index, line in enumerate(body) if re.match(rf"{indent}[a-z_]+:", line)]
    fields = {body[first].strip().split(":")[0]: body[first:last] for first, last in zip(starts, starts[1:] + [len(body)])}
    result = []
    for name, value in after.items():
        same = name in before and before[name] == value
        result += fields[name] if same else field_lines(name, value, indent)
    result[0] = marker + result[0][len(indent):]
    return result


def correct(path: Path, key: str, before: dict, after: dict | None) -> bool:
    """Change one fact of one profile; False when it was already corrected."""
    text = path.read_text(encoding="utf-8")
    record = yaml.safe_load(text)
    facts = record.get(key) or []
    if before not in facts:
        if after is None or after in facts:
            return False
        raise SystemExit(f"{path.name}: {key} holds neither the fact to correct nor its correction: {json.dumps(before, ensure_ascii=False)[:300]}")
    position = facts.index(before)
    lines = text.splitlines(keepends=True)
    first, last = item_ranges(lines, key)[position]
    lines[first:last] = [] if after is None else rewrite_item(lines[first:last], before, after)
    facts[position:position + 1] = [] if after is None else [after]
    written = "".join(lines)
    if yaml.safe_load(written) != record:
        raise SystemExit(f"{path.name}: written text does not match the intended record")
    path.write_text(written, encoding="utf-8")
    return True


def main() -> None:
    changed: set[str] = set()
    count = 0
    for entry in read_corrections():
        for identifier in entry["profiles"]:
            if correct(profile_path(identifier), entry["key"], entry["before"], entry["after"]):
                changed.add(identifier)
                count += 1
    print(f"{count} facts corrected in {len(changed)} profiles")


if __name__ == "__main__":
    main()
