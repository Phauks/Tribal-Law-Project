#!/usr/bin/env python3
"""Source records for the Indian Acts in the United States Statutes at Large
that no record cited yet (corpus gap rank 1; Trevor, Dec. 13, 2026).

The list comes from scripts/analysis/corpus_gaps.py, which searched GovInfo's
Statutes at Large for granules whose titles name Indians, tribes, pueblos,
rancherias, Alaska Natives, Native Hawaiians or one of the large nations, and
kept those no record links to
(research/data-roadmap/2026-12-13-corpus-gaps/statutes-at-large-not-held.csv).
Most are the private and special Acts of 1875-1975: allotments, patents, land
held in trust, judgment fund distributions and claims jurisdiction.

Each Act's text is its slip (granule) of the Statutes at Large on GovInfo,
stored in the bucket under govinfo/STATUTE-<volume>/<granule>.pdf, the folder
the site's other Statutes at Large copies use. Its title, date, chapter and
public or private law number come from the granule's GovInfo summary. A title
search keeps a few false matches (an Act about a place named Indian River, or a
section of a larger Act whose heading names Indians); the records say how they
were found and stay Unverified.

The download list is research/acquisition/statutes-at-large/manifest.csv, in
the acquisition playbook's format, so a run that stops resumes where it left.

Steps:
  plan     Write the manifest from the gap list (rows already in it are kept).
  fetch    Read each granule's summary and download its PDF into --work,
           resuming from the manifest; writes the summaries to
           research/raw/2026-12-13/indian-statutes.json.
  file     Store the PDFs in the bucket and the capture index, by the rules of
           scripts/captures/mirror_captures.py (uploads run in parallel).
  records  Write content/sources/<letter>/<key>.yaml for each Act.

Usage (DATA_GOV_API_KEY set; R2 keys for file):
  python3 scripts/law/indian_statutes.py plan
  python3 scripts/law/indian_statutes.py fetch --work DIR
  python3 scripts/law/indian_statutes.py file --work DIR
  python3 scripts/law/indian_statutes.py records
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import json
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/law"))
from congressional_documents import NOT_NATIVE, nations_in  # noqa: E402
from nation_names import NationNames  # noqa: E402
from title_25_records import RIGHTS, dump, long_date  # noqa: E402

import yaml  # noqa: E402

GAP_LIST = ROOT / "research/data-roadmap/2026-12-13-corpus-gaps/statutes-at-large-not-held.csv"
MANIFEST = ROOT / "research/acquisition/statutes-at-large/manifest.csv"
RAW = ROOT / "research/raw/2026-12-13/indian-statutes.json"
sys.path.insert(0, str(ROOT / "scripts" / "captures"))
import capture_index  # noqa: E402

INDEX = capture_index.INDEX
SOURCES = ROOT / "content/sources"
SESSION = "2026-12-13-indian-statutes"
REVIEW = ROOT / "research/acquisition/statutes-at-large/not-written.csv"
TODAY = "2026-12-13"
LARGEST = 64 * 1024 * 1024
API = "https://api.govinfo.gov/packages"
PDF = "https://www.govinfo.gov/content/pkg/{package}/pdf/{granule}.pdf"
DETAILS = "https://www.govinfo.gov/app/details/{package}/{granule}"
UA = {"User-Agent": "TribalLawProject/1.0 (research archive)"}
COLUMNS = ["id", "url", "expected_bytes", "status", "http_status", "bytes", "sha256", "r2_key", "fetched", "note"]
FIRST_NUMBERED_CONGRESS = 57  # public and private laws carry numbers from the 57th Congress (1901) on
LOCK = threading.Lock()


def package_of(granule: str) -> str:
    return granule.split("-Pg")[0]


def read_manifest() -> dict[str, dict]:
    if not MANIFEST.exists():
        return {}
    return {row["id"]: row for row in csv.DictReader(MANIFEST.open(encoding="utf-8"))}


def write_manifest(rows: dict[str, dict]) -> None:
    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    temporary = MANIFEST.with_suffix(".tmp")
    with temporary.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, COLUMNS)
        writer.writeheader()
        for key in sorted(rows):
            writer.writerow({column: rows[key].get(column, "") for column in COLUMNS})
    temporary.replace(MANIFEST)


def get(url: str, attempts: int = 6) -> tuple[int, bytes]:
    """The status and body of a GET, backing off on 429, 5xx and network errors."""
    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=300) as response:
                return response.status, response.read()
        except urllib.error.HTTPError as problem:
            if problem.code in (400, 401, 403, 404, 410):
                return problem.code, b""
            if attempt == attempts - 1:
                return problem.code, b""
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            if attempt == attempts - 1:
                return 0, b""
        time.sleep(min(60, 2 ** (attempt + 1)))
    return 0, b""


def plan(args) -> None:
    rows = read_manifest()
    for line in csv.DictReader(GAP_LIST.open(encoding="utf-8")):
        granule = line["granule"]
        if granule not in rows:
            rows[granule] = {"id": granule, "url": PDF.format(package=package_of(granule), granule=granule), "status": "todo",
                             "r2_key": f"govinfo/{package_of(granule)}/{granule}.pdf", "note": ""}
    write_manifest(rows)
    print(f"{len(rows)} rows in {MANIFEST.relative_to(ROOT)}")


def fetch(args) -> None:
    key = os.environ.get("DATA_GOV_API_KEY") or sys.exit("Set DATA_GOV_API_KEY (the free api.data.gov key) first.")
    work = Path(args.work)
    (work / "acts").mkdir(parents=True, exist_ok=True)
    rows = read_manifest()
    summaries = json.loads(RAW.read_text(encoding="utf-8")) if RAW.exists() else {}
    todo = [row for row in rows.values() if row["status"] in ("todo", "failed")]
    print(f"{len(todo)} to fetch")
    done = 0

    def one(row: dict) -> None:
        nonlocal done
        granule = row["id"]
        package = package_of(granule)
        if granule not in summaries:
            status, body = get(f"{API}/{package}/granules/{granule}/summary?api_key={key}")
            if status == 200:
                summary = json.loads(body)
                with LOCK:
                    summaries[granule] = {field: summary.get(field) for field in (
                        "title", "dateIssued", "granuleDate", "chapter", "number", "granuleClass", "identifier", "committees", "pagePosition")}
        local = work / "acts" / f"{granule}.pdf"
        status, body = (200, local.read_bytes()) if local.exists() else get(row["url"])
        with LOCK:
            row["http_status"] = str(status)
            row["fetched"] = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            if status == 200 and body.startswith(b"%PDF"):
                if not local.exists():
                    local.write_bytes(body)
                row.update(status="done", bytes=str(len(body)), sha256=hashlib.sha256(body).hexdigest(), note="")
            elif status in (403, 401):
                row.update(status="refused", note="host refused")
            elif status in (404, 410) or (status == 200 and not body.startswith(b"%PDF")):
                row.update(status="missing", note="no PDF at GovInfo")
            else:
                row.update(status="failed", note=f"HTTP {status}")
            done += 1
            if done % 100 == 0:
                write_manifest(rows)
                RAW.parent.mkdir(parents=True, exist_ok=True)
                RAW.write_text(json.dumps(summaries, indent=1, sort_keys=True) + "\n", encoding="utf-8")
                print(f"{done} of {len(todo)}", flush=True)

    with ThreadPoolExecutor(args.streams) as pool:
        list(pool.map(one, todo))
    write_manifest(rows)
    RAW.parent.mkdir(parents=True, exist_ok=True)
    RAW.write_text(json.dumps(summaries, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    counts = {}
    for row in rows.values():
        counts[row["status"]] = counts.get(row["status"], 0) + 1
    print(counts)


def stored_copies() -> dict[str, dict]:
    """The stored copy of each granule: its own file, or a stored file with the same bytes (GovInfo serves a few
    granules as one PDF, which the bucket keeps once)."""
    copies, by_digest = {}, {}
    for row in capture_index.read_rows():
        copy = {"storage_key": row["key"], "checksum": row["sha256"], "media_type": row["media_type"], "bytes": int(row["bytes"])}
        by_digest.setdefault(row["sha256"], copy)
        match = re.search(r"(STATUTE-\d+-Pg[0-9A-Za-z-]+)\.pdf$", row["key"])
        if match and row["key"].startswith("govinfo/"):
            copies[match.group(1)] = copy
    for granule, row in read_manifest().items():
        if granule not in copies and row.get("sha256") in by_digest:
            copies[granule] = by_digest[row["sha256"]]
    return copies


def file(args) -> None:
    """Upload each PDF under govinfo/STATUTE-<volume>/ and add its capture index row (rules from mirror_captures)."""
    sys.path.insert(0, str(ROOT / "scripts/captures"))
    import mirror_captures  # noqa: E402

    rows = read_manifest()
    summaries = json.loads(RAW.read_text(encoding="utf-8"))
    titles = {line["granule"]: line["title"] for line in csv.DictReader(GAP_LIST.open(encoding="utf-8"))}
    have = stored_copies()
    index = mirror_captures.load_index()
    known = {r["sha256"]: r["key"] for r in index}
    bucket = os.environ.get("R2_BUCKET", mirror_captures.DEFAULT_BUCKET)
    s3 = mirror_captures.client()
    lock = threading.Lock()
    new_rows: list[dict] = []
    todo = []
    for granule, row in sorted(rows.items()):
        local = Path(args.work) / "acts" / f"{granule}.pdf"
        if row["status"] != "done" or granule in have or not local.exists() or local.stat().st_size > LARGEST:
            continue
        todo.append((granule, local))

    def upload(item: tuple[str, Path]) -> None:
        granule, local = item
        digest = hashlib.sha256(local.read_bytes()).hexdigest()
        if digest in known:
            return
        package = package_of(granule)
        key = f"govinfo/{package}/{granule}.pdf"
        s3.upload_file(str(local), bucket, key, ExtraArgs={"ContentType": "application/pdf", "Metadata": {
            "sha256": digest, "captured": TODAY}})
        if mirror_captures.remote_state(s3, bucket, key) != (local.stat().st_size, digest):
            raise SystemExit(f"verification failed for {key}")
        title = re.sub(r"\s+", " ", (summaries.get(granule, {}).get("title") or titles.get(granule, ""))).strip()
        with lock:
            new_rows.append(dict(key=key, size=local.stat().st_size, digest=digest, title=title,
                                 link=PDF.format(package=package, granule=granule), topic=f"govinfo/{package}"))
            if len(new_rows) % 100 == 0:
                print(f"{len(new_rows)} of {len(todo)} uploaded", flush=True)

    with ThreadPoolExecutor(max_workers=args.streams) as pool:
        list(pool.map(upload, todo))
    existing = {r["key"] for r in index}
    for item in sorted(new_rows, key=lambda r: r["key"]):
        index.append(mirror_captures.index_row(
            key=item["key"], size=item["size"], digest=item["digest"], media="application/pdf", topic=item["topic"],
            title=item["title"], nations="",
            obtained=f"downloaded from GovInfo (United States Statutes at Large) by scripts/law/indian_statutes.py, {TODAY}",
            links=[item["link"]], record="", redistribution="yes", rights="United States government work (17 U.S.C. § 105).",
            existing_keys=existing))
        existing.add(item["key"])
    # write_index counts the pages of every served PDF the page list lacks, from the bucket (20,567 on Dec. 13,
    # 2026); count only this batch, from the local copies.
    mirror_captures.count_new_pages = lambda rows: count_local(rows, Path(args.work))
    mirror_captures.write_index(index)
    print(f"{len(new_rows)} filed", flush=True)


def count_local(rows: list[dict], work: Path) -> None:
    """Add this batch's PDFs to research/copy-pages.csv, read from the downloaded copies."""
    sys.path.insert(0, str(ROOT / "scripts/library"))
    import count_pages  # noqa: E402

    mine = set(read_manifest())
    batch = [row for row in rows if row["key"].startswith("govinfo/STATUTE") and Path(row["key"]).stem in mine]
    tree = work / "tree"
    for row in batch:
        link, local = tree / row["key"], work / "acts" / Path(row["key"]).name
        if local.exists() and not link.exists():
            link.parent.mkdir(parents=True, exist_ok=True)
            link.symlink_to(local)
    count_pages.count_new(batch, [tree])


def law_number(summary: dict, congress: int | None) -> tuple[str, str]:
    """The key stem and the citation number: a public or private law number from the 57th Congress on."""
    cited = (summary.get("identifier") or {})
    public = re.search(r"(\d+)-(\d+)", cited.get("publicLawCitation", ""))
    private = re.search(r"(\d+)-(\d+)", cited.get("privateLawCitation", ""))
    if congress and congress >= FIRST_NUMBERED_CONGRESS:
        if private or summary.get("granuleClass") == "PRIVATELAW":
            match = private or public
            if match:
                return f"private-law-{match.group(1)}-{match.group(2)}", f"Priv. L. No. {match.group(1)}-{match.group(2)}"
        if public and summary.get("granuleClass") == "PUBLICLAW":
            return f"public-law-{public.group(1)}-{public.group(2)}", f"Pub. L. No. {public.group(1)}-{public.group(2)}"
    return "", ""


def congress_of(date: str) -> int:
    """The Congress sitting on a date: terms began March 4 of odd years until 1933 and January 3 from 1935."""
    year, month, day = (int(part) for part in date.split("-"))
    start = year if year % 2 else year - 1
    if year % 2 and (month, day) < ((3, 4) if year < 1935 else (1, 3)):
        start -= 2
    return (start - 1789) // 2 + 1


def ordinal(number: int) -> str:
    suffix = "th" if 10 <= number % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


def volume_page(granule: str) -> tuple[str, str]:
    return granule.split("-")[1], granule.split("-Pg")[1].split("-")[0]


def clean_title(raw: str) -> tuple[str, str]:
    """The title without GovInfo's leading resolution number ("[No. 21.] A Resolution ..."), and that number."""
    title = re.sub(r"\s+", " ", raw).strip()
    number = ""
    lead = re.match(r"^\[?No\. ?(\d+)\.?\]?\.?\s+", title)
    if lead:
        number, title = lead.group(1), title[lead.end():]
    title = re.sub(r"\.?\(\w\)$", "", title).strip().rstrip(".").strip()
    return title, number


def shape(granule: str, summary: dict, raw_title: str) -> dict:
    """Kind, key stem, citation number and genre of one granule, by its GovInfo class."""
    date = summary.get("granuleDate") or ""
    volume, page = volume_page(granule)
    title, resolution = clean_title(raw_title)
    kind_of = summary.get("granuleClass") or ""
    chapter = (summary.get("chapter") or "").strip()
    number = (summary.get("number") or "").strip()
    congress = congress_of(date) if date else 0
    out = {"kind": "federal-statute", "title": title, "date": date, "volume": volume, "page": page, "genre": "",
           "congress": congress, "class": kind_of, "chapter": chapter}
    if kind_of == "PROCLAMATION" and number:
        out.update(kind="executive-order", stem=f"proclamation-{number}", number=f"Proclamation No. {number}",
                   genre="Proclamation", title=f"Proclamation {number}, {title}")
        return out
    if kind_of in ("HCONRES", "SCONRES") and number and congress:
        house = "h" if kind_of == "HCONRES" else "s"
        out.update(kind="congressional-document", stem=f"{house}-con-res-{congress}-{number}",
                   number=f"{house.upper()}. Con. Res. {number}, {ordinal(congress)} Cong.", genre="Concurrent resolution")
        return out
    stem, cited = law_number(summary, congress or None)
    if not stem:
        if chapter and date:
            stem, cited = f"act-{date}-ch-{chapter.lower()}", f"ch. {chapter}"
        elif resolution and date:
            stem, cited = f"resolution-{date}-no-{resolution}", f"Res. No. {resolution}"
        elif date:
            stem = f"act-{date}-{volume}-stat-{page.lower()}"
        else:
            stem = f"statutes-at-large-{volume}-{page.lower()}"
    out.update(stem=stem, number=cited)
    return out


def held_citations() -> tuple[dict[str, str], dict[tuple[str, str], list[tuple[str, str, str]]], dict[str, dict]]:
    """
    What other records already hold: their keys (key -> path), the Statutes at Large pages they cite
    ((volume, page) -> [(chapter, date, key)]) and whether each has a stored copy.
    """
    keys: dict[str, str] = {}
    pages: dict[tuple[str, str], list[tuple[str, str, str]]] = {}
    has_file: dict[str, dict] = {}
    for path in SOURCES.glob("*/*.yaml"):
        text = path.read_text(encoding="utf-8")
        if SESSION in text:
            continue
        keys[path.stem] = str(path)
        if text.startswith("file:") or "\nfile:" in text:
            has_file[path.stem] = {"present": True}
        if "Stat" not in text:
            continue
        record = yaml.safe_load(text)
        citation = record.get("citation") or {}
        container = str(citation.get("container-title") or "")
        found = []
        if "Statutes at Large" in container and citation.get("volume") and citation.get("page"):
            found.append((str(citation["volume"]), str(citation["page"]).split("-")[0].split(",")[0].strip()))
        for match in re.finditer(r"(\d+) Stat\. (\d+)", f"{container} {citation.get('number') or ''}"):
            found.append((match.group(1), match.group(2)))
        if not found:
            continue
        chapter = re.search(r"ch\. ?(\w+)", str(citation.get("number") or ""))
        issued = (citation.get("issued") or {}).get("date-parts") or [[]]
        date = "-".join(f"{part:02d}" if index else str(part) for index, part in enumerate(issued[0])) if issued[0] else ""
        for found_page in found:
            pages.setdefault(found_page, []).append((chapter.group(1).lower() if chapter else "", date, path.stem))
        has_file[path.stem] = record.get("file") or has_file.get(path.stem) or {}
    return keys, pages, has_file


def duplicate_of(item: dict, keys: dict[str, str], pages: dict) -> str:
    """The key of an existing record for the same Act, if one is found by key or by volume, page and chapter or date."""
    if item["stem"] in keys and not item["stem"].startswith(("act-", "resolution-", "statutes-at-large-")):
        return item["stem"]
    if item["stem"] in keys and item["stem"].startswith("act-") and "-ch-" in item["stem"]:
        return item["stem"]
    for chapter, date, key in pages.get((item["volume"], item["page"]), []):
        if item["chapter"] and chapter:
            if chapter == item["chapter"].lower():
                return key
        elif not date or not item["date"] or date == item["date"] or (len(date) == 4 and item["date"].startswith(date)):
            return key
    return ""


def attach(path: Path, copy: dict) -> None:
    """Give an existing record this copy, written just above its rights, leaving the rest of the file as it is."""
    text = path.read_text(encoding="utf-8")
    block = "file:\n" + "".join(f"  {name}: {copy[name]}\n" for name in ("storage_key", "checksum", "media_type", "bytes"))
    if "\nrights:" not in text:
        raise SystemExit(f"no rights field to place the copy above in {path}")
    if text.startswith("file:") or "\nfile:" in text:
        raise SystemExit(f"{path} already has a stored copy")
    path.write_text(text.replace("\nrights:", "\n" + block + "rights:", 1), encoding="utf-8")


def records(args) -> None:
    """
    Write a record for each Act no record holds yet. Acts an existing record already cites (by key, or by volume
    and page) get no second record: where that record has no stored copy, it gets this one. Treaties printed in the
    Statutes at Large (volume 7 and the TREATY class) are left for matching against the treaty records.
    """
    rows = read_manifest()
    summaries = json.loads(RAW.read_text(encoding="utf-8"))
    titles = {line["granule"]: line["title"] for line in csv.DictReader(GAP_LIST.open(encoding="utf-8"))}
    copies = stored_copies()
    keys, pages, has_file = held_citations()
    taken = set(keys)
    names = NationNames()
    written, attached, review = 0, 0, []
    for granule in sorted(rows, key=lambda g: (int(g.split("-")[1]), g)):
        row = rows[granule]
        summary = summaries.get(granule, {})
        item = shape(granule, summary, summary.get("title") or titles.get(granule, ""))
        copy = copies.get(granule)
        if item["class"] == "TREATY" or item["volume"] == "7":
            review.append({"granule": granule, "outcome": "treaty: match to a treaty record", "record": "", "title": item["title"]})
            continue
        existing = duplicate_of(item, keys, pages)
        if existing:
            outcome = "already held"
            if copy and not has_file.get(existing):
                attach(Path(keys[existing]), copy)
                has_file[existing] = copy
                attached += 1
                outcome = "already held: copy attached"
            review.append({"granule": granule, "outcome": outcome, "record": existing, "title": item["title"]})
            continue
        key = item["stem"]
        if key in taken:
            key = f"{item['stem']}-{item['volume']}-stat-{granule.split('-Pg')[1].lower()}"
        taken.add(key)
        title, date, volume, page, number = item["title"], item["date"], item["volume"], item["page"], item["number"]
        package = package_of(granule)
        link = DETAILS.format(package=package, granule=granule)
        citation = {"type": "legislation", "title": title, "container-title": "United States Statutes at Large",
                    "volume": volume, "page": page}
        if number:
            citation["number"] = number
        if item["genre"]:
            citation["genre"] = item["genre"]
        citation["author"] = [{"literal": "United States" if item["kind"] == "executive-order" else "United States Congress"}]
        citation["URL"] = link
        if date:
            citation["issued"] = {"date-parts": [[int(part) for part in date.split("-")]]}
        citation["accessed"] = {"date-parts": [[2026, 12, 13]]}
        record = {"key": key, "kind": item["kind"], "citation": citation, "original_link": link, "retrieved": TODAY, "archives": []}
        if copy:
            record["file"] = copy
        record["rights"] = RIGHTS
        record["jurisdictions"] = [{"level": "federal"}]
        nations = nations_in(names, NOT_NATIVE.sub(" ", title))
        if nations:
            record["tribes"] = nations
        record["topics"] = ["indian-statutes"]
        record["found_in"] = [SESSION]
        kind = {"PRIVATELAW": "a private law", "PUBLICLAW": "a public law", "PROCLAMATION": "a proclamation",
                "HCONRES": "a House concurrent resolution", "SCONRES": "a Senate concurrent resolution"}.get(item["class"], "")
        when = f" ({date[:4]})" if date else ""
        short = title if len(title) < 140 else ("Act of " + long_date(date) if date else title)
        indigo = f"{short}, {number + ', ' if number else ''}{volume} Stat. {page}{when}"
        if item["class"] == "PROCLAMATION" and number and date and short.startswith("Act of "):
            indigo = f"{number}, {volume} Stat. {page} ({long_date(date)})"
        record["notes"] = (f"Indigo Book citation: {indigo}. Statutes at Large, volume {volume}, page {page} ({granule} on GovInfo"
                           + (f", where it is {kind}" if kind else "") + "). "
                           + ("The stored copy is that slip of the Statutes at Large. " if copy else "No copy is stored; the page links GovInfo's. ")
                           + "Found by a GovInfo title search for Acts naming Indians, tribes or nations that no record cited (corpus gap rank 1, Dec. 13, 2026), "
                           + "so a few may be sections of larger Acts or name a place rather than a people. "
                           + ("Nations matched from the title by name. " if nations else "")
                           + "Generated by scripts/law/indian_statutes.py from GovInfo's metadata; Unverified.")
        if row["status"] != "done" and not copy:
            record["notes"] += f" Download status: {row['status']}."
        path = SOURCES / key[0] / f"{key}.yaml"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(dump(record), encoding="utf-8")
        written += 1
    with REVIEW.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, ["granule", "outcome", "record", "title"], lineterminator="\n")
        writer.writeheader()
        writer.writerows(review)
    print(f"{written} records written; {sum(1 for r in review if r['outcome'].startswith('already'))} already held "
          f"({attached} given this copy); {sum(1 for r in review if r['outcome'].startswith('treaty'))} treaties left for matching")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    steps = parser.add_subparsers(dest="step", required=True)
    steps.add_parser("plan").set_defaults(run=plan)
    step = steps.add_parser("fetch")
    step.add_argument("--work", required=True)
    step.add_argument("--streams", type=int, default=16)
    step.set_defaults(run=fetch)
    step = steps.add_parser("file")
    step.add_argument("--work", required=True)
    step.add_argument("--streams", type=int, default=16)
    step.set_defaults(run=file)
    steps.add_parser("records").set_defaults(run=records)
    args = parser.parse_args()
    args.run(args)


if __name__ == "__main__":
    main()
