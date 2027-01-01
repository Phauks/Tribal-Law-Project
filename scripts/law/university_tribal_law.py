#!/usr/bin/env python3
"""Keep private copies of two university and law center collections of Tribal law.

1. The Southwest Intertribal Court of Appeals Reporter, volumes 1 to 30 (1990 to 2019), which the American Indian Law
   Center publishes at ailc-inc.org/switca/switca-reporter. Its notice says the text of the decisions is in the public
   domain and claims only the compilation, so the volumes are kept and the indexes and digests are not.
2. The Great Lakes Tribal Law Collection of the University of Wisconsin Law Library (repository.law.wisc.edu): the
   constitutions, codes and resolutions of the Stockbridge-Munsee Community and the Bad River Band, published there
   with each nation's permission. The library's catalog has an open API; a file's address lasts two minutes, so the
   list keeps the address of the file's catalog entry, and the file is fetched as soon as the entry is read. Many
   resolutions have only a one-page note that the library has no text of them; those are listed and not kept.

Every copy is private: nothing here is served on the website, and no record is written. Court opinions and council
resolutions can name children and other private people, so `check` lists the files that need a privacy review, and
their capture index rows say so.

    python3 scripts/law/university_tribal_law.py list
    python3 scripts/law/university_tribal_law.py fetch --work DIR
    python3 scripts/law/university_tribal_law.py store --work DIR --held LIST.csv

`list` writes research/acquisition/university-collections/documents.csv and manifest.csv; `fetch` downloads what the
manifest still lacks; `store` puts the files in the bucket and the capture index. Each can be run again safely.
"""

from __future__ import annotations

import argparse
import collections
import concurrent.futures
import csv
import datetime as dt
import hashlib
import html
import json
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "captures"))

FOLDER = ROOT / "research" / "acquisition" / "university-collections"
DOCUMENTS = FOLDER / "documents.csv"
MANIFEST = FOLDER / "manifest.csv"
DOCUMENT_FIELDS = ["id", "collection", "nation", "kind", "number", "title", "date", "page"]
MANIFEST_FIELDS = ["id", "url", "expected_bytes", "status", "http_status", "bytes", "sha256", "r2_key", "fetched", "note"]
USER_AGENT = "TribalLawProject/1.0 (research archive)"
BACKOFF = [2, 4, 8, 16, 60]
PLACEHOLDER_BYTES = 8_000
PLACEHOLDER_NOTE = "a note that the library has no text of this document"

COURT = "southwest-intertribal-court-of-appeals"
COURT_PAGE = "https://www.ailc-inc.org/switca/switca-reporter/"
COURT_VOLUME = re.compile(r"https://www\.ailc-inc\.org/wp-content/uploads/Volume-(\d+)-(\d{4})(?:-\d+)?\.pdf")
COURT_RIGHTS = ("Opinions of an intertribal court. The publisher's notice says the text of the decisions is in the public domain "
                "and claims only the compilation: private research copy.")

LIBRARY = "wisconsin-great-lakes-tribal-law"
LIBRARY_HOST = "https://repository.law.wisc.edu"
LIBRARY_COLLECTION = 308092
NATIONS = {291339: "stockbridge-munsee-community",
           324575: "bad-river-band-of-the-lake-superior-tribe-of-chippewa-indians-of-the-bad-river-reservation"}
KINDS = {291344: "resolution", 324576: "resolution", 291345: "supporting document", 307069: "constitution", 324577: "code",
         307070: "charter", 324578: "charter", 307071: "code", 324579: "constitution"}
LIBRARY_RIGHTS = ("A nation's law, published by the University of Wisconsin Law Library with the nation's permission: private "
                  "research copy.")
HELD_RIGHTS = "Held back for a privacy review. "


def get(url: str) -> tuple[bytes, str]:
    """The body and media type at an address, backing off on 429 and 5xx; an HTTPError for other refusals."""
    for attempt in range(len(BACKOFF) + 1):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(request, timeout=180) as response:
                return response.read(), response.headers.get("Content-Type", "")
        except urllib.error.HTTPError as error:
            if (error.code != 429 and error.code < 500) or attempt == len(BACKOFF):
                raise
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            if attempt == len(BACKOFF):
                raise
        time.sleep(BACKOFF[attempt])
    raise RuntimeError(url)


def read_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: Path, fields: list[str], rows) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore", lineterminator="\n")
        writer.writeheader()
        writer.writerows(sorted(rows, key=lambda row: row["id"]))


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:80].strip("-")


# ---------------------------------------------------------------- lists

def court_volumes() -> list[tuple[dict, str]]:
    page = html.unescape(get(COURT_PAGE)[0].decode("utf-8", "replace"))
    found = {}
    for match in COURT_VOLUME.finditer(page):
        volume, year = int(match[1]), match[2]
        found[volume] = ({"id": f"{COURT}/{volume:02d}", "collection": COURT, "nation": "", "kind": "court opinions",
                          "number": str(volume), "title": f"Southwest Intertribal Court of Appeals Reporter, volume {volume} ({year})",
                          "date": year, "page": COURT_PAGE}, match[0])
    return list(found.values())


def values(item: dict, name: str) -> list[str]:
    return [entry.get("@value") or entry.get("display_title") or "" for entry in item.get(name, [])]


def library_items(collection: int) -> list[dict]:
    items, page = [], 1
    while True:
        batch = json.loads(get(f"{LIBRARY_HOST}/api/items?item_set_id={collection}&per_page=100&page={page}")[0])
        items += batch
        if len(batch) < 100:
            return items
        page += 1
        time.sleep(1)


def library_documents() -> list[tuple[dict, str]]:
    found = []
    for item in library_items(LIBRARY_COLLECTION):
        title = item["o:title"]
        groups = [group["o:id"] for group in item["o:item_set"]]
        number = re.search(r"Res(?:olution)?\.? No\. ([\w-]+)", title)
        for media in item["o:media"]:
            found.append(({
                "id": f"{LIBRARY}/{media['o:id']}", "collection": LIBRARY,
                "nation": next(NATIONS[group] for group in groups if group in NATIONS),
                "kind": next(KINDS[group] for group in groups if group in KINDS),
                "number": number[1] if number else "", "title": title, "date": next(iter(values(item, "dcterms:date")), ""),
                "page": f"{LIBRARY_HOST}/s/uwlaw/item/{item['o:id']}"}, media["@id"]))
    return found


def list_documents(args: argparse.Namespace) -> None:
    manifest = {row["id"]: row for row in read_csv(MANIFEST)}
    found = court_volumes() + library_documents()
    for document, url in found:
        manifest.setdefault(document["id"], dict.fromkeys(MANIFEST_FIELDS, "") | {"id": document["id"], "url": url, "status": "todo"})
    write_csv(DOCUMENTS, DOCUMENT_FIELDS, [document for document, _ in found])
    write_csv(MANIFEST, MANIFEST_FIELDS, manifest.values())
    print(collections.Counter(document["collection"] for document, _ in found))


# ---------------------------------------------------------------- files

def storage_key(document: dict) -> str:
    if document["collection"] == COURT:
        return f"{COURT}/volume-{int(document['number']):02d}-{document['date']}.pdf"
    return f"{LIBRARY}/{document['nation']}/{document['id'].split('/')[1]}-{slug(document['title'])}.pdf"


def is_placeholder(data: bytes) -> bool:
    """Whether a file is the library's one-page note that it has no text of a resolution ("[HTML Unavailable]")."""
    if len(data) > PLACEHOLDER_BYTES:
        return False
    text = subprocess.run(["pdftotext", "-", "-"], input=data, capture_output=True, check=True).stdout.decode("utf-8", "replace")
    return "[HTML Unavailable" in text and len(text.split()) < 40


def fetch_one(row: dict, document: dict, work: Path) -> dict:
    """The manifest row after one attempt, with the file in the work folder when it is a PDF."""
    result = {"fetched": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "note": ""}
    try:
        url = row["url"]
        if document["collection"] == LIBRARY:
            entry = json.loads(get(url)[0])
            url, result["expected_bytes"] = entry["o:original_url"], str(entry.get("o:size") or "")
        data, _ = get(url)
    except urllib.error.HTTPError as error:
        status = "missing" if error.code in (404, 410) else "refused" if error.code in (401, 403) else "failed"
        return row | result | {"status": status, "http_status": str(error.code)}
    except Exception as error:  # noqa: BLE001  (a network failure is retried on the next run)
        return row | result | {"status": "failed", "note": type(error).__name__}
    result["http_status"] = "200"
    if not data.startswith(b"%PDF"):
        return row | result | {"status": "skipped", "note": "not a PDF: " + repr(data[:12])}
    if result.get("expected_bytes") and int(result["expected_bytes"]) != len(data):
        return row | result | {"status": "failed", "note": f"{len(data)} of {result['expected_bytes']} bytes"}
    if is_placeholder(data):
        return row | result | {"status": "skipped", "bytes": str(len(data)), "note": PLACEHOLDER_NOTE}
    key = storage_key(document)
    path = work / key
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return row | result | {"status": "done", "bytes": str(len(data)), "sha256": hashlib.sha256(data).hexdigest(), "r2_key": key}


def fetch(args: argparse.Namespace) -> None:
    work = Path(args.work)
    documents = {row["id"]: row for row in read_csv(DOCUMENTS)}
    manifest = {row["id"]: row for row in read_csv(MANIFEST)}
    lanes = collections.defaultdict(list)
    for index, row in enumerate(row for row in manifest.values()
                                if row["status"] in ("todo", "failed") or (row["status"] == "done" and not (work / row["r2_key"]).exists())):
        document = documents[row["id"]]
        # One stream to the law center, three to the library, a second apart.
        lanes[document["collection"], index % 3 if document["collection"] == LIBRARY else 0].append((row, document))

    def run(lane: list) -> None:
        for row, document in lane:
            manifest[row["id"]] = fetch_one(row, document, work)
            time.sleep(1)

    with concurrent.futures.ThreadPoolExecutor(max(1, len(lanes))) as pool:
        running = [pool.submit(run, lane) for lane in lanes.values()]
        while True:
            finished, waiting = concurrent.futures.wait(running, timeout=20)
            write_csv(MANIFEST, MANIFEST_FIELDS, list(manifest.values()))
            print(dict(collections.Counter(row["status"] for row in manifest.values())), flush=True)
            if not waiting:
                break
        for future in finished:
            future.result()


def store(args: argparse.Namespace) -> None:
    import mirror_captures

    work = Path(args.work)
    held = {row["id"] for row in read_csv(Path(args.held))}
    documents = {row["id"]: row for row in read_csv(DOCUMENTS)}
    rows = [row for row in read_csv(MANIFEST) if row["status"] == "done"]
    s3, bucket = mirror_captures.client(), mirror_captures.bucket_name()

    def put(row: dict) -> bool:
        return mirror_captures.store(s3, bucket, row["r2_key"], digest=row["sha256"], content_type="application/pdf", path=work / row["r2_key"])

    with concurrent.futures.ThreadPoolExecutor(8) as pool:
        for row, stored in zip(rows, pool.map(put, rows), strict=True):
            if not stored:
                sys.exit(f"The bucket's copy does not match: {row['r2_key']}")
    index = mirror_captures.load_index()
    keys = {row["key"] for row in index}
    mine = {row["r2_key"] for row in rows}
    index = [row for row in index if row["key"] not in mine]
    for row in rows:
        document = documents[row["id"]]
        court = document["collection"] == COURT
        rights = COURT_RIGHTS if court else LIBRARY_RIGHTS
        index.append(mirror_captures.index_row(
            key=row["r2_key"], size=int(row["bytes"]), digest=row["sha256"], media="application/pdf", topic=document["collection"],
            title=document["title"], nations=document["nation"],
            obtained=f"downloaded by script from the {'American Indian Law Center' if court else 'University of Wisconsin Law Library'}",
            links=[row["url"], document["page"]] if court else [document["page"]],
            record="", redistribution="no", rights=(HELD_RIGHTS if row["id"] in held else "") + rights, existing_keys=keys))
    # The copies are private, so the website's page counts leave them out.
    mirror_captures.count_new_pages = lambda rows: None
    mirror_captures.write_index(index)
    print(f"{len(rows)} files stored, {sum(row['id'] in held for row in rows)} held for a privacy review")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list", help="list the files in both collections").set_defaults(run=list_documents)
    for name, run in (("fetch", fetch), ("store", store)):
        command = commands.add_parser(name)
        command.add_argument("--work", required=True, help="folder for the downloaded files, outside the repository")
        if name == "store":
            command.add_argument("--held", required=True, help="CSV file whose id column names the files held for a privacy review")
        command.set_defaults(run=run)
    args = parser.parse_args()
    args.run(args)


if __name__ == "__main__":
    main()
