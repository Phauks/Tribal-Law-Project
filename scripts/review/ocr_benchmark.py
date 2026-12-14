#!/usr/bin/env python3
"""Re-reads the OCR benchmark pages with scripts/law/ocr_vote.py read_page and scores each reading with word_check.py
(thread "Improve OCR and lower processing cost", Dec. 13, 2026; Trevor: "we need to improve our OCR before we run
through everything").

The benchmark (research/ocr/benchmark/2026-12-13-pages.csv) is 50 pages drawn at random from the pages our Dec. 4-5,
2026 OCR pass still read with more than 10% of words misread, by collection: 26 Serial Set, 5 congressional hearings,
5 Federal Register notices, 4 historic nation laws, 4 constitutions, 3 Indian Claims Commission decisions, 3 GovInfo
Federal Register issues. Each page has a kind, from a look at the page: 28 are real failures (tables with dotted
leaders, sideways pages, faint or low-resolution print, handwriting); the rest are pages the measure cannot judge
(Native-language text, Spanish, lists of names, a map). Run any change to the reader against it and compare the
totals by kind with the csv's earlier columns.

Each scan is fetched from the site's own copies (https://triballawproject.org/copies/<key>), as the OCR job does.

Usage:
  python3 scripts/review/ocr_benchmark.py [--pages research/ocr/benchmark/2026-12-13-pages.csv] [--workers 4] [--out DIR]
"""
from __future__ import annotations

import argparse
import collections
import concurrent.futures
import csv
import json
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts" / "law"))
sys.path.insert(0, str(REPO / "scripts" / "review"))
SITE = "https://triballawproject.org/copies/"


def one(row: dict) -> dict:
    import ocr_vote
    with tempfile.TemporaryDirectory() as folder:
        whole, page = Path(folder) / "scan.pdf", Path(folder) / "page.pdf"
        request = urllib.request.Request(SITE + urllib.parse.quote(row["key"]), headers={"User-Agent": "tribal-law-project-ocr-benchmark"})
        with urllib.request.urlopen(request, timeout=300) as response, open(whole, "wb") as out:
            while chunk := response.read(1 << 20):
                out.write(chunk)
        subprocess.run(["pdfseparate", "-f", row["page"], "-l", row["page"], str(whole), str(page)], check=True)
        layer = ocr_vote.layer_reading(page, 1)
        started = time.time()
        result = ocr_vote.read_page(page, 1, Path(folder), layer)
    return {**row, "words": result["words"], "misread": result["misread"], "base": result["base"],
            "seconds": round(time.time() - started, 1), "text": result["text"]}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--pages", default=str(REPO / "research" / "ocr" / "benchmark" / "2026-12-13-pages.csv"))
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--out", help="folder for each page's text and a results.json")
    args = parser.parse_args()
    rows = list(csv.DictReader(open(args.pages, encoding="utf-8")))
    with concurrent.futures.ProcessPoolExecutor(args.workers) as pool:
        results = list(pool.map(one, rows))
    totals: dict = collections.defaultdict(lambda: collections.Counter())
    for result in results:
        kind = "not a failure" if result["kind"].startswith("not a failure") else result["kind"]
        for name in ("words", "misread", "earlier_words", "earlier_misread", "seconds"):
            totals[kind][name] += float(result[name])
    for kind, total in sorted(totals.items()):
        earlier = total["earlier_misread"] / max(total["earlier_words"], 1)
        now = total["misread"] / max(total["words"], 1)
        print(f"{kind:55s} misread {earlier:6.1%} -> {now:6.1%}   well-read words {total['earlier_words'] - total['earlier_misread']:.0f} -> {total['words'] - total['misread']:.0f}")
    print(f"seconds a page (one core each): {sum(result['seconds'] for result in results) / len(results):.1f}")
    if args.out:
        out = Path(args.out)
        out.mkdir(parents=True, exist_ok=True)
        for index, result in enumerate(results):
            (out / f"{index:02d}.txt").write_text(result.pop("text"), encoding="utf-8")
        (out / "results.json").write_text(json.dumps(results, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
