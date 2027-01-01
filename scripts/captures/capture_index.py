"""
The capture index: one row for each file the project keeps, kept in order of its key.

The index is a folder of shards, research/capture-index/, one CSV for each first segment of the key: the row for
serial-set/oklahoma/12-a.pdf is in research/capture-index/serial-set.csv. A single research/capture-index.csv grew to
97 MB by Dec. 14, 2026, close to the 100 MiB a file GitHub will take, so it was split; the largest shard is about a tenth
of that. Each shard has the same header and its rows in key order.

Every script that writes the index writes it through write_rows, which puts each row in its shard and the rows of each
shard in key order. Rows that were once added at the end of the file put every open pull request that filed copies in
the same place, so each one that landed made the others conflict; in key order a new row goes beside its neighbors and
two filings rarely touch the same lines (Nov. 27, 2026). Every script that reads it reads it through read_rows. The site
reads the shards through site/src/lib/server/capture-index.ts, and the site tools that add rows
(site/tools/capture-index.mjs) keep the same shards and order.

  python3 scripts/captures/capture_index.py --check   fail when a row is in the wrong shard or out of key order, a key
                                                      repeats, the shards' headers differ, a shard nears GitHub's limit,
                                                      or the old single file is back
  python3 scripts/captures/capture_index.py --sort    put every row in its shard and in key order, changing nothing else
  python3 scripts/captures/capture_index.py --carry BASE BRANCH
                                                      put the rows a branch added, changed or removed in the old single
                                                      file (BRANCH, against the file it started from, BASE) into the shards
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from collections import defaultdict
from collections.abc import Iterable, Sequence
from itertools import pairwise
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
INDEX = REPO / "research" / "capture-index"
OLD_INDEX = REPO / "research" / "capture-index.csv"

FIELDS = [
    "key", "bytes", "sha256", "media_type", "topic", "title", "nations",
    "obtained", "link", "captured", "records", "record_kinds", "listed_in",
    "catalog", "derived_from", "rights", "redistribution", "keep_local", "orphan",
]

# GitHub refuses a file over 100 MiB and warns over 50 MiB. A shard past this size should be split further.
SHARD_LIMIT = 40 * 1024 * 1024
SHARD_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")

csv.field_size_limit(sys.maxsize)


def shard_name(key: str) -> str:
    """The shard a key's row belongs in: the key's first segment."""
    name = key.split("/", 1)[0]
    if not SHARD_NAME.fullmatch(name) or name in {".", ".."}:
        raise ValueError(f"capture index key {key!r} does not start with a folder name a shard can be named for")
    return name


def is_sharded(path: Path) -> bool:
    """A folder of shards, rather than a single CSV such as research/capture-orphans.csv."""
    return path.suffix != ".csv"


def shard_paths(folder: Path = INDEX) -> list[Path]:
    return sorted(folder.glob("*.csv")) if folder.is_dir() else []


def read_file(path: Path) -> tuple[list[str], list[dict]]:
    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        rows = list(reader)
        return list(reader.fieldnames or FIELDS), rows


def read_fieldnames(path: Path = INDEX) -> list[str]:
    """The index's columns, as its first shard (or the single file) gives them."""
    files = shard_paths(path) if is_sharded(path) else [path]
    if not files or not files[0].exists():
        return list(FIELDS)
    with files[0].open(encoding="utf-8", newline="") as handle:
        return next(csv.reader(handle), None) or list(FIELDS)


def read_rows(path: Path = INDEX) -> list[dict]:
    """Every row of the index, in key order. A path ending in .csv is read as a single file."""
    if not is_sharded(path):
        return read_file(path)[1]
    rows: list[dict] = []
    for shard in shard_paths(path):
        rows.extend(read_file(shard)[1])
    return in_key_order(rows)


def in_key_order(rows: Iterable[dict]) -> list[dict]:
    """The rows in order of their key, comparing keys character by character. Rows with the same key keep their order."""
    return sorted(rows, key=lambda row: row["key"])


def write_file(rows: Sequence[dict], fieldnames: Sequence[str], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(fieldnames), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def carry_holds(moved: dict[str, str]) -> int:
    """Give each text that has moved to a new key what research/capture-index-overrides.json says of its old one, such as a
    hold for privacy, which is found by key. The old key keeps its own, since its file stays in the bucket."""
    path = REPO / "research" / "capture-index-overrides.json"
    overrides = json.loads(path.read_text(encoding="utf-8"))
    carried = {new: overrides[old] for old, new in moved.items() if old in overrides and new not in overrides}
    if carried:
        path.write_text(json.dumps({**overrides, **carried}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return len(carried)


def write_rows(rows: Iterable[dict], fieldnames: Sequence[str] = FIELDS, path: Path = INDEX) -> list[dict]:
    """Write the whole index: each row in its shard, each shard in key order, and no shard left without rows. Gives back
    the rows in key order. A path ending in .csv is written as a single file in key order."""
    ordered = in_key_order(rows)
    if not is_sharded(path):
        write_file(ordered, fieldnames, path)
        return ordered
    shards: dict[str, list[dict]] = defaultdict(list)
    for row in ordered:
        shards[shard_name(row["key"])].append(row)
    path.mkdir(parents=True, exist_ok=True)
    for stale in shard_paths(path):
        if stale.stem not in shards:
            stale.unlink()
    for name, shard_rows in shards.items():
        write_file(shard_rows, fieldnames, path / f"{name}.csv")
    return ordered


def order_problems(rows: Sequence[dict]) -> list[str]:
    """Each place where a row's key does not come after the key of the row above it (rows counted from 1, below the header)."""
    problems = []
    for number, (above, row) in enumerate(pairwise(rows), start=2):
        if row["key"] == above["key"]:
            problems.append(f"row {number}: {row['key']} is listed twice")
        elif row["key"] < above["key"]:
            problems.append(f"row {number}: {row['key']} comes before {above['key']}")
    return problems


def shard_problems(folder: Path = INDEX) -> tuple[list[str], int]:
    """What is wrong with the shards, and how many rows they hold."""
    problems: list[str] = []
    if OLD_INDEX.exists() and folder == INDEX:
        problems.append(f"{OLD_INDEX.relative_to(REPO)} is back: the index is the folder {INDEX.relative_to(REPO)}/ now. "
                        "Carry its rows over with --carry (see the top of this script) and delete it.")
    shards = shard_paths(folder)
    if not shards:
        problems.append(f"no shards in {folder}")
    header = None
    total = 0
    for shard in shards:
        fieldnames, rows = read_file(shard)
        total += len(rows)
        where = shard.relative_to(REPO) if shard.is_relative_to(REPO) else shard
        if header is None:
            header = fieldnames
        elif fieldnames != header:
            problems.append(f"{where}: its header differs from {shards[0].name}'s")
        if "key" not in fieldnames:
            problems.append(f"{where}: no key column")
            continue
        if shard.stat().st_size > SHARD_LIMIT:
            problems.append(f"{where} is {shard.stat().st_size / 2**20:.1f} MiB, over the {SHARD_LIMIT // 2**20} MiB this "
                            "index allows a shard; split it by a deeper key segment in shard_name")
        for number, row in enumerate(rows, start=2):
            try:
                name = shard_name(row["key"])
            except ValueError as error:
                problems.append(f"{where} row {number}: {error}")
                continue
            if name != shard.stem:
                problems.append(f"{where} row {number}: {row['key']} belongs in {name}.csv")
        problems.extend(f"{where} {problem}" for problem in order_problems(rows))
    return problems, total


def carry(base: Path, branch: Path, folder: Path = INDEX) -> tuple[int, int]:
    """Apply a branch's changes to the old single-file index onto the shards: each row the branch added or changed
    replaces the shards' row with that key, and each key the branch removed is taken out. Rows the branch did not touch
    keep the shards' (newer) values. Gives back how many rows were put in and taken out."""
    before = {row["key"]: row for row in read_file(base)[1]}
    after = {row["key"]: row for row in read_file(branch)[1]}
    fieldnames = read_fieldnames(folder)
    changed = {key: row for key, row in after.items() if before.get(key) != row}
    removed = before.keys() - after.keys()
    rows = {row["key"]: row for row in read_rows(folder)}
    for key in removed:
        rows.pop(key, None)
    for key, row in changed.items():
        rows[key] = {field: row.get(field, "") for field in fieldnames}
    write_rows(rows.values(), fieldnames, folder)
    return len(changed), len(removed)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--check", action="store_true", help="fail when the shards are not in order (see above)")
    action.add_argument("--sort", action="store_true", help="put every row in its shard and in key order")
    action.add_argument("--carry", nargs=2, type=Path, metavar=("BASE", "BRANCH"),
                        help="carry a branch's changes to the old single file into the shards")
    parser.add_argument("--index", type=Path, default=INDEX,
                        help="the index: a folder of shards, or a single .csv file (default: research/capture-index/)")
    args = parser.parse_args()

    if args.carry:
        put, taken = carry(*args.carry, folder=args.index)
        print(f"{put} rows put in and {taken} taken out of {args.index.name}/")
        return
    if args.sort:
        fieldnames = read_fieldnames(args.index)
        rows = read_rows(args.index)
        write_rows(rows, fieldnames, args.index)
        print(f"{len(rows)} rows in key order in {args.index.name}")
        return
    if is_sharded(args.index):
        problems, total = shard_problems(args.index)
        count = f"{total} rows in {len(shard_paths(args.index))} shards"
    else:
        rows = read_file(args.index)[1]
        problems, count = order_problems(rows), f"{len(rows)} rows"
    if problems:
        shown = problems[:20]
        more = f"\n... and {len(problems) - len(shown)} more" if len(problems) > len(shown) else ""
        sys.exit(f"{args.index.name} is not in order:\n" + "\n".join(shown) + more
                 + "\nRun python3 scripts/captures/capture_index.py --sort to fix it.")
    print(f"{count}, each in key order and each key once")


if __name__ == "__main__":
    main()
