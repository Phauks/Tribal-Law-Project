#!/usr/bin/env python3
"""Our own reading of the served scans whose text is missing or rough, run on GitHub and written back by a session
(thread "Process the documents we already have", Dec. 4, 2026; Trevor: "process what documents we currently have";
on the Serial Set's re-read pages: "14.7% misread words is a lot").

Each page is read by scripts/law/ocr_vote.py read_page: tesseract on the page with the show-through removed and as
scanned, in the page's language, PaddleOCR (PP-OCRv6, through RapidOCR) as a second engine that also turns sideways
pages upright, and the scan's own text layer, voted word by word.

Two kinds of work, both listed in one request file:

  new-text       a served PDF with no text at all (text_coverage.py counts its records "scan only"), or whose text layer
                 holds only a notice page, as Google's scans do: every page is read, and the pages become the PDF's text, `<the PDF's key without .pdf>.txt`, as scan_texts.py
                 writes a text layer.
  replace-pages  a served PDF whose text (taken from its text layer by scan_texts.py) has rough pages, such as the
                 Serial Set pages in research/serial-set/pages-for-ocr.csv: only the listed pages are read, and a
                 page's new reading replaces the served one only when it is better (better()).

Steps:
  request   Write the request file: the scans, their pages and the shards they are split into.
  read      (GitHub, .github/workflows/ocr-scans.yml) Read one shard's scans. Each scan is fetched from the site
            (https://triballawproject.org/copies/<key>) and checked against its SHA-256; no secrets are used. Each
            scan's readings go to <out>/<key with / as __>.json.gz.
  write     (session, with the bucket's credentials) Write the readings into the served texts, add or update their
            capture index rows, and write a log of every page to research/ocr/.

Usage:
  python3 scripts/law/ocr_scans.py request --name 2026-12-04 [--scan-only] [--serial-set-pages research/serial-set/pages-for-ocr.csv]
                                           [--rough-texts research/reviews/2026-12-04-text-quality.csv] [--signature-pages 2] [--shards 40]
  python3 scripts/law/ocr_scans.py rerun --name 2026-12-04-rerun --request R1 [--request R2] --readings DIR [--readings DIR2]
  python3 scripts/law/ocr_scans.py read --request research/ocr-requests/2026-12-04.json --shard 3 --out readings [--workers 4]
  python3 scripts/law/ocr_scans.py write --request research/ocr-requests/2026-12-04.json --readings DIR [--dry-run]
"""
from __future__ import annotations

import argparse
import collections
import concurrent.futures
import csv
import datetime as dt
import gzip
import hashlib
import json
import os
import re
import sys
import tempfile
import time
import urllib.parse
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts" / "captures"))
sys.path.insert(0, str(REPO / "scripts" / "law"))
sys.path.insert(0, str(REPO / "scripts" / "review"))
import capture_index  # noqa: E402

TOOL = "scripts/law/ocr_scans.py"
SITE = "https://triballawproject.org/copies/"
REQUESTS = REPO / "research" / "ocr-requests"
# A new text with more than this share of misread words is not shown; the scan stays its only copy, and the log names it.
ROUGHEST = 0.35


def file_name(key: str) -> str:
    return key.replace("/", "__") + ".json.gz"


def page_count(pdf: Path) -> int:
    import ocr_vote
    return ocr_vote.page_count(pdf)


# request -------------------------------------------------------------------------------------------------------------

def scan_only_keys() -> list[str]:
    """The served PDFs of the records text_coverage.py counts as showing a scan only."""
    import text_coverage
    import yaml
    by_link, by_digest, scan_texts = text_coverage.served_copies()
    keys = set()
    for path in sorted((REPO / "content" / "sources").rglob("*.yaml")):
        record = yaml.load(path.read_text(encoding="utf-8"), Loader=text_coverage.LOADER)
        if not isinstance(record, dict) or "kind" not in record:
            continue
        if text_coverage.record_state(record, by_link, by_digest, scan_texts) != "scan":
            continue
        links = text_coverage.official_report_links(record) + [record.get("original_link") or "", (record.get("citation") or {}).get("URL") or ""]
        for link in links:
            matching = text_coverage.for_matching(link) if link else None
            if matching in by_link and by_link[matching][1] == "application/pdf":
                keys.add(by_link[matching][0])
        digest = ((record.get("file") or {}).get("checksum") or "").lower()
        if digest in by_digest and by_digest[digest][1] == "application/pdf":
            keys.add(by_digest[digest][0])
    return sorted(keys)


def rough_pages(path: str, rows: dict, share: float, spaced: float = 1.0) -> list[dict]:
    """For each text taken from a served scan that text_quality.py found rough (its share of misread words at least the
    given share, or its share of spaced-out letters, "c l a s s", at least the spaced share), the pages of the text
    rough the same way (50 or more words checked), to be read again."""
    import mirror_captures
    from word_check import misread, spaced_share
    s3, bucket = mirror_captures.client(), mirror_captures.bucket_name()
    wanted = []
    with open(path, encoding="utf-8", newline="") as handle:
        for entry in csv.DictReader(handle):
            row = rows.get(entry["key"])
            spaced_out = float(entry.get("spaced_letters_share") or 0) >= spaced
            if (row and row["derived_from"].lower().endswith(".pdf") and row["derived_from"] in rows
                    and ((int(entry["words_checked"]) >= 200 and float(entry["misread_share"]) >= share) or spaced_out)
                    and not row["derived_from"].startswith("serial-set/")):
                wanted.append(row)

    def pages_of(row: dict) -> dict | None:
        text = s3.get_object(Bucket=bucket, Key=row["key"])["Body"].read().decode("utf-8", errors="replace")
        pages = []
        for number, page in enumerate(text.split("\f"), 1):
            checked, bad, _ = misread(page)
            # A spaced-out page has few words of three letters to check, so it is judged by its letters.
            if (checked >= 50 and bad / checked >= share) or (len(page) >= 300 and spaced_share(page) >= spaced):
                pages.append(number)
        if not pages:
            return None
        pdf = rows[row["derived_from"]]
        return {"key": pdf["key"], "sha256": pdf["sha256"], "bytes": int(pdf["bytes"]), "work": "replace-pages", "pages": pages,
                "text": row["key"], "weight": len(pages) + int(pdf["bytes"]) // 5_000_000}

    with concurrent.futures.ThreadPoolExecutor(16) as pool:
        found = [scan for scan in pool.map(pages_of, wanted) if scan]
    return found


def signature_pages(rows: dict, marks: int) -> list[dict]:
    """The pages of served scan texts that hold signers (signature_page()), as replace-pages work: with marks, only the
    pages with that many of them."""
    import mirror_captures
    import ocr_vote
    s3, bucket = mirror_captures.client(), mirror_captures.bucket_name()

    def pages_of(row: dict) -> dict | None:
        text = s3.get_object(Bucket=bucket, Key=row["key"])["Body"].read().decode("utf-8", errors="replace")
        pages = [number for number, page in enumerate(text.split("\f"), 1)
                 if (ocr_vote.signers(page)[0] >= marks if marks else signature_page(page))]
        if not pages:
            return None
        pdf = rows[row["derived_from"]]
        return {"key": pdf["key"], "sha256": pdf["sha256"], "bytes": int(pdf["bytes"]), "work": "replace-pages", "pages": pages,
                "text": row["key"], "weight": len(pages) + int(pdf["bytes"]) // 5_000_000}

    wanted = [row for row in rows.values() if row["media_type"] == "text/plain" and row["derived_from"].lower().endswith(".pdf")
              and row["derived_from"] in rows and not re.match(r"federal-register/19|treaties/", row["key"])]
    with concurrent.futures.ThreadPoolExecutor(16) as pool:
        return [scan for scan in pool.map(pages_of, wanted) if scan]


def request(args: argparse.Namespace) -> None:
    rows = {row["key"]: row for row in capture_index.read_rows()}
    texts = {row["derived_from"]: row["key"] for row in rows.values() if row["derived_from"] and row["media_type"] == "text/plain"}
    scans = []
    counts = dict(json.loads(Path(args.page_counts).read_text())) if args.page_counts else {}
    if args.scan_only:
        for key in scan_only_keys():
            row = rows[key]
            # The weight is the pages to read (estimated from the size when not counted) plus one a 5 MB to fetch.
            pages = counts.get(key) or max(int(row["bytes"]) // 60_000, 1)
            scans.append({"key": key, "sha256": row["sha256"], "bytes": int(row["bytes"]), "work": "new-text", "pages": "all",
                          "weight": pages + int(row["bytes"]) // 5_000_000})
    if args.serial_set_pages:
        queue: dict[str, list[int]] = collections.defaultdict(list)
        with open(args.serial_set_pages, encoding="utf-8", newline="") as handle:
            for entry in csv.DictReader(handle):
                queue[entry["package"]].append(int(entry["page"]))
        for package, pages in sorted(queue.items()):
            key = f"serial-set/{package}.pdf"
            row = rows[key]
            scans.append({"key": key, "sha256": row["sha256"], "bytes": int(row["bytes"]), "work": "replace-pages",
                          "pages": sorted(pages), "text": texts.get(key, ""), "weight": len(pages) + int(row["bytes"]) // 5_000_000})
    if args.rough_texts:
        scans += rough_pages(args.rough_texts, rows, args.rough_share, args.spaced_share)
    if args.signature_pages is not None:
        scans += signature_pages(rows, args.signature_pages)
    save(args.name, scans, args.shards)


def save(name: str, scans: list[dict], count: int) -> None:
    """Write a request file, its scans split into shards: heaviest first, each to the lightest shard, so the shards
    end at about the same time."""
    shards: list[list[str]] = [[] for _ in range(min(count, len(scans)))]
    load = [0] * len(shards)
    for scan in sorted(scans, key=lambda item: -item["weight"]):
        lightest = load.index(min(load))
        shards[lightest].append(scan["key"])
        load[lightest] += scan["weight"]
    out = {"name": name, "made": dt.date.today().isoformat(), "made_by": TOOL, "scans": scans, "shards": shards}
    REQUESTS.mkdir(parents=True, exist_ok=True)
    path = REQUESTS / f"{name}.json"
    path.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({"request": str(path.relative_to(REPO)), "scans": len(scans), "shards": len(shards),
                      "new_text": sum(1 for scan in scans if scan["work"] == "new-text"),
                      "pages_to_replace": sum(len(scan["pages"]) for scan in scans if scan["work"] == "replace-pages")}))


def rerun(args: argparse.Namespace) -> None:
    """A request for the scans of earlier requests that have no reading yet (a shard that failed or ran out of time)."""
    scans, seen = [], set()
    for path in args.request:
        for scan in json.loads(Path(path).read_text(encoding="utf-8"))["scans"]:
            if scan["key"] not in seen and not any((Path(folder) / file_name(scan["key"])).exists() for folder in args.readings):
                scans.append(scan)
                seen.add(scan["key"])
    save(args.name, scans, args.shards)


# read ----------------------------------------------------------------------------------------------------------------

def fetch(key: str, digest: str, target: Path) -> None:
    """The scan from the site, checked against its SHA-256; tried four times."""
    for attempt in range(4):
        try:
            request_ = urllib.request.Request(SITE + urllib.parse.quote(key, safe="/"), headers={"User-Agent": "tribal-law-project-ocr/1.0"})
            hasher = hashlib.sha256()
            with urllib.request.urlopen(request_, timeout=300) as response, target.open("wb") as handle:
                while chunk := response.read(1 << 20):
                    hasher.update(chunk)
                    handle.write(chunk)
            if hasher.hexdigest() == digest:
                return
            raise ValueError(f"SHA-256 {hasher.hexdigest()} is not the index's {digest}")
        except Exception as error:  # a failed fetch is tried again, then named in the shard's log
            if attempt == 3:
                raise RuntimeError(f"could not fetch {key}: {error}") from error
            time.sleep(10 * (attempt + 1))


def read_one(args: tuple) -> tuple[int, dict]:
    pdf, page = args
    import ocr_vote
    with tempfile.TemporaryDirectory() as folder:
        layer = ocr_vote.layer_reading(Path(pdf), page)
        result = ocr_vote.read_page(Path(pdf), page, Path(folder), layer)
    del result["readings"]  # three times the text, and the page can be read again
    result["changes"] = len(result["changes"])
    result["unsettled"] = len(result["unsettled"])
    return page, result


def read(args: argparse.Namespace) -> None:
    os.environ.setdefault("OMP_NUM_THREADS", "1")
    plan = json.loads(Path(args.request).read_text(encoding="utf-8"))
    by_key = {scan["key"]: scan for scan in plan["scans"]}
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    log = (out / f"shard-{args.shard}.log").open("a", encoding="utf-8")
    for key in plan["shards"][args.shard]:
        scan = by_key[key]
        target = out / file_name(key)
        if target.exists():
            continue
        started = time.time()
        try:
            with tempfile.TemporaryDirectory() as folder:
                pdf = Path(folder) / "scan.pdf"
                if args.from_bucket:  # a session with the bucket's credentials, for a scan the deployed site does not serve yet
                    import mirror_captures
                    mirror_captures.client().download_file(mirror_captures.bucket_name(), key, str(pdf))
                    if hashlib.sha256(pdf.read_bytes()).hexdigest() != scan["sha256"]:
                        raise ValueError(f"the bucket's {key} is not the indexed file")
                else:
                    fetch(key, scan["sha256"], pdf)
                pages = list(range(1, page_count(pdf) + 1)) if scan["pages"] == "all" else scan["pages"]
                readings = {}
                with concurrent.futures.ProcessPoolExecutor(args.workers) as pool:
                    for page, result in pool.map(read_one, [(str(pdf), page) for page in pages], chunksize=2):
                        readings[page] = result
            target.write_bytes(gzip.compress(json.dumps({"key": key, "sha256": scan["sha256"], "work": scan["work"],
                                                         "read": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                                                         "pages": readings}, ensure_ascii=False).encode()))
            log.write(f"{key}\tok\t{len(pages)} pages\t{round(time.time() - started)} s\n")
        except Exception as error:  # one scan that cannot be read is named in the log; the shard goes on
            log.write(f"{key}\terror\t{type(error).__name__}: {error}\n")
        log.flush()
        print(f"{key} {round(time.time() - started)} s", flush=True)


# write ---------------------------------------------------------------------------------------------------------------

def signature_page(page: str) -> bool:
    """Whether a page holds signers' marks, or several names in small capitals misread."""
    import ocr_vote
    marks, uneven = ocr_vote.signers(page)
    return marks >= 2 or uneven >= 6


def good_words(text: str) -> int:
    """Words of four or more letters that are common English words: a count gibberish cannot pad, as it pads the count
    of words checked ("ona", "ais" and "ans" from a misread table are all in the word list)."""
    from wordfreq import zipf_frequency
    from word_check import checked_words
    return sum(1 for word in checked_words(text) if len(word) >= 4 and zipf_frequency(word, "en") >= 2.5)


def better(reading: dict, served: str | None = None) -> bool:
    """Whether our reading of a page should replace the served page: it has a smaller share of misread words and keeps
    at least 85% of the served page's common words (so a page is not cut short, and a table's headings are not lost
    for cleaner rows), or the served page is mostly gibberish (show-through, columns run together) and ours is not.
    On a page in a language the word lists lack (reading["voted"] false: a Dakota dictionary, Mvskoke laws), ours
    replaces the served page when it keeps nearly all its words and is no worse, because tesseract keeps the printed
    columns apart where the layer runs them together."""
    words, bad = reading["words"], reading["misread"]
    layer_words, layer_bad = reading["layer_words"], reading["layer_misread"]
    if served is not None:  # the served page, which may be an earlier OCR reading rather than the text layer
        from word_check import misread
        layer_words, layer_bad, _ = misread(served, reading["language"])
    share, layer_share = bad / max(words, 1), layer_bad / max(layer_words, 1)
    if not reading["voted"]:
        return words >= 0.9 * layer_words and share <= layer_share + 0.02
    if layer_words and layer_share >= 0.4 and share < 0.15:
        return True
    if served is not None and signature_page(served):
        # Signers' names are in capitals or in no word list, so the misread share cannot see them ("Mepicine WEAseL" for
        # "Medicine Weasel"): the new reading is taken when the rest of the page is as good and its capitals are no worse.
        import ocr_vote
        (marks, uneven), (new_marks, new_uneven) = ocr_vote.signers(served), ocr_vote.signers(reading["text"])
        if share <= layer_share + 0.01 and new_marks >= 0.8 * marks and new_uneven <= uneven and (
                good_words(reading["text"].lower()) >= 0.9 * good_words(served.lower())):  # in any case: "[seal.]" and "[SEAL.]" are one
            return True
    if served is not None:
        from word_check import spaced_share
        if spaced_share(served) >= 0.10 and spaced_share(reading["text"]) < 0.05:
            # The served page spaces out its letters ("c l a s s"), which the misread share cannot see.
            return good_words(reading["text"]) >= good_words(served)
        return share < layer_share and good_words(reading["text"]) >= 0.85 * good_words(served)
    return share < layer_share and words >= 0.8 * layer_words


def clean(text: str) -> str:
    import scan_texts
    return scan_texts.clean(text)


def write(args: argparse.Namespace) -> None:
    import mirror_captures
    import ocr_vote
    import scan_texts
    from word_check import misread
    plan = json.loads(Path(args.request).read_text(encoding="utf-8"))
    rows = capture_index.read_rows()
    by_key = {row["key"]: row for row in rows}
    keys = set(by_key)
    s3, bucket = (None, None) if args.dry_run else (mirror_captures.client(), mirror_captures.bucket_name())
    today = dt.date.today().isoformat()
    log_rows, counts = [], collections.Counter()
    measure = collections.Counter()
    moved: dict[str, str] = {}
    for scan in plan["scans"]:
        path = Path(args.readings) / file_name(scan["key"])
        if not path.exists():
            counts["not read"] += 1
            continue
        done = json.loads(gzip.decompress(path.read_bytes()))
        if done["sha256"] != by_key[scan["key"]]["sha256"]:
            counts["scan changed since read"] += 1
            continue
        pages = {int(page): reading for page, reading in done["pages"].items()}
        pdf = by_key[scan["key"]]
        if scan["work"] == "new-text":
            text = clean("\f".join(pages[number]["text"] for number in sorted(pages)))
            words, bad, _ = misread(text)
            if scan_texts.letters_per_page(text) < 20 or bad / max(words, 1) > ROUGHEST:
                counts["new text too thin or rough"] += 1
                log_rows.append([scan["key"], "all", "too thin or rough to show", words, bad, "", ""])
                continue
            # A text layer that held no reading (a Google scan's notice page) is replaced, under a new key as below.
            empty = scan_texts.text_key(scan["key"])
            empty = empty if by_key.get(empty, {}).get("derived_from") == scan["key"] else ""
            target = re.sub(r"\.txt$", f".ocr-{today}.txt", empty) if empty else scan_texts.text_key(scan["key"], keys)
            data = text.encode("utf-8")
            digest = hashlib.sha256(data).hexdigest()
            if not args.dry_run and not mirror_captures.store(s3, bucket, target, digest=digest, content_type="text/plain; charset=utf-8",
                                                              data=data, metadata={"records": pdf.get("records", "")[:1000]}):
                counts["upload check failed"] += 1
                continue
            row = {field: "" for field in capture_index.FIELDS}
            row.update({
                "key": target, "bytes": str(len(data)), "sha256": digest, "media_type": "text/plain", "topic": pdf["topic"],
                "title": f"{pdf['title'] or pdf['key']} (text from the scan)", "nations": pdf["nations"],
                "obtained": f"OCR of the served scan {pdf['key']} (tesseract and PaddleOCR, voted with the scan's text layer) by {TOOL}, {today}",
                "link": pdf["link"], "captured": today, "records": pdf["records"], "record_kinds": pdf["record_kinds"],
                "derived_from": pdf["key"], "rights": pdf["rights"], "redistribution": pdf["redistribution"], "keep_local": "no",
                "orphan": pdf["orphan"],
            })
            if empty:
                by_key[target] = by_key.pop(empty)
                moved[empty] = target
            if target in by_key:
                by_key[target].update(row)
            else:
                rows.append(row)
                by_key[target] = row
                keys.add(target)
            counts["new texts"] += 1
            measure["new_words"] += words
            measure["new_misread"] += bad
            log_rows.append([scan["key"], "all", "new text", words, bad, "", ""])
            continue
        # replace-pages
        text_key = scan.get("text") or scan_texts.text_key(scan["key"])
        if text_key not in by_key:
            counts["no served text"] += 1
            continue
        served = (s3.get_object(Bucket=bucket, Key=text_key)["Body"].read().decode("utf-8") if not args.dry_run
                  else None)
        served_pages = served.rstrip("\n").split("\f") if served is not None else None
        replaced = []
        for number, reading in sorted(pages.items()):
            served_page = served_pages[number - 1] if served_pages is not None and number <= len(served_pages) else None
            keep = better(reading, served_page)
            if served_page is not None:
                was_words, was_bad, _ = misread(served_page, reading["language"])
            else:
                was_words, was_bad = reading["layer_words"], reading["layer_misread"]
            measure["layer_words"] += was_words
            measure["layer_misread"] += was_bad
            measure["final_words"] += reading["words"] if keep else was_words
            measure["final_misread"] += reading["misread"] if keep else was_bad
            log_rows.append([scan["key"], number, "replaced" if keep else "kept the served text", reading["words"], reading["misread"],
                             was_words, was_bad])
            if keep and served_pages is not None and number <= len(served_pages):
                served_pages[number - 1], lost = ocr_vote.with_lost_signers(reading["text"], served_page)
                counts["signers put back"] += len(lost)
                replaced.append(number)
            elif keep:
                replaced.append(number)
        counts["pages replaced"] += len(replaced)
        counts["pages kept"] += len(pages) - len(replaced)
        if not replaced or args.dry_run:
            continue
        text = ocr_vote.with_nations_names(clean("\f".join(served_pages)))
        data = text.encode("utf-8")
        digest = hashlib.sha256(data).hexdigest()
        # The mended text goes to a new key, and the index row moves to it. The site serves a bucket file only while it
        # matches the index it was built with, so replacing the file under its old key would hide the text until the
        # next deploy; the old file stays in the bucket as it was.
        new_key = re.sub(r"(\.ocr-\d{4}-\d{2}-\d{2})?\.txt$", f".ocr-{today}.txt", text_key)
        if not mirror_captures.store(s3, bucket, new_key, digest=digest, content_type="text/plain; charset=utf-8", data=data,
                                     metadata={"records": by_key[text_key].get("records", "")[:1000]}):
            counts["upload check failed"] += 1
            continue
        row = by_key.pop(text_key)
        note = f"; {len(replaced)} pages re-read by our OCR (tesseract and PaddleOCR, voted with the text layer) by {TOOL}, {today}"
        row.update({"key": new_key, "bytes": str(len(data)), "sha256": digest, "obtained": row["obtained"].split("; ")[0] + note})
        by_key[new_key] = row
        moved[text_key] = new_key
        counts["texts updated"] += 1
    if not args.dry_run:
        capture_index.write_rows(rows)
        capture_index.carry_holds(moved)
    log = REPO / "research" / "ocr" / f"{plan['name']}-pages.csv"
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["key", "page", "outcome", "ocr_words", "ocr_misread", "served_words", "served_misread"])
        writer.writerows(log_rows)
    shares = {{"layer": "served before", "final": "served after", "new": "new texts"}[name]: round(measure[f"{name}_misread"] / max(measure[f"{name}_words"], 1), 4)
              for name in ("layer", "final", "new")}
    print(json.dumps({**counts, "misread_share": shares}))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    one = sub.add_parser("request")
    one.add_argument("--name", required=True)
    one.add_argument("--scan-only", action="store_true")
    one.add_argument("--serial-set-pages")
    one.add_argument("--shards", type=int, default=40)
    one.add_argument("--rough-texts", help="text_quality.py output: the rough texts taken from served scans, read again page by page")
    one.add_argument("--rough-share", type=float, default=0.05, help="share of misread words that makes a text, and a page, rough")
    one.add_argument("--spaced-share", type=float, default=1.0, help="share of spaced-out single letters that makes a text, and a page, rough")
    one.add_argument("--signature-pages", type=int, metavar="MARKS", help="pages with signers: with at least this many marks, or 0 for these and pages with misread small capitals")
    one.add_argument("--page-counts", help="JSON list of [key, pages] for the scan-only PDFs, to weigh the shards")
    again = sub.add_parser("rerun")
    again.add_argument("--name", required=True)
    again.add_argument("--request", action="append", required=True)
    again.add_argument("--readings", action="append", required=True)
    again.add_argument("--shards", type=int, default=40)
    two = sub.add_parser("read")
    two.add_argument("--request", required=True)
    two.add_argument("--shard", type=int, required=True)
    two.add_argument("--out", required=True)
    two.add_argument("--workers", type=int, default=os.cpu_count() or 2)
    two.add_argument("--from-bucket", action="store_true", help="read the scans from the bucket (needs its credentials), not the site")
    three = sub.add_parser("write")
    three.add_argument("--request", required=True)
    three.add_argument("--readings", required=True)
    three.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    {"request": request, "rerun": rerun, "read": read, "write": write}[args.command](args)


if __name__ == "__main__":
    main()
