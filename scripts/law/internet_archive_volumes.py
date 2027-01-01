#!/usr/bin/env python3
"""Volumes the project collects from the Internet Archive: one script for every collection that is a reviewed list of
scanned items (Trevor, Jan. 1, 2027, on the eleven new sources: "We should attempt to get all of these").

Each collection has a folder, research/acquisition/<collection>/, with two files:
  selection.csv  One row per item looked at, with the decision (take or skip) and why, and for an item taken the facts
                 its record states. A script proposes it and a person or an assistant reads it; this script only
                 carries it out.
  manifest.csv   One row per item taken: address, status, size and SHA-256 (the acquisition playbook's columns).

The PDFs are stored unchanged at <collection>/<item>.pdf, checked against the MD5 in the Internet Archive's own file
list. The words already in the PDF (the Archive's OCR) are stored beside each one as <item>.txt, one page per form
feed, as scripts/law/scan_texts.py does for every served scan. Whether the site serves a file is the selection's
`redistribution` column: yes only when its copyright has ended or never existed.

A collection can also hold files from another website. Such a row fills in two more columns: `url`, the file's own address,
and `page`, the page that links to it. Its item is then a name of our own, and there is no MD5 to check it against.

Steps:
  fetch    Download, check and store each item taken, with its text. Safe to run again: it skips what is done.
  index    Add the stored files to the capture index, and their page counts to research/copy-pages.csv.
  records  Write one Unverified source record for each item that is stored.

Usage:
  python3 scripts/law/internet_archive_volumes.py fetch --collection congressional-hearings --work DIR [--workers 4]
  python3 scripts/law/internet_archive_volumes.py index | records --collection congressional-hearings
"""
from __future__ import annotations

import argparse
import concurrent.futures
import csv
import datetime as dt
import hashlib
import json
import subprocess
import sys
import threading
import time
import unicodedata
from pathlib import Path
from urllib.parse import quote, urlsplit

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/captures"))
sys.path.insert(0, str(ROOT / "scripts/law"))
import capture_index  # noqa: E402
import mirror_captures  # noqa: E402
import scan_texts  # noqa: E402

SCRIPT = "scripts/law/internet_archive_volumes.py"
AGENT = "TribalLawProject/1.0 (research archive)"
SOURCES = ROOT / "content/sources"
PAGES = ROOT / "research/copy-pages.csv"
MANIFEST_FIELDS = ["id", "url", "expected_bytes", "status", "http_status", "bytes", "sha256", "r2_key", "fetched", "note",
                   "pages", "text_bytes", "text_sha256", "text_key"]
# A list in one cell of selection.csv is separated by " | ". "attach" is "yes" when `key` names a record another script or a person wrote: the file joins that record and no record is written.
# "jurisdictions" lists the governments a source concerns, as "state:AK" or "tribal:<nation id>"; empty means federal. "methods" lists dispute
# resolution methods (content/methods), and "license" the source's own open license.
SELECTION_FIELDS = ["item", "decision", "reason", "key", "kind", "type", "genre", "title", "volume", "author", "editor", "publisher", "place",
                    "number", "year", "month", "day", "chamber", "congress", "session", "committees", "bills", "held", "nations", "topics",
                    "basis", "basis_note", "redistribution", "notes", "session_file", "url", "page", "attach", "jurisdictions", "methods", "license"]
FEWEST_LETTERS = 200


def folder(collection: str) -> Path:
    return ROOT / "research/acquisition" / collection


def read_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: Path, fields: list[str], rows: list[dict], sort: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, lineterminator="\n", restval="")
        writer.writeheader()
        writer.writerows(sorted(rows, key=lambda row: row[sort]))


def taken(collection: str) -> list[dict]:
    return [row for row in read_csv(folder(collection) / "selection.csv") if row["decision"] == "take"]


def several(cell: str) -> list[str]:
    return [part.strip() for part in cell.split(" | ") if part.strip()]


def digest(path: Path, kind: str) -> str:
    value = hashlib.new(kind)
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            value.update(block)
    return value.hexdigest()


def curl(url: str, path: Path, timeout: int = 3600) -> str:
    """The HTTP status; the Archive answers 429 or 503 when it is busy, and curl waits and tries again."""
    result = subprocess.run(["curl", "-sL", "--retry", "6", "--retry-delay", "5", "-m", str(timeout), "-A", AGENT, "-o", str(path), "-w", "%{http_code}", url],
                            capture_output=True, text=True)
    return result.stdout.strip() if result.returncode == 0 else f"curl exit {result.returncode}"


def details_of(selected: dict) -> str:
    """The page a reader can open to see where the file came from."""
    return selected.get("page") or selected.get("url") or f"https://archive.org/details/{selected['item']}"


def pdf_of(item: str, work: Path) -> dict | None:
    """The item's PDF in the Archive's own file list, with its size and MD5: the one with a text layer when there are two. A book the Archive only lends has a locked PDF, which is passed over."""
    path = work / f"{item}.json"
    if curl(f"https://archive.org/metadata/{item}/files", path, 120) != "200":
        return None
    files = json.loads(path.read_text(encoding="utf-8")).get("result") or []
    path.unlink()
    found = [entry for entry in files if entry["name"].lower().endswith(".pdf") and not entry["name"].endswith("_encrypted.pdf") and entry.get("private") != "true"]
    found.sort(key=lambda entry: (entry.get("format") != "Text PDF", entry["name"].endswith("_bw.pdf"), -int(entry.get("size") or 0)))
    return found[0] if found else None


def page_count(path: Path) -> str:
    result = subprocess.run(["pdfinfo", str(path)], capture_output=True, text=True, errors="replace")
    return next((line.split()[1] for line in result.stdout.splitlines() if line.startswith("Pages:")), "")


def fetch_one(s3, bucket: str, collection: str, selected: dict, work: Path) -> dict:
    item = selected["item"]
    row = {"id": item, "url": "", "status": "failed", "fetched": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")}
    entry = {"name": selected["url"]} if selected.get("url") else pdf_of(item, work)
    if not entry:
        return row | {"url": f"https://archive.org/details/{item}", "status": "missing", "note": "the Internet Archive lists no open PDF"}
    row |= {"url": selected.get("url") or f"https://archive.org/download/{item}/{quote(entry['name'])}", "expected_bytes": entry.get("size", "")}
    path = work / f"{item}.pdf"
    try:
        row["http_status"] = code = curl(row["url"], path)
        if code != "200" or not path.exists():
            return row | {"status": "refused" if code in ("401", "403") else "failed", "note": f"answered {code}"}
        with path.open("rb") as handle:
            if handle.read(5) != b"%PDF-":
                return row | {"note": "not a PDF"}
        if entry.get("md5") and digest(path, "md5") != entry["md5"]:
            return row | {"note": "MD5 differs from the Internet Archive's file list"}
        sha = digest(path, "sha256")
        key = f"{collection}/{item}.pdf"
        records = {"records": selected["key"]}
        if not mirror_captures.store(s3, bucket, key, digest=sha, content_type="application/pdf", path=path, metadata=records):
            return row | {"note": "the bucket's copy does not match"}
        row |= {"status": "done", "bytes": str(path.stat().st_size), "sha256": sha, "r2_key": key, "pages": page_count(path)}
        layer = subprocess.run(["pdftotext", "-enc", "UTF-8", str(path), "-"], capture_output=True, timeout=900)
        text = scan_texts.clean(layer.stdout.decode("utf-8", errors="replace")) if layer.returncode == 0 else ""
        if scan_texts.letters_per_page(text) < FEWEST_LETTERS:
            return row | {"note": "no usable text in the PDF; needs OCR"}
        data = text.encode("utf-8")
        text_sha = hashlib.sha256(data).hexdigest()
        text_key = f"{collection}/{item}.txt"
        if not mirror_captures.store(s3, bucket, text_key, digest=text_sha, content_type="text/plain; charset=utf-8", data=data, metadata=records):
            return row | {"note": "the bucket's copy of the text does not match"}
        return row | {"text_bytes": str(len(data)), "text_sha256": text_sha, "text_key": text_key}
    finally:
        path.unlink(missing_ok=True)
        time.sleep(1)


def fetch(args) -> None:
    work = Path(args.work)
    work.mkdir(parents=True, exist_ok=True)
    manifest = folder(args.collection) / "manifest.csv"
    rows = {row["id"]: row for row in read_csv(manifest)}
    todo = [row for row in taken(args.collection) if rows.get(row["item"], {}).get("status") != "done"]
    print(f"{len(todo)} to fetch, {len(rows)} in the manifest", flush=True)
    s3, bucket = mirror_captures.client(), mirror_captures.bucket_name()
    lock = threading.Lock()
    with concurrent.futures.ThreadPoolExecutor(args.workers) as pool:
        futures = {pool.submit(fetch_one, s3, bucket, args.collection, row, work): row["item"] for row in todo}
        for number, future in enumerate(concurrent.futures.as_completed(futures), start=1):
            item = futures[future]
            try:
                row = future.result()
            except Exception as error:  # noqa: BLE001  (one bad file does not stop the run; the manifest says so and the next run tries again)
                row = {"id": item, "url": f"https://archive.org/details/{item}", "status": "failed", "note": f"{type(error).__name__}: {error}"[:300]}
            with lock:
                rows[item] = row
                write_csv(manifest, MANIFEST_FIELDS, list(rows.values()), "id")
            print(f"{number}/{len(todo)} {item}: {row['status']} {int(row.get('bytes') or 0) / 1e6:.1f} MB {row.get('note', '')}", flush=True)


def index(args) -> None:
    rows = mirror_captures.load_index()
    known = {row["key"] for row in rows}
    held = {row["sha256"]: row["key"] for row in rows if row["media_type"] == "application/pdf"}
    manifest = {row["id"]: row for row in read_csv(folder(args.collection) / "manifest.csv")}
    added = 0
    pages = {}
    for selected in taken(args.collection):
        row = manifest.get(selected["item"])
        if not row or row["status"] != "done":
            continue
        if row["pages"]:
            pages[row["sha256"]] = row["pages"]
        if row["r2_key"] in known:
            continue
        if row["sha256"] in held:
            print(f"{selected['item']}: the same bytes are already held as {held[row['sha256']]}", file=sys.stderr)
        when = row["fetched"][:10]
        title = selected["title"] + (f", volume {selected['volume']}" if selected["volume"] else "")
        origin = f"{urlsplit(selected['url']).netloc.removeprefix('www.')}" if selected.get("url") else f"the Internet Archive (item {selected['item']})"
        new = mirror_captures.index_row(
            key=row["r2_key"], size=int(row["bytes"]), digest=row["sha256"], media="application/pdf", topic=args.collection, title=title,
            nations="", obtained=f"downloaded from {origin} by {SCRIPT}, {when}",
            links=[row["url"], details_of(selected)], record=selected["key"],
            redistribution=selected["redistribution"], rights=selected["basis_note"], existing_keys=known)
        new["captured"] = when
        rows.append(new)
        known.add(row["r2_key"])
        added += 1
        if row["text_key"]:
            rows.append(new | {"key": row["text_key"], "bytes": row["text_bytes"], "sha256": row["text_sha256"], "media_type": "text/plain",
                               "title": f"{title} (text from the scan)", "derived_from": row["r2_key"], "keep_local": "no",
                               "obtained": f"text layer of the scan {row['r2_key']}, taken with pdftotext by {SCRIPT}, {when}"})
            known.add(row["text_key"])
            added += 1
    capture_index.write_rows(rows)
    counts = {row["sha256"]: row["pages"] for row in read_csv(PAGES)} | pages
    write_csv(PAGES, ["sha256", "pages"], [{"sha256": sha, "pages": count} for sha, count in counts.items()], "sha256")
    print(f"{added} files added to the capture index")


def jurisdictions(cell: str) -> list[dict]:
    found = []
    for part in several(cell) or ["federal"]:
        level, _, place = part.partition(":")
        found.append({"level": level} | ({"state" if level == "state" else "tribe": place} if place else {}))
    return found


def record_for(selected: dict, row: dict) -> dict:
    today = dt.date.today()
    details = selected.get("url") or details_of(selected)
    issued = [int(selected[part]) for part in ("year", "month", "day") if selected[part]]
    citation = {"type": selected["type"], "title": selected["title"]}
    if selected["volume"]:
        citation["volume"] = selected["volume"]
    if selected["genre"]:
        citation["genre"] = selected["genre"]
    if selected["number"]:
        citation["number"] = selected["number"]
    for field, name in (("author", "author"), ("editor", "editor")):
        if selected[field]:
            citation[name] = [{"literal": person} for person in several(selected[field])]
    if selected["publisher"]:
        citation["publisher"] = selected["publisher"]
    if selected["place"]:
        citation["publisher-place"] = selected["place"]
    if row["pages"]:
        citation["number-of-pages"] = row["pages"]
    citation |= {"URL": details, "accessed": {"date-parts": [[today.year, today.month, today.day]]}}
    if issued:
        citation["issued"] = {"date-parts": [issued]}
    record = {"key": selected["key"], "kind": selected["kind"], "citation": citation, "original_link": details, "retrieved": today.isoformat(),
              "file": {"storage_key": row["r2_key"], "checksum": row["sha256"], "media_type": "application/pdf", "bytes": int(row["bytes"])}}
    if selected["nations"]:
        record["tribes"] = several(selected["nations"])
    if selected["chamber"]:
        record["legislative"] = {"chamber": selected["chamber"]}
        for field in ("congress", "session"):
            if selected[field]:
                record["legislative"][field] = int(selected[field])
        for field in ("committees", "bills", "held"):
            if selected[field]:
                record["legislative"][field] = several(selected[field])
    served = selected["redistribution"] == "yes"
    record |= {
        "rights": {"status": "no-permission-needed" if served else "not-assessed", "basis": selected["basis"], "basis_note": selected["basis_note"],
                   "redistribution": served} | ({"license": selected["license"]} if selected.get("license") else {}),
        "jurisdictions": jurisdictions(selected.get("jurisdictions") or ""), "methods": several(selected.get("methods") or ""), "topics": several(selected["topics"]),
        "access": {"open": True, "pull_from": ["free-web"]}, "found_in": [selected["session_file"]],
        "notes": f"{selected['notes'].strip()} Generated by {SCRIPT}; not yet read by a person (Unverified).".strip(),
        "review": {"status": "unverified", "by": SCRIPT, "date": today.isoformat(),
                   "checks": [{"check": "citation", "result": "missing", "detail": f"Publisher's page only: {details_of(selected)}" if selected.get("url") else f"Internet Archive catalog entry and the scan's opening pages only: {selected['item']}"}]},
    }
    return {field: value for field, value in record.items() if value}


def records(args) -> None:
    import yaml

    manifest = {row["id"]: row for row in read_csv(folder(args.collection) / "manifest.csv")}
    written = kept = 0
    for selected in taken(args.collection):
        row = manifest.get(selected["item"])
        if not row or row["status"] != "done":
            continue
        if selected.get("attach") == "yes":
            if not (SOURCES / selected["key"][0] / f"{selected['key']}.yaml").exists():
                raise SystemExit(f"{selected['item']}: no record {selected['key']} to join")
            continue
        record = record_for(selected, row)
        path = SOURCES / record["key"][0] / f"{record['key']}.yaml"
        if path.exists() and SCRIPT not in path.read_text(encoding="utf-8"):
            print(f"{record['key']}: another record already has this key", file=sys.stderr)
            kept += 1
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(unicodedata.normalize("NFC", yaml.safe_dump(record, sort_keys=False, allow_unicode=True, width=float("inf"))), encoding="utf-8")
        written += 1
    print(f"{written} records written" + (f", {kept} left alone" if kept else ""))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["fetch", "index", "records"])
    parser.add_argument("--collection", required=True, help="the folder under research/acquisition/ and the first folder of the keys")
    parser.add_argument("--work", default="/tmp/internet-archive-volumes", help="folder for the downloads, each deleted once stored")
    parser.add_argument("--workers", type=int, default=4, help="downloads at a time (the playbook's limit for one host is 4)")
    args = parser.parse_args()
    {"fetch": fetch, "index": index, "records": records}[args.command](args)


if __name__ == "__main__":
    main()
