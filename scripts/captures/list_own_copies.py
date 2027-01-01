#!/usr/bin/env python3
"""List this site's own public copy as a record's archive, once it is shown to be the record's file.

The Wayback Machine refuses some addresses and limits how fast it takes new ones, so a corrected record can wait weeks for a capture that
scripts/lint_records.py asks for. Where the site already serves its own copy of the source, that copy is an archive too (service
project-r2, as the Serial Set records have it). For each record key given, this downloads the copy a reader gets, at
https://triballawproject.org/copies/<storage key>, and adds it to the record's archives only when its SHA-256 is the checksum the record
gives. The date is the day the copy was stored (research/capture-index). A record that already has an archive is left as it is.

Usage: python3 scripts/captures/list_own_copies.py KEYS.txt   (one record key a line; prints the records it could not do)
"""
from __future__ import annotations

import concurrent.futures
import hashlib
import re
import subprocess
import sys
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/captures"))
import capture_index  # noqa: E402

COPIES = "https://triballawproject.org/copies/"


def check(path: Path, stored: dict[str, str]) -> str:
    """Add the copy to one record. Returns what stopped it, or nothing."""
    record = path.read_text(encoding="utf-8")
    if re.search(r"^archives:\n- ", record, re.M):
        return ""
    block = re.search(r"^file:\n((?:  .*\n)+)", record, re.M)
    if not block:
        return "no stored file"
    key = re.search(r"^  storage_key: ['\"]?(.+?)['\"]?$", block[1], re.M)[1]
    checksum = re.search(r"^  checksum: ['\"]?([0-9a-f]{64})", block[1], re.M)[1]
    if key not in stored:
        return "not in the capture index"
    link = COPIES + urllib.parse.quote(key)
    got = subprocess.run(["curl", "-sSf", "-m", "110", "--retry", "2", link], capture_output=True, check=False)
    if got.returncode:
        return f"not served: {got.stderr.decode().strip()}"
    if hashlib.sha256(got.stdout).hexdigest() != checksum:
        return "the served copy is not the record's file"
    entry = f"archives:\n- service: project-r2\n  link: {link}\n  captured: '{stored[key]}'\n"
    record = re.sub(r"^archives: \[\]\n", "", record, flags=re.M)
    path.write_text(record + entry, encoding="utf-8")
    return ""


def main() -> None:
    keys = Path(sys.argv[1]).read_text(encoding="utf-8").split()
    stored = {row["key"]: row["captured"][:10] for row in capture_index.read_rows()}
    paths = [next((ROOT / "content/sources").glob(f"{key[0]}/{key}.yaml")) for key in keys]
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        stopped = [(key, why) for key, why in zip(keys, pool.map(lambda path: check(path, stored), paths)) if why]
    print(f"{len(keys) - len(stopped)} of {len(keys)} records have an archive")
    for key, why in stopped:
        print(key, why, sep="\t")


if __name__ == "__main__":
    main()
