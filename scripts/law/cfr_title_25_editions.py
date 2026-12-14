#!/usr/bin/env python3
"""Source records for each annual edition of Title 25 of the Code of Federal Regulations on GovInfo, 1997 on
(corpus gap rank 4; Trevor, Dec. 13, 2026).

The site holds 25 C.F.R. as it reads now, one record per part (scripts/law/title_25_records.py). These records
add how the regulations read in each past year: one record per volume of each annual edition, revised as of
April 1, stored whole from GovInfo under code-of-federal-regulations/<year>/CFR-<year>-title25-vol<n>.pdf, the
folder the 2025 part copies use. GovInfo holds Title 25 from the 1997 edition on: one volume through 2008, two
from 2009 (parts 1-299 and 300 to the end). Editions before 1997 are not on GovInfo (1938-1969 are at the Library
of Congress; 1970-1996 only in paid services).

Steps:
  fetch    List the volumes on GovInfo, download each PDF into --work and write the manifest
           (research/acquisition/cfr-title-25/manifest.csv, the acquisition playbook's format).
  file     Store the PDFs in the bucket and the capture index (scripts/captures/mirror_captures.py rules).
  records  Write content/sources/c/cfr-25-<year>-edition[-volume-<n>].yaml.

Usage (DATA_GOV_API_KEY set; R2 keys for file):
  python3 scripts/law/cfr_title_25_editions.py fetch --work DIR
  python3 scripts/law/cfr_title_25_editions.py file --work DIR
  python3 scripts/law/cfr_title_25_editions.py records
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/law"))
sys.path.insert(0, str(ROOT / "scripts/captures"))
import capture_index  # noqa: E402
from title_25_records import RIGHTS, dump  # noqa: E402

MANIFEST = ROOT / "research/acquisition/cfr-title-25/manifest.csv"
SOURCES = ROOT / "content/sources"
SESSION = "2026-12-13-cfr-title-25-editions"
TODAY = "2026-12-13"
FIRST, LAST = 1997, 2025
SUMMARY = "https://api.govinfo.gov/packages/{package}/summary?api_key={key}"
PDF = "https://www.govinfo.gov/content/pkg/{package}/pdf/{package}.pdf"
DETAILS = "https://www.govinfo.gov/app/details/{package}"
UA = {"User-Agent": "TribalLawProject/1.0 (research archive)"}
COLUMNS = ["id", "url", "expected_bytes", "status", "http_status", "bytes", "sha256", "r2_key", "fetched", "note"]


def get(url: str) -> tuple[int, bytes]:
    for attempt in range(5):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=600) as response:
                return response.status, response.read()
        except urllib.error.HTTPError as problem:
            if problem.code in (400, 403, 404, 410) or attempt == 4:
                return problem.code, b""
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            if attempt == 4:
                return 0, b""
        import time
        time.sleep(2 ** (attempt + 1))
    return 0, b""


def read_manifest() -> dict[str, dict]:
    if not MANIFEST.exists():
        return {}
    return {row["id"]: row for row in csv.DictReader(MANIFEST.open(encoding="utf-8"))}


def write_manifest(rows: dict[str, dict]) -> None:
    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    with MANIFEST.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, COLUMNS, lineterminator="\n")
        writer.writeheader()
        for key in sorted(rows):
            writer.writerow({column: rows[key].get(column, "") for column in COLUMNS})


def storage_key(package: str) -> str:
    return f"code-of-federal-regulations/{package.split('-')[1]}/{package}.pdf"


def fetch(args) -> None:
    key = os.environ["DATA_GOV_API_KEY"]
    rows = read_manifest()
    work = Path(args.work)
    work.mkdir(parents=True, exist_ok=True)
    for year in range(FIRST, LAST + 1):
        for volume in (1, 2, 3):
            package = f"CFR-{year}-title25-vol{volume}"
            row = rows.get(package)
            if row and row["status"] == "done" and (work / f"{package}.pdf").exists():
                continue
            status, body = get(SUMMARY.format(package=package, key=key))
            if status == 404:
                break
            summary = json.loads(body)
            status, pdf = get(PDF.format(package=package))
            row = {"id": package, "url": PDF.format(package=package), "http_status": status, "r2_key": storage_key(package),
                   "fetched": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                   "note": f"{summary.get('pages', '')} pages; issued {summary.get('dateIssued', '')}"}
            if status == 200 and pdf.startswith(b"%PDF"):
                (work / f"{package}.pdf").write_bytes(pdf)
                row.update(status="done", bytes=len(pdf), sha256=hashlib.sha256(pdf).hexdigest())
                parts = parts_of(work / f"{package}.pdf")
                if parts:
                    row["note"] += f"; parts {parts}"
            else:
                row.update(status="failed")
            rows[package] = row
            print(package, row["status"], row.get("bytes", ""), flush=True)
            write_manifest(rows)


def parts_of(pdf: Path) -> str:
    """The parts a volume holds, from its cover ("Parts 1 to 299"), as "1-299" or "300-end"."""
    text = subprocess.run(["pdftotext", "-f", "1", "-l", "3", str(pdf), "-"], capture_output=True, text=True).stdout
    match = re.search(r"Parts?\s+(\d+)\s+to\s+(\w+)", text, flags=re.I)
    if not match:
        return ""
    end = match.group(2).lower()
    return f"{match.group(1)}-{'end' if end == 'end' else end}"


def file(args) -> None:
    sys.path.insert(0, str(ROOT / "scripts/captures"))
    sys.path.insert(0, str(ROOT / "scripts/library"))
    import count_pages  # noqa: E402
    import mirror_captures  # noqa: E402

    rows = read_manifest()
    index = mirror_captures.load_index()
    known = {r["sha256"] for r in index}
    held = {r["key"] for r in index}
    s3 = mirror_captures.client()
    bucket = os.environ.get("R2_BUCKET", mirror_captures.DEFAULT_BUCKET)
    work = Path(args.work)
    added = []
    for package, row in sorted(rows.items()):
        local = work / f"{package}.pdf"
        if row["status"] != "done" or row["sha256"] in known or row["r2_key"] in held or not local.exists():
            continue
        s3.upload_file(str(local), bucket, row["r2_key"], ExtraArgs={"ContentType": "application/pdf", "Metadata": {
            "sha256": row["sha256"], "captured": TODAY}})
        if mirror_captures.remote_state(s3, bucket, row["r2_key"]) != (local.stat().st_size, row["sha256"]):
            sys.exit(f"verification failed for {row['r2_key']}")
        year, volume = package.split("-")[1], package.split("vol")[1]
        index.append(mirror_captures.index_row(
            key=row["r2_key"], size=local.stat().st_size, digest=row["sha256"], media="application/pdf",
            topic=f"code-of-federal-regulations/{year}", title=f"Code of Federal Regulations, Title 25, Indians, revised as of April 1, {year}, volume {volume}",
            nations="", obtained=f"downloaded from GovInfo (Code of Federal Regulations annual edition) by scripts/law/cfr_title_25_editions.py, {TODAY}",
            links=[row["url"]], record="", redistribution="yes", rights="United States government work (17 U.S.C. § 105).",
            existing_keys={r["key"] for r in index}))
        added.append(index[-1])
        print(f"filed {row['r2_key']}", flush=True)
    tree = work / "tree"
    for row in added:
        link = tree / row["key"]
        if not link.exists():
            link.parent.mkdir(parents=True, exist_ok=True)
            link.symlink_to(work / Path(row["key"]).name)
    # write_index would count every uncounted served PDF from the bucket; count this batch from local copies.
    mirror_captures.count_new_pages = lambda _rows: count_pages.count_new(added, [tree])
    mirror_captures.write_index(index)


def records(args) -> None:
    rows = read_manifest()
    copies = {r["key"]: r for r in capture_index.read_rows()}
    volumes_in: dict[str, int] = {}
    for package in rows:
        year = package.split("-")[1]
        volumes_in[year] = volumes_in.get(year, 0) + 1
    written = 0
    for package, row in sorted(rows.items()):
        if row["status"] != "done":
            continue
        year, volume = package.split("-")[1], int(package.split("vol")[1])
        several = volumes_in[year] > 1
        found = re.search(r"parts (\S+)", row["note"])
        parts = found.group(1) if found else ""
        key = f"cfr-25-{year}-edition" + (f"-volume-{volume}" if several else "")
        span = {"": "", "1-299": "Parts 1 to 299", "300-end": "Parts 300 to End"}.get(parts, f"Parts {parts.replace('-', ' to ')}")
        title = f"Code of Federal Regulations, Title 25, Indians{', ' + span if several and span else ''}, Revised as of April 1, {year}"
        citation = {"type": "legislation", "title": title, "container-title": "Code of Federal Regulations", "volume": "25"}
        if several and parts:
            citation["section"] = "pts. " + parts.replace("-end", " to end")
        citation["author"] = [{"literal": "Office of the Federal Register"}]
        citation["URL"] = DETAILS.format(package=package)
        citation["issued"] = {"date-parts": [[int(year), 4, 1]]}
        citation["accessed"] = {"date-parts": [[2026, 12, 13]]}
        record = {"key": key, "kind": "federal-regulation", "citation": citation, "original_link": DETAILS.format(package=package),
                  "retrieved": TODAY, "archives": []}
        copy = copies.get(row["r2_key"])
        if copy:
            record["file"] = {"storage_key": copy["key"], "checksum": copy["sha256"], "media_type": copy["media_type"], "bytes": int(copy["bytes"])}
        record["rights"] = RIGHTS
        record["jurisdictions"] = [{"level": "federal"}]
        record["found_in"] = [SESSION]
        cited = f"25 C.F.R. {'pts. ' + parts.replace('-end', ' to end') + ' ' if several and parts else ''}({year})"
        record["notes"] = (f"Indigo Book citation: {cited}. The annual edition of Title 25 revised as of April 1, {year}"
                           + (f", volume {volume} of {volumes_in[year]}" if several else ", in one volume")
                           + f" ({row['note'].split(';')[0]}), as GovInfo prints it ({package}). It shows how the regulations read on that date; "
                           "the current text is on the part records (cfr-25-part-<n>). The stored copy is GovInfo's PDF of the whole volume. "
                           "Generated by scripts/law/cfr_title_25_editions.py from GovInfo's metadata; Unverified.")
        path = SOURCES / "c" / f"{key}.yaml"
        path.write_text(dump(record), encoding="utf-8")
        written += 1
    print(f"{written} records written")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    steps = parser.add_subparsers(dest="step", required=True)
    for name, run in (("fetch", fetch), ("file", file)):
        step = steps.add_parser(name)
        step.add_argument("--work", required=True)
        step.set_defaults(run=run)
    steps.add_parser("records").set_defaults(run=records)
    args = parser.parse_args()
    args.run(args)


if __name__ == "__main__":
    main()
