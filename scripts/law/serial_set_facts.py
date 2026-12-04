#!/usr/bin/env python3
"""What is inside each Serial Set document, found by rules alone (thread "Put full document text on the site",
Nov. 28, 2026; Trevor: "get serial set processing running, but defer all model level processing to next week").

This is steps 1 to 3 of the Serial Set processing plan (the project's Claude Doc "Serial Set processing plan"). It
reads the text stored beside each scan (scripts/law/scan_texts.py) and writes, for each document:

  pages      for each page, its words checked and its share of misread words (the measure in
             scripts/review/text_quality.py); a page with 50 or more words checked and 10% or more misread goes
             on the list for our own OCR (scripts/law/ocr_vote.py)
  parts      the headings that open a part of a volume ("REPORT OF THE AGENT FOR ...", "LETTER FROM ...",
             "No. 12."), with their page: a line mostly in capitals that starts with one of those words
  peoples    each Native people the text names by a word from the nations' own names (content/tribes/), with the
             pages; a historic name ("Sioux") can stand for several of today's nations, so the word is kept and the
             nations whose names hold it are listed as candidates, not as matches
  nations    the nations named by a whole name of theirs (scripts/law/nation_names.py)
  statutes   citations to the Statutes at Large ("10 Stat. 1109", "vol. 7, p. 156")
  treaties   mentions of a treaty with a full date ("treaty of September 29, 1837"), linked to the treaty records
             on the site with that date

Nothing here is a model's reading: every fact is a rule's match, to be checked (models read the parts next week).

Usage:
  python3 scripts/law/serial_set_facts.py scan --work DIR [--workers 16] [--limit N]
  python3 scripts/law/serial_set_facts.py summary --work DIR --out research/serial-set

The pages listed in pages-for-ocr.csv are read again with our own OCR by scripts/law/ocr_scans.py (Dec. 4, 2026; it
replaced this script's first "ocr" step), which writes the better readings into the served texts.
"""
from __future__ import annotations

import argparse
import collections
import concurrent.futures
import csv
import datetime as dt
import gzip
import json
import re
import sys
from pathlib import Path

import yaml
from wordfreq import zipf_frequency

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts" / "captures"))
sys.path.insert(0, str(REPO / "scripts" / "law"))
sys.path.insert(0, str(REPO / "scripts" / "review"))
import capture_index  # noqa: E402
import mirror_captures  # noqa: E402
import word_check  # noqa: E402

LOADER = getattr(yaml, "CSafeLoader", yaml.SafeLoader)
WORD = re.compile(r"[A-Za-z]+")
HEADING = re.compile(r"^\s*(?:No\.\s*\d+[a-z]?\.|(?:REPORTS?|LETTERS?|MEMORIAL|MESSAGE|STATEMENT|PETITION|RESOLUTION|"
                     r"CORRESPONDENCE|TREATY|ARTICLES?|AGREEMENT|COPY|EXTRACT|ABSTRACT|SCHEDULE|ESTIMATE|CENSUS|"
                     r"TABLE|LIST|MINUTES|PROCEEDINGS|JOURNAL)\b[^\n]{0,150})$", re.M)
STATUTE = re.compile(r"\b(\d{1,2})\s+Stat(?:utes)?\.?,?\s*(?:at\s+Large,?\s*)?(?:p\.|page)?\s*(\d{1,4})\b"
                     r"|\bvol(?:ume|\.)\s*(\d{1,2}),?\s*(?:of\s+the\s+)?(?:Statutes\s+at\s+Large,?\s*)?p(?:age|\.)\s*(\d{1,4})\b", re.I)
MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December"
TREATY = re.compile(rf"\btreat(?:y|ies)\b[^.;]{{0,160}}?\b({MONTHS})\s+(\d{{1,2}})(?:st|d|nd|rd|th)?,?\s+(1[78]\d\d)\b", re.I)
COMMON = {"band", "nation", "tribe", "indians", "river", "lake", "creek", "mountain", "valley", "grand", "little", "big", "upper",
          "lower", "north", "south", "east", "west", "northern", "southern", "eastern", "western", "san", "santa", "saint", "fort",
          "point", "island", "rock", "red", "white", "black", "mission", "village", "united", "confederated", "tribes", "county"}


def peoples_words() -> dict[str, list[str]]:
    """Each distinctive word in the nations' names ("Menominee", "Sioux"), with the nations whose names hold it."""
    by_word: dict[str, set[str]] = collections.defaultdict(set)
    for path in sorted((REPO / "content" / "tribes").rglob("*.yaml")):
        record = yaml.load(path.read_text(encoding="utf-8"), Loader=LOADER) or {}
        if not record.get("id") or record.get("entity_type", "native-nation") != "native-nation":
            continue
        names = record.get("names") or {}
        found = [names.get("official", "")]
        for field in ("alternate", "former", "self_designation"):
            found += [entry.get("name", "") if isinstance(entry, dict) else str(entry) for entry in names.get(field) or []]
        for name in found:
            for word in WORD.findall(name or ""):
                low = word.lower()
                if word[0].isupper() and len(word) >= 4 and low not in COMMON and zipf_frequency(low, "en") < 3.2:
                    by_word[word.capitalize()].add(record["id"])
    return {word: sorted(nations) for word, nations in by_word.items()}


def treaty_dates() -> dict[str, list[str]]:
    dates: dict[str, list[str]] = collections.defaultdict(list)
    for path in sorted((REPO / "content" / "sources").rglob("*.yaml")):
        text = path.read_text(encoding="utf-8")
        if "type: treaty" not in text:
            continue
        record = yaml.load(text, Loader=LOADER) or {}
        parts = ((((record.get("citation") or {}).get("issued") or {}).get("date-parts")) or [[]])[0]
        if (record.get("citation") or {}).get("type") == "treaty" and len(parts) == 3:
            dates[f"{parts[0]:04d}-{parts[1]:02d}-{parts[2]:02d}"].append(record["key"])
    return dates


def misread(page: str) -> tuple[int, int]:
    """Words checked and misread, by scripts/review/word_check.py (language-aware, line-end splits joined)."""
    checked, bad, _ = word_check.misread(page)
    return checked, bad


def facts(text: str, peoples: dict, people_pattern: re.Pattern, names, dates: dict) -> dict:
    pages = text.split("\f")
    out = {"pages": [], "parts": [], "peoples": collections.defaultdict(list), "statutes": collections.Counter(), "treaties": [], "nations": set()}
    for number, page in enumerate(pages, 1):
        checked, bad = misread(page)
        out["pages"].append([checked, bad])
        for match in HEADING.finditer(page):
            line = match.group(0).strip()
            letters = [c for c in line if c.isalpha()]
            if len(letters) >= 10 and " " in line and sum(c.isupper() for c in letters) / len(letters) >= 0.6:
                out["parts"].append({"page": number, "heading": re.sub(r"\s+", " ", line)[:160]})
        for word in set(people_pattern.findall(page)):
            out["peoples"][word[:-1] if word.endswith("s") and word[:-1] in peoples else word].append(number)
        for match in STATUTE.finditer(page):
            volume, at = (match.group(1), match.group(2)) if match.group(1) else (match.group(3), match.group(4))
            if 1 <= int(volume) <= 30:
                out["statutes"][f"{int(volume)} Stat. {int(at)}"] += 1
        for match in TREATY.finditer(page):
            month = MONTHS.split("|").index(match.group(1).capitalize()) + 1
            when = f"{match.group(3)}-{month:02d}-{int(match.group(2)):02d}"
            out["treaties"].append({"page": number, "date": when, "records": dates.get(when, [])})
        if names is not None and len(page) < 20000:
            out["nations"].update(names.find(page))
    peoples_out = {word: {"pages": pages_of, "candidates": peoples.get(word, [])} for word, pages_of in sorted(out["peoples"].items())}
    return {"page_count": len(pages), "pages": out["pages"], "parts": out["parts"], "peoples": peoples_out,
            "statutes": dict(out["statutes"].most_common()), "treaties": out["treaties"], "nations": sorted(out["nations"])}


def scan(args: argparse.Namespace) -> None:
    work = Path(args.work)
    (work / "docs").mkdir(parents=True, exist_ok=True)
    rows = [row for row in capture_index.read_rows() if row["derived_from"].startswith("serial-set/") and row["media_type"] == "text/plain"]
    todo = [row for row in rows if not (work / "docs" / f"{Path(row['derived_from']).stem}.json.gz").exists()]
    if args.limit:
        todo = todo[: args.limit]
    print(f"{len(todo)} of {len(rows)} texts to read", file=sys.stderr)
    with concurrent.futures.ProcessPoolExecutor(args.workers, initializer=start) as pool:
        done = 0
        for future in concurrent.futures.as_completed([pool.submit(one, row, str(work)) for row in todo]):
            try:
                future.result()
            except Exception as error:  # a text that cannot be read is named and left for the next run
                print(f"unread: {type(error).__name__}: {error}", file=sys.stderr)
            done += 1
            if done % 250 == 0:
                print(f"  {done}/{len(todo)}", file=sys.stderr)


STATE: dict = {}


def start() -> None:
    """Each worker process loads the name lists and its own bucket client once."""
    from nation_names import NationNames
    STATE["peoples"] = peoples_words()
    STATE["pattern"] = re.compile(r"\b(" + "|".join(sorted((re.escape(word) for word in STATE["peoples"]), key=len, reverse=True)) + r")s?\b")
    STATE["names"] = NationNames()
    STATE["dates"] = treaty_dates()
    STATE["s3"], STATE["bucket"] = mirror_captures.client(), mirror_captures.bucket_name()


def one(row: dict, work: str) -> str:
    body = STATE["s3"].get_object(Bucket=STATE["bucket"], Key=row["key"])["Body"].read().decode("utf-8", errors="replace")
    result = {"package": Path(row["derived_from"]).stem, "scan": row["derived_from"], "text": row["key"],
              **facts(body, STATE["peoples"], STATE["pattern"], STATE["names"], STATE["dates"]), "read": dt.date.today().isoformat()}
    (Path(work) / "docs" / f"{result['package']}.json.gz").write_bytes(gzip.compress(json.dumps(result, ensure_ascii=False).encode()))
    return result["package"]


def summary(args: argparse.Namespace) -> None:
    work, out = Path(args.work), Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    documents, queue = [], []
    peoples_total: collections.Counter = collections.Counter()
    for path in sorted((work / "docs").glob("*.json.gz")):
        doc = json.loads(gzip.decompress(path.read_bytes()))
        bad = [number for number, (checked, wrong) in enumerate(doc["pages"], 1) if checked >= 50 and wrong / checked >= 0.10]
        queue += [(doc["package"], number) for number in bad]
        for word, found in doc["peoples"].items():
            peoples_total[word] += 1
        top = sorted(doc["peoples"].items(), key=lambda item: -len(item[1]["pages"]))[:8]
        documents.append([doc["package"], doc["page_count"], len(bad), len(doc["parts"]), ";".join(word for word, _ in top),
                          ";".join(doc["nations"]), len(doc["statutes"]), ";".join(sorted({t["date"] for t in doc["treaties"]})),
                          ";".join(sorted({key for t in doc["treaties"] for key in t["records"]}))])
    with (out / "documents.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["package", "pages", "pages_for_ocr", "parts_found", "peoples_most_named", "nations_named_in_full",
                         "statute_citations", "treaty_dates_mentioned", "treaty_records_linked"])
        writer.writerows(documents)
    with (out / "pages-for-ocr.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["package", "page"])
        writer.writerows(queue)
    with (out / "peoples-named.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["word", "documents"])
        writer.writerows(peoples_total.most_common())
    pages = sum(row[1] for row in documents)
    print(json.dumps({"documents": len(documents), "pages": pages, "pages_for_ocr": len(queue),
                      "parts_found": sum(row[3] for row in documents),
                      "documents_with_treaty_link": sum(1 for row in documents if row[8])}))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    one = sub.add_parser("scan")
    one.add_argument("--work", required=True)
    one.add_argument("--workers", type=int, default=4)
    one.add_argument("--limit", type=int, default=0)
    two = sub.add_parser("summary")
    two.add_argument("--work", required=True)
    two.add_argument("--out", required=True)
    args = parser.parse_args()
    {"scan": scan, "summary": summary}[args.command](args)


if __name__ == "__main__":
    main()
