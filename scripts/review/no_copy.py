#!/usr/bin/env python3
"""The records whose page has no copy to show, with why (thread "Put full document text on the site", Nov. 28, 2026;
Trevor: "for the no copy now, want to verify that we cannot host anything else of these types").

It takes the records scripts/review/text_coverage.py counts as "none" and writes, for each one, its kind, its rights
(whether the record says we may share it), where its link points and whether that link is a file. The reason column
sorts them: "may not share" (third-party work), "no link", or "shareable, not fetched", which is the list to fetch.

Usage:
  python3 scripts/review/no_copy.py --out research/reviews/2026-11-28-records-with-no-copy.csv
"""
from __future__ import annotations

import argparse
import collections
import csv
import re
import sys
from pathlib import Path
from urllib.parse import urlparse

import yaml

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts" / "review"))
import text_coverage  # noqa: E402

LOADER = getattr(yaml, "CSafeLoader", yaml.SafeLoader)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    by_link, by_digest, scan_texts = text_coverage.served_copies()
    rows = []
    for path in sorted((REPO / "content" / "sources").rglob("*.yaml")):
        try:
            record = yaml.load(path.read_text(encoding="utf-8"), Loader=LOADER)
        except yaml.YAMLError:
            continue
        if not isinstance(record, dict) or "kind" not in record:
            continue
        if text_coverage.record_state(record, by_link, by_digest, scan_texts) != "none":
            continue
        rights = record.get("rights") or {}
        link = record.get("original_link") or (record.get("citation") or {}).get("URL") or ""
        host = urlparse(link).netloc.lower().removeprefix("www.") if link else ""
        shareable = rights.get("redistribution") is True
        reason = "no link" if not link else "shareable, not fetched" if shareable else "may not share" if rights.get("redistribution") is False else "rights not set"
        rows.append([record["key"], text_coverage.group_of(record), reason, rights.get("basis", ""), host,
                     "yes" if re.search(r"\.pdf(\?|$)", link, re.I) else "", link])
    rows.sort(key=lambda row: (row[1], row[2], row[4], row[0]))
    with open(args.out, "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["key", "page_type", "reason", "rights_basis", "link_host", "link_is_pdf", "link"])
        writer.writerows(rows)
    table = collections.defaultdict(collections.Counter)
    for row in rows:
        table[row[1]][row[2]] += 1
    reasons = ["shareable, not fetched", "rights not set", "may not share", "no link"]
    print("| Page type | No copy | " + " | ".join(reasons) + " |\n|---|---:|" + "---:|" * len(reasons))
    for group, counts in sorted(table.items(), key=lambda item: -sum(item[1].values())):
        print(f"| {group} | {sum(counts.values()):,} | " + " | ".join(f"{counts[r]:,}" for r in reasons) + " |")
    hosts = collections.Counter((row[1], row[4]) for row in rows if row[2] in ("shareable, not fetched", "rights not set"))
    print("\nTop hosts to fetch from (page type, host, records):")
    for (group, host), count in hosts.most_common(25):
        print(f"  {group} | {host or '-'} | {count:,}")


if __name__ == "__main__":
    main()
