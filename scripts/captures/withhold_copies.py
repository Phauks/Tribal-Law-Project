#!/usr/bin/env python3
"""Stop the website from serving stored copies, keeping the stored files.

For each key, sets "redistribution": "no" and a rights note in
research/capture-index-overrides.json, and updates the same rows of the
capture index, with the text extracts made from them. The website stops
serving a copy at the next deploy. Nothing in the bucket is changed.

To serve a copy again, remove its key from the overrides and run
scripts/captures/mirror_captures.py index.

Usage:
  python3 scripts/captures/withhold_copies.py KEY [KEY ...] [--note TEXT]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import capture_index  # noqa: E402
import check_saved_pages  # noqa: E402

NOTE = "Not served until a replacement copy is ready."


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("keys", nargs="+")
    parser.add_argument("--note", default=NOTE)
    args = parser.parse_args()

    rows = capture_index.read_rows()
    known = {row["key"] for row in rows}
    missing = [key for key in args.keys if key not in known]
    if missing:
        sys.exit("Not in the capture index: " + ", ".join(missing))

    # An extract has its own override, so a later index run cannot serve it alone.
    keys = [row["key"] for row in rows if row["key"] in args.keys or row["derived_from"] in args.keys]
    path = check_saved_pages.OVERRIDES
    overrides = json.loads(path.read_text(encoding="utf-8"))
    for key in keys:
        overrides[key] = {**overrides.get(key, {}), "redistribution": "no", "rights": args.note}
    path.write_text(json.dumps(overrides, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    check_saved_pages.apply_to_index(rows, {key: ("no", args.note) for key in keys})
    print(f"Withheld {len(keys)} stored files: " + ", ".join(keys))


if __name__ == "__main__":
    main()
