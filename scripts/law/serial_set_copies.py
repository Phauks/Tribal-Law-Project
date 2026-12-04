#!/usr/bin/env python3
"""Copies for the Serial Set records that link only the University of Oklahoma's copy (thread "Get copies of records
with no copy", Dec. 4, 2026; Trevor: "Attempt to get records with no copy and process what documents we currently have").

scripts/law/serial_set.py gave 1,973 entries of the University of Oklahoma Law Library's index of American Indian and
Alaska Native documents in the Serial Set, 1817-1899, a record linking only the university's copy: GovInfo held no
package for them on Nov. 27, 2026 (1,859 in volumes GovInfo did not hold, 85 whose number was not found, 29 whose file
name could not be read). The university's site serves a bot challenge, so it is not fetched. This script finds the same
documents in two public places instead:

  govinfo  GovInfo's Serial Set packages of the 15th to 56th Congresses, listed again (GovInfo keeps adding volumes),
           matched by Congress, session, chamber, kind of document (report, document, executive or miscellaneous
           document) and number, not by the index's serial number, which is sometimes wrong. The session comes from
           each candidate package's summary. A match needs the index's title words to agree with GovInfo's title.
  archive  The Internet Archive's scans of bound Serial Set volumes (Google's scans of library copies, uploaded in
           2009, and others with Serial Set titles). Their page-by-page text (the archive's OCR) is read for each
           document's caption, as the Serial Set prints it on a document's first page ("51st Congress, 1st Session.
           SENATE. Ex. Doc. No. 211."). A match needs the Congress, number, chamber and session (where the OCR
           shows them), the kind of document, and the index's title words on the document's first pages. The
           document runs to the page before the next page that opens with a Congress line.

  store    Stores each GovInfo package's PDF at serial-set/<package>.pdf (as serial_set.py does), and each document
           found in an archive scan as its own PDF, the volume's pages from the document's first page to its last,
           at serial-set/internet-archive/<item>-<first page>-<last page>.pdf. The pages are cut from the archive's
           PDF unchanged. Every upload is read back and checked by size and SHA-256 (resumable: <work>/stored.jsonl).
  index    Adds a capture index row for each stored file, through capture_index.write_rows, listing the record's own
           link so the site matches the copy to the record.
  apply    Gives each record its copy: a file block with the copy's checksum, and notes that say where the copy comes
           from. A GovInfo match also takes GovInfo's address as its link, like the records serial_set.py matched.
           Writes research/serial-set/2026-12-04-copies-found.csv. Records stay Unverified.

  texts    The archive's scans carry no text layer: each cut's text is the archive's own OCR of the same pages,
           stored beside it (<key>.txt) as the text taken from the scan. The GovInfo PDFs' text is taken by
           scripts/law/scan_texts.py (topic serial-set).

Usage:
  python3 scripts/law/serial_set_copies.py govinfo --work DIR        (needs DATA_GOV_API_KEY)
  python3 scripts/law/serial_set_copies.py archive --work DIR [--workers 8]
  python3 scripts/law/serial_set_copies.py store --work DIR [--workers 4]
  python3 scripts/law/serial_set_copies.py index --work DIR
  python3 scripts/law/serial_set_copies.py apply --work DIR
  python3 scripts/law/serial_set_copies.py texts --work DIR

`store` needs R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY and CLOUDFLARE_ACCOUNT_ID, and boto3.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import csv
import datetime as dt
import gzip
import hashlib
import html
import json
import os
import re
import sys
import tempfile
import threading
import time
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "captures"))
sys.path.insert(0, str(ROOT / "scripts" / "law"))
import capture_index  # noqa: E402
import host_no_copy  # noqa: E402

LOADER = getattr(yaml, "CSafeLoader", yaml.SafeLoader)
SCRIPT = "scripts/law/serial_set_copies.py"
SOURCES = ROOT / "content" / "sources"
MATCHES = ROOT / "research" / "data-roadmap" / "2026-11-27-serial-set" / "oklahoma-index-matched-to-govinfo.csv"
FOUND = ROOT / "research" / "serial-set" / "2026-12-04-copies-found.csv"
TODAY = dt.date.today().isoformat()
DAY = f"{dt.date.today():%b}. {dt.date.today().day}, {dt.date.today().year}".replace("May.", "May")
RIGHTS = "Public domain: a document of the United States Congress, 1817-1899 (17 U.S.C. § 105)."
GOVINFO_SERVICE = "https://api.govinfo.gov"
CONGRESSES = range(15, 57)
KINDS = {"Document": "Documents", "Report": "Reports", "Executive": "Executive Documents", "Miscellaneous": "Miscellaneous Documents"}
# Words too common in Serial Set titles to show that two titles name the same document.
COMMON = {"with", "from", "that", "this", "senate", "house", "representatives", "congress", "session", "serial", "documents",
          "reports", "report", "document", "executive", "miscellaneous", "united", "states", "letter", "secretary",
          "transmitting", "ordered", "printed", "which", "relative", "their", "have", "been", "into", "upon"}
AGREE = 0.5
ARCHIVE_QUERIES = [
    'title:("congressional serial set")',
    'title:("executive documents") AND date:[1817-01-01 TO 1900-12-31] AND mediatype:texts',
    'title:("miscellaneous documents") AND date:[1817-01-01 TO 1900-12-31] AND mediatype:texts',
    'title:("reports of committees") AND date:[1817-01-01 TO 1900-12-31] AND mediatype:texts',
    'title:("senate documents" OR "house documents") AND date:[1817-01-01 TO 1900-12-31] AND mediatype:texts',
    'title:("house reports" OR "senate reports") AND date:[1817-01-01 TO 1900-12-31] AND mediatype:texts',
]
CAPTION_CONGRESS = re.compile(r"(\d{1,2})\s*(?:st|d|nd|rd|th|ih|tb|di)\b\.?,?\s*C[o0]ngress", re.I)
# Where a document ends: the next page that opens with a Congress line, however it was read ("44Tn CoNGRKSS",
# "Mth Congress"), even when the rest of that caption could not be read.
NEXT_CAPTION = re.compile(r"^\W*(?:\S{1,3}\s+)?\S{1,6}\s*[.,]?\s*C[o0][nm][gq][a-z]{2,5}\b", re.I)
CAPTION_NUMBER = re.compile(r"N[o0°][.,]?\s*(\d{1,4})\b")
CAPTION_SESSION = re.compile(r"\b([123lI])\s*(?:st|d|nd|rd)?\s*[.,]?\s*S[eo]ss", re.I)
CAPTION_KIND = [("Executive", re.compile(r"E[xz]\.?\s*D[oc0][cao]|Executive", re.I)),
                ("Miscellaneous", re.compile(r"Mis\.?\s*D[oc0][cao]|Miscellaneous", re.I)),
                ("Report", re.compile(r"\bRep(?:ort)?\b|Rep\.\s*Com", re.I)),
                ("Document", re.compile(r"\bD[oc0][cao]\b|Document", re.I))]


def words(text: str) -> set[str]:
    return set(re.findall(r"[a-z]{4,}", html.unescape(text).lower())) - COMMON


def agreement(title: str, other: str) -> float:
    mine = words(title)
    return round(len(mine & words(other)) / max(1, len(mine)), 2)


def get(url: str, data: bytes | None = None, timeout: int = 120) -> bytes:
    for attempt in range(5):
        try:
            request = urllib.request.Request(url, data=data, headers={"User-Agent": host_no_copy.AGENT, "Content-Type": "application/json"})
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return response.read()
        except (urllib.error.URLError, TimeoutError, ConnectionError) as error:
            if attempt == 4 or (isinstance(error, urllib.error.HTTPError) and error.code in (403, 404, 410)):
                raise
            time.sleep(10 * (attempt + 1))
    return b""


def unmatched_entries() -> list[dict]:
    """The index entries serial_set.py linked only to the university's copy, with their records."""
    records = {}
    for path in sorted(SOURCES.glob("s/serial-set-oklahoma-*.yaml")):
        record = yaml.load(path.read_text(encoding="utf-8"), Loader=LOADER)
        records[record.get("original_link")] = (path, record)
    entries = []
    for entry in csv.DictReader(MATCHES.open(encoding="utf-8")):
        if entry["govinfo_package_id"] or entry["oklahoma_url"] not in records:
            continue
        path, record = records[entry["oklahoma_url"]]
        number = re.match(r"(?:Court_Claims_)?(\d+)\s*(?:Pt\.?\s*(\d+))?", entry["document_number"])
        entries.append({**entry, "key": record["key"], "path": str(path.relative_to(ROOT)),
                        "number": int(number[1]) if number else None, "part": int(number[2] or 0) if number else 0})
    return entries


# ---------------------------------------------------------------- GovInfo
def govinfo(args) -> None:
    work = Path(args.work)
    work.mkdir(parents=True, exist_ok=True)
    key = os.environ["DATA_GOV_API_KEY"]
    listing = work / "govinfo-packages.jsonl"
    listed = {json.loads(line)["congress"] for line in listing.open()} if listing.exists() else set()
    with listing.open("a", encoding="utf-8") as out:
        for congress in CONGRESSES:
            if str(congress) in listed:
                continue
            mark = "*"
            while True:
                body = json.dumps({"query": f"collection:SERIALSET and congress:{congress}", "pageSize": "1000", "offsetMark": mark}).encode()
                answer = json.loads(get(f"{GOVINFO_SERVICE}/search?api_key={key}", body))
                for result in answer.get("results", []):
                    out.write(json.dumps({"congress": str(congress), "packageId": result["packageId"], "title": result["title"],
                                          "dateIssued": result.get("dateIssued")}) + "\n")
                if not answer.get("results") or answer.get("offsetMark") in (None, mark):
                    break
                mark = answer["offsetMark"]
            print(f"listed Congress {congress}", flush=True)
    by_number = defaultdict(list)
    for line in listing.open(encoding="utf-8"):
        package = json.loads(line)
        found = re.match(r"SERIALSET-(\d{5})_\d\d_\d\d-\d{3}-(\d{4})-(\d{4})$", package["packageId"])
        kinds = re.search(r"Serial Set No\. [\d-]+ - (.*?)(?:, Vol\..*)?$", package["title"])
        if not found or not kinds:
            continue
        for kind in re.split(r",\s*", kinds[1].replace("Court of Claims Reports", "House Reports")):
            by_number[(package["congress"], kind.strip(), int(found[2]))].append({**package, "part": int(found[3])})
    entries = unmatched_entries()
    candidates = {}
    for entry in entries:
        if entry["number"] is None or entry["document_type"] not in KINDS:
            continue
        candidates[entry["key"]] = by_number.get((entry["congress"], f"{entry['chamber']} {KINDS[entry['document_type']]}", entry["number"]), [])
    summaries_file = work / "govinfo-summaries.json"
    summaries = json.loads(summaries_file.read_text()) if summaries_file.exists() else {}
    wanted = sorted({package["packageId"] for found in candidates.values() for package in found} - set(summaries))

    def summary(package: str) -> tuple[str, dict | None]:
        try:
            data = json.loads(get(f"{GOVINFO_SERVICE}/packages/{package}/summary?api_key={key}", timeout=60))
        except Exception:  # noqa: BLE001 — a package whose summary fails is left unmatched and counted below
            return package, None
        return package, {field: data.get(field) for field in ("session", "title", "pages", "dateIssued")}

    with concurrent.futures.ThreadPoolExecutor(8) as pool:
        for package, data in pool.map(summary, wanted):
            if data:
                summaries[package] = data
    summaries_file.write_text(json.dumps(summaries, indent=0), encoding="utf-8")
    matches, outcome = [], Counter()
    for entry in entries:
        found = [package for package in candidates.get(entry["key"], []) if (summaries.get(package["packageId"]) or {}).get("session") == entry["session"]]
        if len(found) > 1:
            found = [package for package in found if package["part"] == entry["part"]] or found
        if len(found) != 1:
            outcome["several packages" if found else "none"] += 1
            continue
        package = found[0]["packageId"]
        title = summaries[package]["title"]
        score = agreement(entry["title"], title)
        if score < AGREE:
            outcome["title disagrees"] += 1
            continue
        outcome["matched"] += 1
        matches.append({"key": entry["key"], "path": entry["path"], "oklahoma_url": entry["oklahoma_url"], "title": entry["title"],
                        "package": package, "govinfo_title": title, "pages": summaries[package].get("pages"), "agreement": score})
    (work / "govinfo-matches.json").write_text(json.dumps(matches, indent=1), encoding="utf-8")
    print(f"{len(entries)} entries: {dict(outcome)}")


# ---------------------------------------------------------------- the Internet Archive
def archive_items(work: Path) -> list[str]:
    listing = work / "archive-items.json"
    if listing.exists():
        return json.loads(listing.read_text())
    items = {}
    for query in ARCHIVE_QUERIES:
        url = "https://archive.org/advancedsearch.php?" + urllib.parse.urlencode({"q": query, "fl[]": "identifier", "rows": 10000, "output": "json"})
        for document in json.loads(get(url))["response"]["docs"]:
            items[document["identifier"]] = True
    listing.write_text(json.dumps(sorted(items)), encoding="utf-8")
    return sorted(items)


def page_texts(work: Path, item: str) -> list[str] | None:
    """The archive's OCR text of the item, one string a page (its search text cut at its page index)."""
    folder = work / "archive-pages"
    folder.mkdir(exist_ok=True)
    text_file, index_file = folder / f"{item}.txt.gz", folder / f"{item}.idx.gz"
    for target, suffix in ((text_file, "_hocr_searchtext.txt.gz"), (index_file, "_hocr_pageindex.json.gz")):
        if not target.exists():
            try:
                target.write_bytes(get(f"https://archive.org/download/{item}/{item}{suffix}", timeout=300))
            except Exception:  # noqa: BLE001 — an item without the archive's page text is skipped and counted
                return None
    try:
        text = gzip.decompress(text_file.read_bytes()).decode("utf-8", "replace")
        index = json.loads(gzip.decompress(index_file.read_bytes()))
    except (OSError, ValueError):
        return None
    return [text[start:end] for start, end, *_ in index]


def captions(pages: list[str]) -> list[dict]:
    """Each page that opens with a document's caption: its Congress, number, chamber, session and kind, where read."""
    found = []
    for number, page in enumerate(pages):
        head = page[:350]
        congress = CAPTION_CONGRESS.search(head[:120])  # a caption heads its page
        if not congress:
            continue
        session = CAPTION_SESSION.search(head)
        chamber = "Senate" if re.search(r"SENATE|Senate", head) else "House" if re.search(r"HOUSE|House|H[o0]\.?\s*[o0]f\s*Rep|REPRESENTATIVES", head) else None
        kind = next((name for name, pattern in CAPTION_KIND if pattern.search(head)), None)
        for value in {int(value) for value in CAPTION_NUMBER.findall(head)[:3]}:
            found.append({"page": number, "congress": int(congress[1]), "number": value, "chamber": chamber, "kind": kind,
                          "session": {"l": "1", "I": "1"}.get(session[1], session[1]) if session else None})
    return found


def archive(args) -> None:
    work = Path(args.work)
    work.mkdir(parents=True, exist_ok=True)
    entries = unmatched_entries()
    govinfo_done = {match["key"] for match in json.loads((work / "govinfo-matches.json").read_text())} if (work / "govinfo-matches.json").exists() else set()
    wanted = defaultdict(list)
    for entry in entries:
        if entry["key"] not in govinfo_done and entry["number"] is not None and entry["congress"]:
            wanted[(int(entry["congress"]), entry["number"])].append(entry)
    items = archive_items(work)
    print(f"{len(items)} archive items; {sum(map(len, wanted.values()))} entries to look for", flush=True)

    def one(item: str) -> list[dict]:
        pages = page_texts(work, item)
        if not pages:
            return []
        found = captions(pages)
        starts = sorted({caption["page"] for caption in found} | {number for number, page in enumerate(pages) if NEXT_CAPTION.match(page[:60])})
        hits = []
        for caption in found:
            for entry in wanted.get((caption["congress"], caption["number"]), []):
                if caption["chamber"] and caption["chamber"] != entry["chamber"]:
                    continue
                if caption["session"] and caption["session"] != entry["session"]:
                    continue
                if caption["kind"] and caption["kind"] != entry["document_type"]:
                    continue
                later = [page for page in starts if page > caption["page"]]
                last = (later[0] - 1) if later else len(pages) - 1
                score = agreement(entry["title"], " ".join(pages[caption["page"]:caption["page"] + 3]))
                hits.append({"key": entry["key"], "path": entry["path"], "oklahoma_url": entry["oklahoma_url"], "title": entry["title"],
                             "item": item, "first": caption["page"], "last": last, "pages_in_item": len(pages), "agreement": score,
                             "caption": re.sub(r"\s+", " ", pages[caption["page"]][:160])})
        return hits

    hits = []
    with concurrent.futures.ThreadPoolExecutor(args.workers) as pool:
        for done, found in enumerate(pool.map(one, items), 1):
            hits.extend(found)
            if done % 200 == 0:
                print(f"read {done} items, {len(hits)} captions matched", flush=True)
    best = {}
    for hit in sorted(hits, key=lambda hit: (-hit["agreement"], hit["last"] - hit["first"])):
        if hit["agreement"] >= AGREE and hit["key"] not in best:
            best[hit["key"]] = hit
    (work / "archive-hits.json").write_text(json.dumps(hits, indent=0), encoding="utf-8")
    (work / "archive-matches.json").write_text(json.dumps(list(best.values()), indent=1), encoding="utf-8")
    print(f"{len(hits)} captions matched an entry; {len(best)} entries found (title words agree)")


# ---------------------------------------------------------------- storing
def archive_pdf_name(item: str) -> str | None:
    data = json.loads(get(f"https://archive.org/metadata/{urllib.parse.quote(item)}"))
    pdfs = [entry["name"] for entry in data.get("files") or [] if entry.get("name", "").lower().endswith(".pdf")]
    pdfs.sort(key=lambda name: ("_text" in name, name))
    return pdfs[0] if pdfs else None


def store(args) -> None:
    from pypdf import PdfReader, PdfWriter

    work = Path(args.work)
    log = work / "stored.jsonl"
    done = {json.loads(line)["key"] for line in log.open(encoding="utf-8")} if log.exists() else set()
    known = {row["sha256"]: row["key"] for row in capture_index.read_rows()}
    s3 = host_no_copy.client()
    lock = threading.Lock()
    temp = Path(args.temp or tempfile.gettempdir()) / "serial-set-copies"
    temp.mkdir(parents=True, exist_ok=True)

    def put(path: Path, key: str, source: str, records: list[dict], how: str) -> None:
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        size = path.stat().st_size
        if digest in known:
            entry = {"key": known[digest], "sha256": digest, "bytes": size, "existing": True}
        else:
            s3.upload_file(str(path), host_no_copy.BUCKET, key, ExtraArgs={"ContentType": "application/pdf", "Metadata": {"sha256": digest, "captured": TODAY}})
            head = s3.head_object(Bucket=host_no_copy.BUCKET, Key=key)
            if head["ContentLength"] != size or head.get("Metadata", {}).get("sha256") != digest:
                raise ValueError("the stored copy does not match what was downloaded")
            entry = {"key": key, "sha256": digest, "bytes": size}
        entry.update(source=source, how=how, records=[record["key"] for record in records])
        with lock, log.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry) + "\n")
        print(f"stored {entry['key']} ({size:,} bytes){' (already kept)' if entry.get('existing') else ''}", flush=True)

    jobs = []
    govinfo_matches = json.loads((work / "govinfo-matches.json").read_text()) if (work / "govinfo-matches.json").exists() else []
    by_package = defaultdict(list)
    for match in govinfo_matches:
        by_package[match["package"]].append(match)
    for package, records in by_package.items():
        key = f"serial-set/{package}.pdf"
        if key not in done:
            jobs.append(("govinfo", package, key, records))
    archive_matches = json.loads((work / "archive-matches.json").read_text()) if (work / "archive-matches.json").exists() else []
    by_item = defaultdict(list)
    for match in archive_matches:
        by_item[match["item"]].append(match)
    for item, records in by_item.items():
        if any(f"serial-set/internet-archive/{item}-{match['first'] + 1}-{match['last'] + 1}.pdf" not in done for match in records):
            jobs.append(("archive", item, "", records))

    def one(job: tuple) -> None:
        how, name, key, records = job
        try:
            if how == "govinfo":
                source = f"https://www.govinfo.gov/content/pkg/{name}/pdf/{name}.pdf"
                target = temp / f"{name}.pdf"
                host_no_copy.download(source, target)
                try:
                    put(target, key, source, records, "GovInfo package")
                finally:
                    target.unlink(missing_ok=True)
                return
            pdf_name = archive_pdf_name(name)
            if not pdf_name:
                raise ValueError("the item has no PDF")
            source = f"https://archive.org/download/{name}/{urllib.parse.quote(pdf_name)}"
            volume = temp / f"{name}.pdf"
            host_no_copy.download(source, volume)
            try:
                reader = PdfReader(str(volume))
                # The page text counts every scanned leaf; the PDF leaves out those the scan marks as not for reading
                # (color cards, blank covers), so a leaf's place in the PDF is its place among the leaves kept.
                place = {number: number for number in range(len(reader.pages))}
                if records and len(reader.pages) != records[0]["pages_in_item"]:
                    scandata = get(f"https://archive.org/download/{name}/{name}_scandata.xml").decode("utf-8", "replace")
                    leaves = re.findall(r'<page leafNum="(\d+)">(.*?)</page>', scandata, re.S)
                    kept = [index for index, (_, body) in enumerate(leaves) if "<addToAccessFormats>false" not in body]
                    if len(leaves) != records[0]["pages_in_item"] or len(kept) != len(reader.pages):
                        raise ValueError(f"the PDF has {len(reader.pages)} pages, the page text {records[0]['pages_in_item']}")
                    place = {leaf: position for position, leaf in enumerate(kept)}
                for match in records:
                    key = f"serial-set/internet-archive/{name}-{match['first'] + 1}-{match['last'] + 1}.pdf"
                    if key in done:
                        continue
                    writer = PdfWriter()
                    for number in range(match["first"], match["last"] + 1):
                        if number in place:
                            writer.add_page(reader.pages[place[number]])
                    writer.add_metadata({"/Title": match["title"][:200], "/Subject": f"Pages {match['first'] + 1}-{match['last'] + 1} of the Internet Archive's scan {name}"})
                    cut = temp / f"{name}-{match['first'] + 1}.pdf"
                    with cut.open("wb") as handle:
                        writer.write(handle)
                    try:
                        put(cut, key, f"{source}#page={match['first'] + 1}", [match], "Internet Archive scan, pages cut unchanged")
                    finally:
                        cut.unlink(missing_ok=True)
            finally:
                volume.unlink(missing_ok=True)
        except Exception as error:  # noqa: BLE001 — every failure is written to failed.jsonl and counted
            with lock, (work / "failed.jsonl").open("a", encoding="utf-8") as handle:
                handle.write(json.dumps({"name": name, "error": str(error)[:300]}) + "\n")
            print(f"FAILED {name}: {error}", flush=True)

    print(f"{len(jobs)} files or volumes to store", flush=True)
    with concurrent.futures.ThreadPoolExecutor(args.workers) as pool:
        list(pool.map(one, jobs))


def stored_entries(work: Path) -> list[dict]:
    entries = {}
    for line in (work / "stored.jsonl").open(encoding="utf-8"):
        entry = json.loads(line)
        for record in entry["records"]:
            entries[record] = entry
    return list(entries.values())


def index(args) -> None:
    work = Path(args.work)
    matches = {match["key"]: match for name in ("govinfo-matches.json", "archive-matches.json") if (work / name).exists()
               for match in json.loads((work / name).read_text())}
    rows = capture_index.read_rows()
    by_key = {row["key"]: row for row in rows}
    added = extended = 0
    for line in (work / "stored.jsonl").open(encoding="utf-8"):
        entry = json.loads(line)
        found = [matches[key] for key in entry["records"] if key in matches]
        links = [entry["source"].split("#")[0]] + [match["oklahoma_url"] for match in found]
        if found and "item" in found[0]:
            links.insert(1, f"https://archive.org/details/{found[0]['item']}/page/n{found[0]['first']}")
        row = by_key.get(entry["key"])
        if row:
            have = row["link"].split()
            new = [link for link in links if link not in have]
            row["link"] = " ".join(have + new)
            records = [part for part in row["records"].split(";") if part]
            row["records"] = ";".join(records + [key for key in entry["records"] if key not in records])
            row["record_kinds"], row["orphan"] = row["record_kinds"] or "source", "no"
            extended += bool(new)
            continue
        if "item" in (found[0] if found else {}):
            obtained = f"pages {found[0]['first'] + 1}-{found[0]['last'] + 1} cut unchanged from the Internet Archive's scan {found[0]['item']} by {SCRIPT}, {TODAY}"
        else:
            obtained = f"downloaded from GovInfo by {SCRIPT}, {TODAY}"
        row = {"key": entry["key"], "bytes": str(entry["bytes"]), "sha256": entry["sha256"], "media_type": "application/pdf",
               "topic": "serial-set", "title": found[0]["title"] if found else entry["key"], "nations": "", "obtained": obtained,
               "link": " ".join(dict.fromkeys(links)), "captured": TODAY, "records": ";".join(entry["records"]), "record_kinds": "source",
               "listed_in": "", "catalog": "", "derived_from": "", "rights": RIGHTS, "redistribution": "yes", "keep_local": "no", "orphan": "no"}
        rows.append(row)
        by_key[row["key"]] = row
        added += 1
    capture_index.write_rows(rows)
    print(f"{added} rows added, {extended} rows given more links")


def texts(args) -> None:
    """The text of each document cut from an archive scan, whose PDF has no text layer: the archive's own OCR of the
    same pages, one page a form feed, stored beside the PDF as <key>.txt with a capture index row whose derived_from
    is the PDF, so the site shows it as the text taken from the scan (unchecked)."""
    import mirror_captures

    work = Path(args.work)
    matches = {match["key"]: match for match in json.loads((work / "archive-matches.json").read_text())}
    rows = capture_index.read_rows()
    by_key = {row["key"]: row for row in rows}
    s3, bucket = mirror_captures.client(), mirror_captures.bucket_name()
    added = 0
    for line in (work / "stored.jsonl").open(encoding="utf-8"):
        entry = json.loads(line)
        found = [matches[key] for key in entry["records"] if key in matches]
        pdf = by_key.get(entry["key"])
        if not found or not pdf or not entry["key"].startswith("serial-set/internet-archive/"):
            continue
        target = re.sub(r"\.pdf$", ".txt", entry["key"])
        if target in by_key:
            continue
        match = found[0]
        pages = page_texts(work, match["item"]) or []
        chosen = [re.sub(r"[ \t]+\n", "\n", page).strip("\n") for page in pages[match["first"]:match["last"] + 1]]
        if len(chosen) != match["last"] - match["first"] + 1:
            continue
        data = "\f".join(chosen).encode("utf-8")
        digest = hashlib.sha256(data).hexdigest()
        if not mirror_captures.store(s3, bucket, target, digest=digest, content_type="text/plain; charset=utf-8", data=data,
                                     metadata={"records": pdf["records"][:1000]}):
            print(f"upload check failed: {target}")
            continue
        row = {field: "" for field in capture_index.FIELDS}
        row.update({"key": target, "bytes": str(len(data)), "sha256": digest, "media_type": "text/plain", "topic": pdf["topic"],
                    "title": f"{pdf['title']} (text from the scan)", "nations": pdf["nations"],
                    "obtained": f"the Internet Archive's own OCR of the same pages of its scan {match['item']}, saved by {SCRIPT}, {TODAY}",
                    "link": pdf["link"], "captured": TODAY, "records": pdf["records"], "record_kinds": pdf["record_kinds"],
                    "derived_from": pdf["key"], "rights": pdf["rights"], "redistribution": pdf["redistribution"], "keep_local": "no",
                    "orphan": pdf["orphan"]})
        rows.append(row)
        by_key[target] = row
        added += 1
    capture_index.write_rows(rows)
    print(f"{added} texts stored and indexed")


OLD_NOTE = re.compile(r"Linked to the university's copy, which refuses automated downloads; no copy is stored because [^.]+\.")


def apply(args) -> None:
    work = Path(args.work)
    matches = {match["key"]: match for name in ("govinfo-matches.json", "archive-matches.json") if (work / name).exists()
               for match in json.loads((work / name).read_text())}
    stored = {}
    for line in (work / "stored.jsonl").open(encoding="utf-8"):
        entry = json.loads(line)
        for key in entry["records"]:
            stored[key] = entry
    # A package another record already links (scripts/law/congressional_documents.py keeps some Serial Set reports,
    # and two index entries can name one document) keeps the university's link here, so two records do not share it.
    linked = set()
    for path in SOURCES.rglob("*.yaml"):
        text = path.read_text(encoding="utf-8")
        if not path.name.startswith("serial-set-oklahoma-"):
            linked.update(re.findall(r"govinfo\.gov/app/details/(SERIALSET-[0-9_-]+)", text))
    found_rows, changed = [], 0
    for key, entry in sorted(stored.items()):
        match = matches.get(key)
        if not match:
            continue
        path = ROOT / match["path"]
        text = path.read_text(encoding="utf-8")
        where = f"GovInfo {match['package']}" if "package" in match else f"Internet Archive {match['item']} pages {match['first'] + 1}-{match['last'] + 1}"
        row = {"key": key, "title": match["title"], "where": where, "storage_key": entry["key"], "title_agreement": match["agreement"],
               "oklahoma_url": match["oklahoma_url"]}
        if "\nfile:\n" in text:
            if f"storage_key: {entry['key']}\n" in text:
                found_rows.append(row)  # given its copy by an earlier run
            continue
        block = (f"file:\n  storage_key: {entry['key']}\n  checksum: {entry['sha256']}\n  media_type: application/pdf\n  bytes: {entry['bytes']}\n")
        if "package" in match and match["package"] in linked:
            note = (f"The university's copy refuses automated downloads; the copy is GovInfo's package {match['package']}, found on {DAY} by "
                    f"Congress, session, chamber, kind of document and number (titles agree {match['agreement']:.0%}). Another record "
                    "already links that package, so this one keeps the university's link.")
        elif "package" in match:
            package = match["package"]
            linked.add(package)
            details = f"https://www.govinfo.gov/app/details/{package}"
            text = text.replace(f"  URL: {match['oklahoma_url']}\n", f"  URL: {details}\n").replace(f"original_link: {match['oklahoma_url']}\n", f"original_link: {details}\n")
            text = re.sub(r"(legislative:\n(?:  .*\n)+)", lambda found: found[1] + f"  govinfo_package: {package}\n", text, count=1)
            # The index's serial number is sometimes wrong; the package names the volume GovInfo holds it in.
            text = re.sub(r"(?m)^  collection-number: '?\d+'?$", f"  collection-number: '{int(package[10:15])}'", text, count=1)
            note = (f"The university's copy ({match['oklahoma_url']}) refuses automated downloads; the copy is GovInfo's package {package}, "
                    f"found on {DAY} by Congress, session, chamber, kind of document and number (titles agree {match['agreement']:.0%}).")
        else:
            note = (f"The university's copy refuses automated downloads; the copy is pages {match['first'] + 1}-{match['last'] + 1} of the Internet Archive's scan "
                    f"of the bound volume (https://archive.org/details/{match['item']}), cut unchanged, found on {DAY} by the document's printed caption "
                    f"(Congress, session, chamber, kind and number) and the index's title words on its first pages ({match['agreement']:.0%} agree).")
        text, count = OLD_NOTE.subn(lambda _: note, text, count=1)
        if not count:
            continue
        text = text.replace("\nrights:\n", "\n" + block + "rights:\n", 1)
        path.write_text(text, encoding="utf-8")
        changed += 1
        found_rows.append(row)
    FOUND.parent.mkdir(parents=True, exist_ok=True)
    with FOUND.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["key", "title", "where", "storage_key", "title_agreement", "oklahoma_url"], lineterminator="\n")
        writer.writeheader()
        writer.writerows(found_rows)
    print(f"{changed} records given their copies; list in {FOUND.relative_to(ROOT)}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("govinfo", "archive", "store", "index", "apply", "texts"):
        step = sub.add_parser(name)
        step.add_argument("--work", required=True)
        if name in ("archive", "store"):
            step.add_argument("--workers", type=int, default=8 if name == "archive" else 3)
        if name == "store":
            step.add_argument("--temp", help="folder for the downloads while they are cut and uploaded")
    args = parser.parse_args()
    {"govinfo": govinfo, "archive": archive, "store": store, "index": index, "apply": apply, "texts": texts}[args.command](args)


if __name__ == "__main__":
    main()
