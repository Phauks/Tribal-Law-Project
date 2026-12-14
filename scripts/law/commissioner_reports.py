#!/usr/bin/env python3
"""Annual Reports of the Commissioner of Indian Affairs, 1825-1845 and 1929-1932 (corpus gap rank 13, Dec. 13, 2026).

The reports run from 1824 to 1932. Our Serial Set records held about 25 years between 1846 and 1899; the reports of
1899-1920 are the Indian Affairs volumes of the Interior Department's annual reports, which GovInfo holds as Serial
Set documents and scripts/law/serial_set_govinfo.py stores with the rest of that gap. This script takes the years
before 1846 and after 1920 that a script can reach (Trevor approved collecting them on Dec. 13, 2026, thread "Collect
the congressional record gaps"):

- 1825: the Indian Office's report is among the documents accompanying President Adams's first annual message, which
  GovInfo holds as a Serial Set package (stored whole, unchanged).
- 1826-1845: the Internet Archive item 1826-report-from-the-indian-office, which holds one PDF a year, each named
  by its uploader after the report's own title and pages ("1832 Report from the office of Indian affairs, pp.
  159-178"). They are stored unchanged and checked against the Archive's MD5.
- 1929-1932: the Prelinger Library's bound volume on the Internet Archive (usindianaffairs29usdorich).

- 1921-1928: not reachable by script (HathiTrust refuses scripts; the University of Wisconsin Digital Collections item
  AH64S4VDDFXXVS87, which covers 1921-1932, disallows Anthropic's crawler in its robots.txt). With Trevor's permission
  (Dec. 14, 2026) a tab in his Chrome fetched each page's own JPEG from the collection and put each year's pages, in
  order and unchanged, into one PDF (images only, no text layer); Trevor sent the eight PDFs through Intake. Their
  SHA-256s, taken in the browser when the PDFs were made, are in
  research/acquisition/commissioner-reports/wisconsin-checksums.csv; the intake step files an upload only when its
  bytes match.

Still missing: the Indian Affairs volume for fiscal 1914 (Serial Set 6815, not on GovInfo; HathiTrust only).

Steps:
  fetch    Download each file into the bucket (commissioner-reports/<file>); the manifest records each file.
  intake   File the 1921-1928 PDFs sent through Intake (wisconsin-uploads.csv): check each against its SHA-256, copy
           it inside the bucket to commissioner-reports/<file>, and answer the site with intake/filed/<reference>.json
           once the site has left the upload's note (run again until every upload is answered).
  index    Add the stored files to the capture index (through capture_index.write_rows).
  records  Write one record per report year, Unverified.

Usage:
  python3 scripts/law/commissioner_reports.py fetch | intake | index | records
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import re
import subprocess
import sys
import tempfile
import unicodedata
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/captures"))
import mirror_captures  # noqa: E402

SCRIPT = "scripts/law/commissioner_reports.py"
FOLDER = ROOT / "research/acquisition/commissioner-reports"
MANIFEST = FOLDER / "manifest.csv"
FIELDS = ["id", "url", "expected_bytes", "status", "http_status", "bytes", "sha256", "r2_key", "fetched", "note"]
AGENT = "TribalLawProject/1.0 (research archive)"
TOPIC = "commissioner-reports"
SESSION = "2026-12-13-congressional-record-gaps"
SOURCES = ROOT / "content/sources"
ITEM = "1826-report-from-the-indian-office"

# (years the file covers, file name in the Internet Archive item, MD5 from the item's file list)
ARCHIVE_FILES = [
    ("1826", "1826 Report from the Indian Office.pdf", "0247847b0561d79be51cc6fa0896926b"),
    ("1827", "1827 documents from the War Department, accompanying the president's message to Congress, pp. [unnumbered]-158.pdf", "ff47ba451affe7c2c4c41c0624a2f807"),
    ("1828", "1828 Report on Indian affairs, pp. [unnumbered]-24.pdf", "b8b3093b3c99e140cf785bc7bca4059c"),
    ("1829", "1829 Report on Indian affairs, pp. [unnumbered]-194.pdf", "57d88ea8d07c1648863c541004c4c4f4"),
    ("1830", "1830 Report on Indian affairs, pp. [unnumbered]-36.pdf", "84cc732ff53ec5b1cf0ea2c128ea4166"),
    ("1831", "1831 Report from the superintendent of Indian affairs, November, pp. [unnumbered]-204.pdf", "8252e1393170ffbe68125fa347f1a6f0"),
    ("1832", "1832 Report from the office of Indian affairs, pp. 159-178.pdf", "48e16e779b36a9d9a0d3aa1de34314c8"),
    ("1833", "1833 Report on Indian affairs, pp. [unnumbered]-266.pdf", "8e3ffff469ce08415e7c85800b26b995"),
    ("1834", "1834 Regulating the Indian Department, pp. [unnumbered]-131.pdf", "9c4d6e9ce20b155b74fd9c5db742dd4b"),
    ("1835", "1835 Report on Indian affairs, pp. [unnumbered]-300.pdf", "a11908de20ac847cee94ea7f1136d8d6"),
    ("1836", "1836 Annual Report of the Commissioner of Indian Affairs.pdf", "f567f83b1bdba165b1510a3ce552d05b"),
    ("1837", "1837-38 Annual Report of the Commissioner of Indian Affairs.pdf", "8e9a09d2680cf1b13abdb1e99e554f65"),
    ("1838", "1838 Annual Report of the Commissioner of Indian Affairs.pdf", "ff4c4de5d6a8545a1faf87bbddf729b7"),
    ("1839", "1839 Report of the commissioner of Indian affairs, pp. 327-528.pdf", "4123f48c0fd9259bf90b5d38a30f2576"),
    ("1840", "1840 Annual Report of the Commissioner of Indian Affairs.pdf", "d06e2343e1a69bf8ab274f64c16b9128"),
    ("1841", "1841 Annual Report of the Commissioner of Indian Affairs.pdf", "172fef880a903132e293be999047309d"),
    ("1842", "1842 Annual Report of the Commissioner of Indian Affairs.pdf", "54469593ced09acadfe4fa518f6c7441"),
    ("1843", "1843 Annual Report of the Commissioner of Indian Affairs.pdf", "1551a637ffd6981b177c557a961141af"),
    ("1844", "1844-45 Annual Report of the Commissioner of Indian Affairs.pdf", "8d7805982b0a8272c57a31e67f7184ea"),
    ("1845", "1845 Annual Report of the Commissioner of Indian Affairs.pdf", "4bc431d9f4276ed7b64a29fc51f2ad01"),
]
GOVINFO_1825 = "SERIALSET-00125_00_00-004-0002-0000"
PRELINGER = ("usindianaffairs29usdorich", "b65bc5639e8e8b5862d8cfa7d0fe2ad2")
WISCONSIN = "AH64S4VDDFXXVS87"
WISCONSIN_CHECKSUMS = FOLDER / "wisconsin-checksums.csv"
WISCONSIN_UPLOADS = FOLDER / "wisconsin-uploads.csv"
# The title of each year's part, as the Wisconsin item lists it.
WISCONSIN_TITLES = {
    1921: "Report of the Commissioner of Indian Affairs to the Secretary of the Interior for the fiscal year ended June 30, 1921",
    1922: "Report of the Commissioner of Indian Affairs to the Secretary of the Interior for the fiscal year ended June 30, 1922",
    1923: "Report of the Commissioner of Indian Affairs to the Secretary of the Interior for the fiscal year ended June 30, 1923",
    1924: "Annual report of the Commissioner of Indian Affairs to the Secretary of the Interior for fiscal year ended June 30, 1924",
    1925: "Annual report of the Commissioner of Indian Affairs to the Secretary of the Interior for fiscal year ended June 30, 1925",
    1926: "Annual report of the Commissioner of Indian Affairs to the Secretary of the Interior for fiscal year ended June 30, 1926",
    1927: "Extracts from the annual report of the Secretary of the Interior fiscal year, 1927, relating to the Bureau of Indian affairs",
    1928: "Extracts from the annual report of the Secretary of the Interior fiscal year, 1928, relating to the Bureau of Indian affairs",
}


def wisconsin_rows() -> list[dict]:
    with WISCONSIN_CHECKSUMS.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def entries() -> list[dict]:
    out = [{"id": "1825", "years": "1825", "url": f"https://www.govinfo.gov/content/pkg/{GOVINFO_1825}/pdf/{GOVINFO_1825}.pdf",
            "key": f"{TOPIC}/1825-{GOVINFO_1825}.pdf", "md5": "", "source": "govinfo",
            "title": "Documents accompanying the President's message to Congress, at the commencement of the first session of the Nineteenth Congress"}]
    for years, name, md5 in ARCHIVE_FILES:
        slug = re.sub(r"[^a-z0-9]+", "-", name.removesuffix(".pdf").lower()).strip("-")
        out.append({"id": years, "years": years, "url": f"https://archive.org/download/{ITEM}/{urllib.parse.quote(name)}",
                    "key": f"{TOPIC}/{slug}.pdf", "md5": md5, "source": "archive", "title": name.removesuffix(".pdf")})
    item, md5 = PRELINGER
    out.append({"id": "1929-1932", "years": "1929-1932", "url": f"https://archive.org/download/{item}/{item}.pdf", "key": f"{TOPIC}/{item}.pdf",
                "md5": md5, "source": "prelinger",
                "title": "Annual report of the Commissioner of Indian Affairs to the Secretary of the Interior for the fiscal year ended June 30, 1929 to 1932"})
    for row in wisconsin_rows():
        out.append({"id": row["year"], "years": row["year"], "url": f"https://search.library.wisc.edu/digital/{WISCONSIN}/pages/{row['first_page']}",
                    "key": f"{TOPIC}/{row['file']}", "md5": "", "source": "wisconsin", "title": WISCONSIN_TITLES[int(row["year"])],
                    "file": row["file"], "pages": row["pages"], "sha256": row["sha256"], "bytes": row["bytes"]})
    return sorted(out, key=lambda entry: entry["id"])


def read_manifest() -> dict[str, dict]:
    if not MANIFEST.exists():
        return {}
    with MANIFEST.open(encoding="utf-8", newline="") as handle:
        return {row["id"]: row for row in csv.DictReader(handle)}


def write_manifest(rows: dict[str, dict]) -> None:
    FOLDER.mkdir(parents=True, exist_ok=True)
    with MANIFEST.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(sorted(rows.values(), key=lambda row: row["id"]))


def digest(path: Path, kind: str) -> str:
    value = hashlib.new(kind)
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            value.update(block)
    return value.hexdigest()


def fetch(args) -> None:
    rows = read_manifest()
    s3, bucket = mirror_captures.client(), mirror_captures.bucket_name()
    work = Path(tempfile.mkdtemp(prefix="commissioner-reports-"))
    for entry in entries():
        if entry["source"] == "wisconsin":
            continue
        row = rows.setdefault(entry["id"], {"id": entry["id"], "url": entry["url"], "expected_bytes": "", "status": "todo"})
        if row["status"] == "done":
            continue
        path = work / "file.pdf"
        result = subprocess.run(["curl", "-sL", "--retry", "5", "-m", "3600", "-A", AGENT, "-o", str(path), "-w", "%{http_code}", entry["url"]],
                                capture_output=True, text=True)
        code = result.stdout.strip()
        row.update(http_status=code, fetched=dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"))
        problem = ""
        if code != "200" or not path.exists() or path.read_bytes()[:5] != b"%PDF-":
            problem = f"HTTP {code}, curl exit {result.returncode}, or not a PDF"
        elif entry["md5"] and digest(path, "md5") != entry["md5"]:
            problem = "MD5 differs from the Internet Archive's file list"
        if problem:
            row.update(status="failed", note=problem)
            print(f"{entry['id']}: {problem}", flush=True)
        else:
            sha = digest(path, "sha256")
            if mirror_captures.store(s3, bucket, entry["key"], digest=sha, content_type="application/pdf", path=path):
                row.update(status="done", bytes=str(path.stat().st_size), sha256=sha, r2_key=entry["key"], note="")
                print(f"{entry['id']}: stored, {path.stat().st_size / 1e6:.1f} MB", flush=True)
            else:
                row.update(status="failed", note="the bucket's copy does not match")
        path.unlink(missing_ok=True)
        write_manifest(rows)


def intake(args) -> None:
    """File the 1921-1928 uploads. An upload's bytes are filed once its virus check is clean (wisconsin-uploads.csv
    names each upload's reference and key, read from the site's uploads table); the site is answered once it has
    moved the upload on and left its note at intake/waiting/, so a later run answers whatever is still open."""
    import intake_uploads

    rows = read_manifest()
    s3, bucket = mirror_captures.client(), mirror_captures.bucket_name()
    wanted = {entry["file"]: entry for entry in entries() if entry["source"] == "wisconsin"}
    with WISCONSIN_UPLOADS.open(encoding="utf-8", newline="") as handle:
        uploads = {row["file"]: row for row in csv.DictReader(handle)}
    for name, entry in sorted(wanted.items()):
        upload = uploads.get(name)
        if not upload:
            print(f"{entry['id']}: not sent yet", flush=True)
            continue
        reference = upload["reference"]
        row = rows.setdefault(entry["id"], {"id": entry["id"], "url": entry["url"], "expected_bytes": entry["bytes"], "status": "todo"})
        if row["status"] != "done":
            if intake_uploads.deep_hash(s3, bucket, upload["upload_key"]) != entry["sha256"]:
                row.update(status="failed", note=f"{reference} does not match the SHA-256 taken when the PDF was made")
                print(f"{entry['id']}: {row['note']}", flush=True)
                write_manifest(rows)
                continue
            s3.copy_object(Bucket=bucket, Key=entry["key"], CopySource={"Bucket": bucket, "Key": upload["upload_key"]}, MetadataDirective="REPLACE",
                           ContentType="application/pdf",
                           Metadata={"sha256": entry["sha256"], "captured": dt.date.today().isoformat(), "records": record_key(entry)})
            if mirror_captures.remote_state(s3, bucket, entry["key"]) != (int(entry["bytes"]), entry["sha256"]) \
                    or intake_uploads.deep_hash(s3, bucket, entry["key"]) != entry["sha256"]:
                sys.exit(f"{entry['id']}: the copy at {entry['key']} failed its check")
            row.update(status="done", http_status="", bytes=entry["bytes"], sha256=entry["sha256"], r2_key=entry["key"],
                       fetched=dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"), note=f"sent through Intake as {reference}")
            write_manifest(rows)
            print(f"{entry['id']}: filed {reference} as {entry['key']}", flush=True)
        if mirror_captures.remote_state(s3, bucket, f"intake/waiting/{reference}.json"):
            intake_uploads.write_note(s3, bucket, "filed", reference, {"reference": reference, "captureKey": entry["key"], "sha256": entry["sha256"]})
            print(f"{entry['id']}: answered the site for {reference}", flush=True)
        else:
            print(f"{entry['id']}: {reference} not yet moved on by the site (open Intake), so not answered yet", flush=True)


def record_key(entry: dict) -> str:
    return f"commissioner-of-indian-affairs-annual-report-{entry['years']}"


def obtained(entry: dict) -> str:
    return {"govinfo": "downloaded from GovInfo", "archive": f"downloaded from the Internet Archive (item {ITEM})",
            "prelinger": "downloaded from the Internet Archive (Prelinger Library scan)",
            "wisconsin": f"page images from University of Wisconsin Digital Collections item {WISCONSIN}, put into one PDF in Trevor's Chrome and sent through Intake"}[entry["source"]]


def index(args) -> None:
    rows = mirror_captures.load_index()
    known = {row["key"] for row in rows}
    manifest = read_manifest()
    added = 0
    for entry in entries():
        row = manifest.get(entry["id"])
        if not row or row["status"] != "done" or entry["key"] in known:
            continue
        new = mirror_captures.index_row(
            key=entry["key"], size=int(row["bytes"]), digest=row["sha256"], media="application/pdf", topic=TOPIC,
            title=f"Annual Report of the Commissioner of Indian Affairs, {entry['years']} ({entry['title']})", nations="",
            obtained=f"{obtained(entry)} by {SCRIPT}, {row['fetched'][:10]}", links=[entry["url"]], record=record_key(entry),
            redistribution="yes", rights="Public domain: a report of the United States Office of Indian Affairs (17 U.S.C. § 105).", existing_keys=known)
        new["captured"] = row["fetched"][:10]
        rows.append(new)
        known.add(entry["key"])
        added += 1
    mirror_captures.write_index(rows)
    print(f"{added} files added to the capture index")


def records(args) -> None:
    import yaml

    manifest = read_manifest()
    today = dt.date.today()
    for entry in entries():
        row = manifest.get(entry["id"], {})
        first = int(entry["years"][:4])
        details = {"govinfo": f"https://www.govinfo.gov/app/details/{GOVINFO_1825}", "archive": f"https://archive.org/details/{ITEM}/{urllib.parse.quote(entry['title'] + '.pdf')}",
                   "prelinger": f"https://archive.org/details/{PRELINGER[0]}", "wisconsin": entry["url"]}[entry["source"]]
        record = {
            "key": record_key(entry), "kind": "federal-agency-document",
            "citation": {"type": "report", "title": f"Annual Report of the Commissioner of Indian Affairs, {entry['years']}",
                         "author": [{"literal": "United States Office of Indian Affairs"}], "genre": "Annual report", "issued": {"date-parts": [[first]]},
                         "URL": details, "accessed": {"date-parts": [[today.year, today.month, today.day]]}},
            "original_link": details, "retrieved": today.isoformat(),
        }
        if row.get("status") == "done":
            record["file"] = {"storage_key": row["r2_key"], "checksum": row["sha256"], "media_type": "application/pdf", "bytes": int(row["bytes"])}
        where = {"govinfo": (f"The Indian Office's report for 1825 is among the documents accompanying the President's annual message of "
                             f"December 6, 1825, which are stored whole from GovInfo's package {GOVINFO_1825}; the report's pages within it are not yet marked."),
                 "archive": (f"From the Internet Archive item {ITEM}, whose uploader named the file \"{entry['title']}\"."
                             + (" Before 1832 the report came from the head of the Indian Office in the War Department, before the post of Commissioner existed."
                                if first < 1832 else "")),
                 "prelinger": "The Prelinger Library's bound volume of the reports for the fiscal years 1929 to 1932, from the Internet Archive.",
                 "wisconsin": (f"From the University of Wisconsin Digital Collections item {WISCONSIN}, which lists this part as \"{entry['title']}\". "
                               f"The PDF holds the collection's {entry.get('pages')} page images in order, unchanged, with no text layer."
                               + (" For this year the collection holds the Bureau of Indian Affairs part of the Secretary of the Interior's annual report, not a separate Commissioner's report."
                                  if first >= 1927 else ""))}[entry["source"]]
        record |= {
            "rights": {"status": "no-permission-needed", "basis": "us-government-work",
                       "basis_note": "A report of the United States government, not subject to copyright (17 U.S.C. § 105).", "redistribution": True},
            "jurisdictions": [{"level": "federal"}], "topics": [TOPIC, "indian-affairs-history"],
            "access": {"open": True, "pull_from": ["free-web"]}, "found_in": [SESSION],
            "notes": f"{where} Generated by {SCRIPT}; nobody has read the report against the record yet (Unverified).",
            "review": {"status": "unverified", "by": SCRIPT, "date": today.isoformat(),
                       "checks": [{"check": "listing", "result": "missing", "detail": "Only the file name and catalog entry were read, not the report"}]},
        }
        path = SOURCES / record["key"][0] / f"{record['key']}.yaml"
        path.write_text(unicodedata.normalize("NFC", yaml.safe_dump(record, sort_keys=False, allow_unicode=True, width=float("inf"))), encoding="utf-8")
    print(f"{len(entries())} records written")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["fetch", "intake", "index", "records"])
    args = parser.parse_args()
    {"fetch": fetch, "intake": intake, "index": index, "records": records}[args.command](args)


if __name__ == "__main__":
    main()
