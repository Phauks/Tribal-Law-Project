#!/usr/bin/env python3
"""Give Interior Board of Indian Appeals decisions their whole docket number.

scripts/law/ibia_decisions.py used to stop reading a docket number before its last part, so "IBIA 12-058-1", the
petition to reconsider IBIA 12-058, was recorded as "IBIA 12-058", the earlier decision. This reads each decision's
own docket line from the source library and adds the part that was dropped. Running it twice changes nothing.

    python3 scripts/law/fix_board_docket_numbers.py [--check]
"""
from __future__ import annotations

import argparse
import re
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/library"))
from library import library_file  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", help="count the records that would change, and write nothing")
    check = parser.parse_args().check
    library = sqlite3.connect(f"file:{library_file()}?mode=ro", uri=True)
    changed = 0
    for path in sorted((ROOT / "content/sources").glob("*/*-ibia-*.yaml")):
        text = path.read_text(encoding="utf-8")
        number = re.search(r"(?m)^  number: IBIA (\d{2}-\d{1,4}(?:-[A-Z])?)$", text)
        stored = re.search(r"(?m)^  storage_key: (ibia-decisions/\S+)$", text)
        if not number or not stored:
            continue
        pages = library.execute("SELECT p.text FROM bucket_files b JOIN pages p USING (document_id) WHERE b.key = ? ORDER BY p.sequence LIMIT 4", (stored.group(1),))
        opening = "\n".join(page or "" for (page,) in pages)[:3500]
        whole = re.search(rf"Docket\s+No\.?\s*:?\s*(?:IBIA\s*)?({re.escape(number.group(1))}-\d{{1,2}})(?![\d-])", opening)
        if not whole:
            continue
        changed += 1
        if not check:
            path.write_text(text.replace(number.group(0), f"  number: IBIA {whole.group(1)}", 1), encoding="utf-8")
    print(f"{changed} decisions {'would get' if check else 'got'} their whole docket number")


if __name__ == "__main__":
    main()
