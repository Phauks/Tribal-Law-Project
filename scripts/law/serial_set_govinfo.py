#!/usr/bin/env python3
"""Serial Set documents GovInfo holds that no source record cites (corpus gap rank 8, Dec. 13, 2026).

The corpus gap count (scripts/analysis/corpus_gaps.py) found 1,377 GovInfo Serial Set and Congressional Documents
packages with "Indian" in the title that no record carries in legislative.govinfo_package: 425 issued before 1900
that the University of Oklahoma's index of 1817-1899 did not list, and 952 from 1900 on. Trevor approved collecting
them on Dec. 13, 2026 (thread "Collect the congressional record gaps"). A second list, `candidates`, searches nation
names, "tribe" and "reservation" in titles for packages the first search missed; those rows are read before any is
collected (triage.csv, column keep).

Steps (each resumable; the manifest records every file as it finishes):
  list        Read GovInfo's summary of each package on the gap list (and, with --candidates, the triaged
              candidates marked keep=yes) into research/acquisition/serial-set-govinfo/packages.csv, and start the
              download list (manifest.csv, the playbook's columns).
  candidates  Search GovInfo for the second list and write candidates.csv for reading.
  fetch       Download each package PDF from GovInfo's public address and store it in the bucket at
              serial-set/<package>.pdf, checked by type, size and SHA-256. --minutes stops starting new files.
  index       Add the stored files to the capture index (through capture_index.write_rows).
  records     Write one congressional-document record per stored package, Unverified.

GovInfo's PDFs need no key; the summaries use DATA_GOV_API_KEY. Files go straight from a temporary file to the
bucket, because the session's disk is too small to keep them. The documents are works of the United States
government, so the site serves them (17 U.S.C. § 105).

Usage:
  python3 scripts/law/serial_set_govinfo.py list [--candidates]
  python3 scripts/law/serial_set_govinfo.py candidates
  python3 scripts/law/serial_set_govinfo.py fetch [--workers 12] [--minutes 100]
  python3 scripts/law/serial_set_govinfo.py index
  python3 scripts/law/serial_set_govinfo.py records
"""
from __future__ import annotations

import argparse
import concurrent.futures
import csv
import datetime as dt
import hashlib
import html
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/captures"))
sys.path.insert(0, str(ROOT / "scripts/law"))
import mirror_captures  # noqa: E402

SCRIPT = "scripts/law/serial_set_govinfo.py"
FOLDER = ROOT / "research/acquisition/serial-set-govinfo"
GAP_LIST = ROOT / "research/data-roadmap/2026-12-13-corpus-gaps/serial-set-not-held.csv"
PACKAGES = FOLDER / "packages.csv"
MANIFEST = FOLDER / "manifest.csv"
CANDIDATES = FOLDER / "candidates.csv"
TRIAGE = FOLDER / "triage.csv"
SOURCES = ROOT / "content/sources"
TOPIC = "serial-set"
SESSION = "2026-12-13-congressional-record-gaps"
AGENT = "TribalLawProject/1.0 (research archive)"
SERVICE = "https://api.govinfo.gov"
MANIFEST_FIELDS = ["id", "url", "expected_bytes", "status", "http_status", "bytes", "sha256", "r2_key", "fetched", "note"]
PACKAGE_FIELDS = ["package", "list", "date_issued", "date_not_specified", "title", "document_type", "chamber", "congress", "session", "document_number",
                  "serial_number", "volume", "pages", "sudoc", "subjects"]
GOVERNMENT = {"status": "no-permission-needed", "basis": "us-government-work",
              "basis_note": "A document of the United States Congress, not subject to copyright (17 U.S.C. § 105).",
              "redistribution": True}


def key() -> str:
    value = os.environ.get("DATA_GOV_API_KEY")
    if not value:
        sys.exit("Set DATA_GOV_API_KEY (the api.data.gov key) first.")
    return value


def get_json(url: str, body: dict | None = None) -> dict:
    data = json.dumps(body).encode() if body is not None else None
    for attempt in range(6):
        request = urllib.request.Request(url, data=data, headers={"User-Agent": AGENT, **({"Content-Type": "application/json"} if data else {})})
        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            if error.code == 404:
                return {}
            if error.code not in (429, 500, 502, 503, 504):
                raise
        except (urllib.error.URLError, TimeoutError):
            pass
        time.sleep([2, 4, 8, 16, 60, 60][attempt])
    raise RuntimeError(f"GovInfo did not answer: {url.split('?')[0]}")


def search(query: str) -> list[dict]:
    results, mark = [], "*"
    while True:
        page = get_json(f"{SERVICE}/search?api_key={key()}", {"query": query, "pageSize": 1000, "offsetMark": mark})
        results += page.get("results", [])
        if not page.get("results") or page.get("offsetMark") in (None, mark):
            return results
        mark = page["offsetMark"]


def read_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: Path, fields: list[str], rows: list[dict], sort: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, lineterminator="\n", extrasaction="ignore")
        writer.writeheader()
        writer.writerows(sorted(rows, key=lambda row: row[sort]))


def pdf_link(package: str) -> str:
    return f"https://www.govinfo.gov/content/pkg/{package}/pdf/{package}.pdf"


def summary_row(package: str, which: str) -> dict:
    found = get_json(f"{SERVICE}/packages/{package}/summary?api_key={key()}")
    serial = found.get("serialSet") or {}
    topics = (found.get("subjects") or {}).get("topics") or []
    return {"package": package, "list": which, "date_issued": found.get("dateIssued", ""),
            "date_not_specified": found.get("dateIssuedNotSpecified", ""), "title": " ".join(found.get("title", "").split()),
            "document_type": found.get("documentType", ""), "chamber": found.get("chamber", ""), "congress": found.get("congress", ""),
            "session": found.get("session", ""), "document_number": found.get("documentNumber", ""), "serial_number": serial.get("serialSetNumber", ""),
            "volume": found.get("volume", ""), "pages": found.get("pages", ""), "sudoc": found.get("suDocClassNumber", ""),
            "subjects": "; ".join(topics)}


def list_packages(args) -> None:
    wanted = {row["package"]: "titled" for row in read_csv(GAP_LIST)}
    if args.candidates:
        for row in read_csv(TRIAGE):
            if row.get("keep") == "yes":
                wanted.setdefault(row["package"], "candidate")
    have = {} if args.refresh else {row["package"]: row for row in read_csv(PACKAGES)}
    todo = [package for package in wanted if package not in have]
    print(f"{len(wanted)} packages listed, {len(todo)} summaries to read", flush=True)
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        for row in pool.map(lambda package: summary_row(package, wanted[package]), todo):
            have[row["package"]] = row
    write_csv(PACKAGES, PACKAGE_FIELDS, list(have.values()), "package")
    manifest = {row["id"]: row for row in read_csv(MANIFEST)}
    for package in have:
        manifest.setdefault(package, {"id": package, "url": pdf_link(package), "expected_bytes": "", "status": "todo"})
    write_csv(MANIFEST, MANIFEST_FIELDS, list(manifest.values()), "id")
    pages = sum(int(row["pages"]) for row in have.values() if row["pages"].isdigit())
    print(f"{len(have)} packages, {pages:,} pages; manifest {len(manifest)} rows")


# ---------------------------------------------------------------- the second list

CANDIDATE_TERMS = ["tribe", "tribes", "reservation", "reservations", "Pueblo", "Rancheria", "Alaska Native", "Cherokee", "Choctaw", "Chickasaw",
                   "Seminole", "Creek", "Navajo", "Sioux", "Osage", "Menominee", "Klamath", "Chippewa", "Ojibwe", "Winnebago", "Apache",
                   "Comanche", "Kiowa", "Cheyenne", "Arapaho", "Pawnee", "Potawatomi", "Pottawatomie", "Ottawa", "Kickapoo", "Shawnee",
                   "Delaware", "Wyandotte", "Miami", "Peoria", "Quapaw", "Seneca", "Oneida", "Mohawk", "Onondaga", "Iroquois", "Stockbridge",
                   "Nez Perce", "Flathead", "Blackfeet", "Crow", "Shoshone", "Bannock", "Ute", "Paiute", "Hopi", "Zuni", "Papago", "Pima",
                   "Yakima", "Colville", "Spokane", "Puyallup", "Quinaielt", "Makah", "Lummi", "Tulalip", "Umatilla", "Warm Springs",
                   "Modoc", "Mission Indians", "Hoopa", "Yurok", "Omaha", "Ponca", "Otoe", "Sac and Fox", "Iowa", "Kaw", "Kansas Indians",
                   "Wichita", "Caddo", "Mandan", "Arikara", "Gros Ventre", "Assiniboine", "Fort Berthold", "Fort Peck", "Rosebud",
                   "Pine Ridge", "Standing Rock", "Cheyenne River", "Turtle Mountain", "Red Lake", "White Earth", "Leech Lake",
                   "Mille Lac", "Oneida", "Allotment", "allottees", "Eskimo", "Aleut", "Tlingit", "Metlakahtla", "Five Civilized Tribes"]


def candidates(args) -> None:
    held = held_packages() | {row["package"] for row in read_csv(GAP_LIST)}
    found: dict[str, dict] = {}
    for start in range(0, len(CANDIDATE_TERMS), 20):
        terms = " OR ".join(f'title:"{term}"' if " " in term else f"title:{term}" for term in CANDIDATE_TERMS[start:start + 20])
        for collection in ("SERIALSET", "CDOC"):
            for result in search(f"collection:{collection} AND ({terms})"):
                if result["packageId"] not in held:
                    found[result["packageId"]] = result
        print(f"{len(found)} candidates after terms {start + 1}-{start + 20}", flush=True)
    rows = [{"package": package, "date_issued": result.get("dateIssued", ""), "title": " ".join(result.get("title", "").split())}
            for package, result in found.items()]
    write_csv(CANDIDATES, ["package", "date_issued", "title"], rows, "package")
    print(f"{len(rows)} candidates written to {CANDIDATES.relative_to(ROOT)}")


def held_packages(others_only: bool = False) -> set[str]:
    """GovInfo Serial Set and Congressional Documents packages that source records carry; with others_only, leave out
    the records this script wrote, so it can write them again."""
    found = set()
    for path in SOURCES.glob("*/*.yaml"):
        text = path.read_text(encoding="utf-8")
        if others_only and f"by: {SCRIPT}" in text:
            continue
        found.update(re.findall(r"govinfo_package: ((?:SERIALSET|GPO-CDOC)-\S+)", text))
        # A record that links the package's GovInfo page, such as the Kappler volume 2 book record, holds it too.
        found.update(re.findall(r"govinfo\.gov/app/details/((?:SERIALSET|GPO-CDOC)-[\w-]+)", text))
    return found


# ---------------------------------------------------------------- download

def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def fetch(args) -> None:
    manifest = {row["id"]: row for row in read_csv(MANIFEST)}
    known = {row["key"]: row for row in mirror_captures.load_index()}
    todo = [row for row in manifest.values() if row["status"] in ("todo", "failed")]
    print(f"{len(manifest)} in the manifest, {len(todo)} to fetch", flush=True)
    s3, bucket = mirror_captures.client(), mirror_captures.bucket_name()
    lock = threading.Lock()
    work = Path(tempfile.mkdtemp(prefix="serial-set-govinfo-"))
    stop_at = time.time() + args.minutes * 60
    counts = {"done": 0, "bytes": 0, "other": 0}

    def save() -> None:
        write_csv(MANIFEST, MANIFEST_FIELDS, list(manifest.values()), "id")

    def one(row: dict) -> None:
        if time.time() > stop_at:
            return
        package = row["id"]
        r2_key = f"{TOPIC}/{package}.pdf"
        path = work / f"{package}.pdf"
        status, code, note = "failed", "", ""
        if r2_key in known and known[r2_key]["records"]:
            status, note = "skipped", f"already in the capture index for {known[r2_key]['records']}"
        else:
            for attempt in range(5):
                result = subprocess.run(["curl", "-sL", "-m", "1800", "-A", AGENT, "-o", str(path), "-w", "%{http_code}", row["url"]],
                                        capture_output=True, text=True)
                code = result.stdout.strip()
                if code == "200" and path.exists() and path.read_bytes()[:5] == b"%PDF-":
                    status = "done"
                    break
                if code in ("401", "403"):
                    status, note = "refused", "the host refused the request"
                    break
                if code == "404":
                    status, note = "missing", "GovInfo has no PDF at this address"
                    break
                note = f"curl exit {result.returncode}, HTTP {code}" + ("" if code != "200" else ", not a PDF")
                time.sleep([2, 4, 8, 16, 60][attempt])
        if status == "done":
            digest, size = sha256(path), path.stat().st_size
            if mirror_captures.store(s3, bucket, r2_key, digest=digest, content_type="application/pdf", path=path):
                row.update(bytes=str(size), sha256=digest, r2_key=r2_key, note="")
            else:
                status, note = "failed", "the bucket's copy does not match"
        path.unlink(missing_ok=True)
        with lock:
            row.update(status=status, http_status=code, fetched=dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"), note=note)
            if status == "done":
                counts["done"] += 1
                counts["bytes"] += int(row["bytes"])
            else:
                counts["other"] += 1
            save()
            if (counts["done"] + counts["other"]) % 50 == 0:
                print(f"{counts['done']} stored ({counts['bytes'] / 1e9:.2f} GB), {counts['other']} not stored", flush=True)

    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
        list(pool.map(one, todo))
    save()
    left = sum(row["status"] in ("todo", "failed") for row in manifest.values())
    print(f"done: {counts['done']} stored ({counts['bytes'] / 1e9:.2f} GB), {counts['other']} not stored, {left} left to fetch", flush=True)


# ---------------------------------------------------------------- capture index and records

def record_key(package: str) -> str:
    return "serial-set-" + package.removeprefix("SERIALSET-").removeprefix("GPO-").lower().replace("_", "-")


def index(args) -> None:
    packages = {row["package"]: row for row in read_csv(PACKAGES)}
    prefill_page_counts(packages)
    rows = mirror_captures.load_index()
    known = {row["key"] for row in rows}
    added = 0
    for row in read_csv(MANIFEST):
        if row["status"] != "done" or row["r2_key"] in known:
            continue
        package = row["id"]
        year = packages[package]["date_issued"][:4]
        entry = mirror_captures.index_row(
            key=row["r2_key"], size=int(row["bytes"]), digest=row["sha256"], media="application/pdf", topic=TOPIC,
            title=packages[package]["title"] or package, nations="", obtained=f"downloaded from GovInfo by {SCRIPT}, {row['fetched'][:10]}",
            links=[row["url"]], record=record_key(package), redistribution="yes",
            rights=f"Public domain: a document of the United States Congress, {year} (17 U.S.C. § 105).", existing_keys=known)
        entry["captured"] = row["fetched"][:10]
        rows.append(entry)
        known.add(row["r2_key"])
        added += 1
    mirror_captures.write_index(rows)
    print(f"{added} files added to the capture index")


def prefill_page_counts(packages: dict[str, dict]) -> None:
    """Give research/copy-pages.csv each stored file's page count from GovInfo, so the index write need not read every file."""
    path = ROOT / "research/copy-pages.csv"
    counts = {row["sha256"]: row["pages"] for row in read_csv(path)}
    added = 0
    for row in read_csv(MANIFEST):
        pages = packages.get(row["id"], {}).get("pages", "")
        if row["status"] == "done" and row["sha256"] not in counts and pages.isdigit():
            counts[row["sha256"]] = pages
            added += 1
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(["sha256", "pages"])
        for digest in sorted(counts):
            writer.writerow([digest, counts[digest]])
    print(f"{added} page counts taken from GovInfo")


# GovInfo's document types, as the Indigo Book abbreviates them, with the genre the site shows.
DOCUMENT_TYPES = {
    "HDOC": ("H.R. Doc.", "House document"), "HRPT": ("H.R. Rep.", "House report"), "HEXDOC": ("H.R. Exec. Doc.", "House executive document"),
    "HMISDOC": ("H.R. Misc. Doc.", "House miscellaneous document"), "HMDOC": ("H.R. Misc. Doc.", "House miscellaneous document"),
    "SDOC": ("S. Doc.", "Senate document"), "SRPT": ("S. Rep.", "Senate report"), "SEXDOC": ("S. Exec. Doc.", "Senate executive document"),
    "SMISDOC": ("S. Misc. Doc.", "Senate miscellaneous document"), "SMDOC": ("S. Misc. Doc.", "Senate miscellaneous document"),
    "SEXRPT": ("S. Exec. Rep.", "Senate executive report"),
    "HEDOC": ("H.R. Exec. Doc.", "House executive document"), "SEDOC": ("S. Exec. Doc.", "Senate executive document"), "TDOC": ("S. Treaty Doc.", "Senate treaty document"),
}


def ordinal(number: int) -> str:
    if 10 <= number % 100 <= 20:
        return f"{number}th"
    return f"{number}" + {1: "st", 2: "d", 3: "d"}.get(number % 10, "th")


def citation_number(row: dict) -> str:
    """The Indigo Book form, such as "S. Doc. No. 25, 61st Cong., 2d Sess. (1910)"."""
    kind = DOCUMENT_TYPES.get(row["document_type"], ("", ""))[0]
    number = re.match(r"\d+", row["document_number"] or "")
    if not kind or not number or not row["congress"].isdigit():
        return ""
    session = f", {ordinal(int(row['session']))} Sess." if row["session"].isdigit() and 1 <= int(row["session"]) <= 4 else ""
    return f"{kind} No. {number.group(0)}, {ordinal(int(row['congress']))} Cong.{session} ({row['date_issued'][:4]})"


def records(args) -> None:
    import yaml

    packages = {row["package"]: row for row in read_csv(PACKAGES)}
    held = held_packages(others_only=True)
    today = dt.date.today()
    written = skipped = 0
    for entry in read_csv(MANIFEST):
        package = entry["id"]
        row = packages[package]
        if package in held or entry["status"] == "skipped":
            skipped += 1
            continue
        chamber = {"HOUSE": "house", "SENATE": "senate"}.get(row["chamber"].upper(), "congress")
        genre = DOCUMENT_TYPES.get(row["document_type"], ("", "Congressional document"))[1]
        details = f"https://www.govinfo.gov/app/details/{package}"
        title = html.unescape(row["title"]).strip().rstrip(" :;,/") or package
        citation: dict = {"type": "report", "title": title, "genre": genre,
                          "author": [{"literal": {"house": "United States House of Representatives", "senate": "United States Senate"}.get(chamber, "United States Congress")}]}
        number = citation_number(row)
        if number:
            citation["number"] = number
        citation["container-title"] = "U.S. Congressional Serial Set"
        if row["serial_number"]:
            citation["collection-number"] = row["serial_number"]
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", row["date_issued"]):
            # GovInfo gives January 1 when it knows only the year ("dateIssuedNotSpecified": "month-day").
            parts = [int(part) for part in row["date_issued"].split("-")]
            unknown = row.get("date_not_specified", "")
            citation["issued"] = {"date-parts": [parts[:1] if "month" in unknown else parts[:2] if "day" in unknown else parts]}
        if row["pages"].isdigit():
            citation["number-of-pages"] = row["pages"]
        citation |= {"URL": details, "accessed": {"date-parts": [[today.year, today.month, today.day]]}}
        legislative: dict = {"chamber": chamber}
        if row["congress"].isdigit():
            legislative["congress"] = int(row["congress"])
        if row["session"].isdigit() and 1 <= int(row["session"]) <= 4:
            legislative["session"] = int(row["session"])
        legislative["govinfo_package"] = package
        record: dict = {"key": record_key(package), "kind": "congressional-document", "citation": citation, "original_link": details,
                        "retrieved": today.isoformat(), "legislative": legislative}
        if entry["status"] == "done":
            record["file"] = {"storage_key": entry["r2_key"], "checksum": entry["sha256"], "media_type": "application/pdf", "bytes": int(entry["bytes"])}
        subjects = f" GovInfo's subjects: {row['subjects']}." if row["subjects"] else ""
        found = ("GovInfo's search for Serial Set documents with \"Indian\" in the title" if row["list"] == "titled"
                 else "GovInfo's search for Serial Set titles naming a nation, a tribe or a reservation, read and kept by hand")
        record |= {"rights": GOVERNMENT, "jurisdictions": [{"level": "federal"}], "topics": [TOPIC],
                   "access": {"open": True, "pull_from": ["free-web"]}, "found_in": [SESSION],
                   "notes": (f"Found by {found} (corpus gaps, Dec. 13, 2026); GovInfo's package {package}.{subjects} "
                             f"Generated by {SCRIPT} from GovInfo's package summary; nobody has read the document against the record yet (Unverified)."),
                   "review": {"status": "unverified", "by": SCRIPT, "date": today.isoformat(),
                              "checks": [{"check": "listing", "result": "missing", "detail": "Only GovInfo's package summary was read, not the document"}]}}
        path = SOURCES / record["key"][0] / f"{record['key']}.yaml"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(unicodedata.normalize("NFC", yaml.safe_dump(record, sort_keys=False, allow_unicode=True, width=float("inf"))), encoding="utf-8")
        written += 1
    print(f"{written} records written, {skipped} packages already had a record")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    command = sub.add_parser("list")
    command.add_argument("--candidates", action="store_true")
    command.add_argument("--refresh", action="store_true", help="read every summary again")
    sub.add_parser("candidates")
    command = sub.add_parser("fetch")
    command.add_argument("--workers", type=int, default=12)
    command.add_argument("--minutes", type=int, default=100)
    sub.add_parser("index")
    sub.add_parser("records")
    args = parser.parse_args()
    {"list": list_packages, "candidates": candidates, "fetch": fetch, "index": index, "records": records}[args.command](args)


if __name__ == "__main__":
    main()
