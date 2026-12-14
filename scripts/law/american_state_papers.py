#!/usr/bin/env python3
"""*American State Papers: Indian Affairs*, the two volumes of Class II (corpus gap rank 17, Dec. 13, 2026).

Congress had Gales and Seaton print the documents of its first Congresses in thirty-eight volumes, in ten classes.
Class II, Indian Affairs, has two: volume 1 covers the 1st Congress to the 13th (March 3, 1789, to March 3, 1815;
printed 1832) and volume 2 the 14th to the 19th (December 4, 1815, to March 3, 1827; printed 1834). Trevor approved
collecting them on Dec. 13, 2026 (thread "Collect the congressional record gaps").

The Library of Congress's copies (A Century of Lawmaking) refuse the cloud at www.loc.gov and memory.loc.gov, so the
scans come from the Internet Archive, which holds the University of Pittsburgh Library System's copies; each item's
title page was read to confirm it is Class II. The PDFs are stored unchanged at american-state-papers/<item>.pdf,
checked against the Internet Archive's MD5 and by SHA-256, with the Archive's full text beside them
(<item>.txt). Works of the United States Congress, printed by order of Congress, so the site serves them.

Steps:
  fetch    Download each volume and its text into the bucket; the manifest records each file.
  index    Add the stored files to the capture index (through capture_index.write_rows).
  records  Write one record per volume, Unverified.

Usage:
  python3 scripts/law/american_state_papers.py fetch | index | records
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import subprocess
import sys
import tempfile
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/captures"))
import mirror_captures  # noqa: E402

SCRIPT = "scripts/law/american_state_papers.py"
FOLDER = ROOT / "research/acquisition/american-state-papers"
MANIFEST = FOLDER / "manifest.csv"
FIELDS = ["id", "url", "expected_bytes", "status", "http_status", "bytes", "sha256", "r2_key", "fetched", "note"]
AGENT = "TribalLawProject/1.0 (research archive)"
TOPIC = "american-state-papers"
SESSION = "2026-12-13-congressional-record-gaps"
SOURCES = ROOT / "content/sources"

VOLUMES = [
    {"volume": 1, "item": "americanstatepap_c01unit", "md5": "caf8bee199dfe7cf7f502362f25b20ca", "printed": 1832,
     "span": "1st Congress, 1st Session, to the 13th Congress, 3d Session (March 3, 1789, to March 3, 1815)",
     "editors": ["Walter Lowrie, Secretary of the Senate", "Matthew St. Clair Clarke, Clerk of the House of Representatives"]},
    {"volume": 2, "item": "americanstatepap_d02unit", "md5": "ea57681060e2154764bfb2230458519d", "printed": 1834,
     "span": "14th Congress, 1st Session, to the 19th Congress, 2d Session (December 4, 1815, to March 3, 1827)",
     "editors": ["Walter Lowrie, Secretary of the Senate", "Walter S. Franklin, Clerk of the House of Representatives"]},
]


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


def files() -> list[dict]:
    out = []
    for volume in VOLUMES:
        item = volume["item"]
        out.append({"id": f"{item}.pdf", "url": f"https://archive.org/download/{item}/{item}.pdf", "key": f"{TOPIC}/{item}.pdf",
                    "media": "application/pdf", "md5": volume["md5"], "volume": volume})
        out.append({"id": f"{item}.txt", "url": f"https://archive.org/download/{item}/{item}_djvu.txt", "key": f"{TOPIC}/{item}.txt",
                    "media": "text/plain; charset=utf-8", "md5": "", "volume": volume})
    return out


def digest(path: Path, kind: str) -> str:
    value = hashlib.new(kind)
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            value.update(block)
    return value.hexdigest()


def fetch(args) -> None:
    rows = read_manifest()
    s3, bucket = mirror_captures.client(), mirror_captures.bucket_name()
    work = Path(tempfile.mkdtemp(prefix="american-state-papers-"))
    for entry in files():
        row = rows.setdefault(entry["id"], {"id": entry["id"], "url": entry["url"], "expected_bytes": "", "status": "todo"})
        if row["status"] == "done":
            continue
        path = work / entry["id"]
        result = subprocess.run(["curl", "-sL", "--retry", "5", "-m", "3600", "-A", AGENT, "-o", str(path), "-w", "%{http_code}", entry["url"]],
                                capture_output=True, text=True)
        code = result.stdout.strip()
        row.update(http_status=code, fetched=dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"))
        problem = ""
        if code != "200" or not path.exists():
            problem = f"HTTP {code}, curl exit {result.returncode}"
        elif entry["media"] == "application/pdf" and path.read_bytes()[:5] != b"%PDF-":
            problem = "not a PDF"
        elif entry["md5"] and digest(path, "md5") != entry["md5"]:
            problem = "MD5 differs from the Internet Archive's file list"
        if problem:
            row.update(status="failed", note=problem)
            print(f"{entry['id']}: {problem}", flush=True)
            path.unlink(missing_ok=True)
            continue
        sha = digest(path, "sha256")
        if not mirror_captures.store(s3, bucket, entry["key"], digest=sha, content_type=entry["media"], path=path):
            row.update(status="failed", note="the bucket's copy does not match")
        else:
            row.update(status="done", bytes=str(path.stat().st_size), sha256=sha, r2_key=entry["key"], note="")
            print(f"{entry['id']}: stored, {path.stat().st_size / 1e6:.1f} MB", flush=True)
        path.unlink(missing_ok=True)
        write_manifest(rows)
    write_manifest(rows)


def record_key(volume: dict) -> str:
    return f"american-state-papers-indian-affairs-volume-{volume['volume']}"


def index(args) -> None:
    rows = mirror_captures.load_index()
    known = {row["key"] for row in rows}
    manifest = read_manifest()
    added = 0
    for entry in files():
        row = manifest.get(entry["id"])
        if not row or row["status"] != "done" or entry["key"] in known:
            continue
        volume = entry["volume"]
        title = f"American State Papers, Class II, Indian Affairs, Volume {volume['volume']}"
        new = mirror_captures.index_row(
            key=entry["key"], size=int(row["bytes"]), digest=row["sha256"], media=entry["media"], topic=TOPIC,
            title=title + (" (full text)" if entry["id"].endswith(".txt") else ""), nations="",
            obtained=f"downloaded from the Internet Archive (University of Pittsburgh Library System scan) by {SCRIPT}, {row['fetched'][:10]}",
            links=[entry["url"]], record=record_key(volume), redistribution="yes",
            rights=f"Public domain: printed by order of the United States Congress, {volume['printed']} (17 U.S.C. § 105).", existing_keys=known)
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
    for volume in VOLUMES:
        item = volume["item"]
        pdf = manifest.get(f"{item}.pdf")
        details = f"https://archive.org/details/{item}"
        record = {
            "key": record_key(volume), "kind": "congressional-document",
            "citation": {
                "type": "book", "title": "American State Papers: Documents, Legislative and Executive, of the Congress of the United States",
                "volume": str(volume["volume"]), "collection-title": "Class II, Indian Affairs", "genre": "Compilation of congressional documents",
                "editor": [{"literal": name} for name in volume["editors"]], "publisher": "Gales and Seaton", "publisher-place": "Washington",
                "issued": {"date-parts": [[volume["printed"]]]}, "URL": details,
                "accessed": {"date-parts": [[today.year, today.month, today.day]]}},
            "original_link": details, "retrieved": today.isoformat(),
        }
        if pdf and pdf["status"] == "done":
            record["file"] = {"storage_key": pdf["r2_key"], "checksum": pdf["sha256"], "media_type": "application/pdf", "bytes": int(pdf["bytes"])}
        record["legislative"] = {"chamber": "congress"}
        record |= {
            "rights": {"status": "no-permission-needed", "basis": "us-government-work",
                       "basis_note": "Printed by order of the United States Congress, not subject to copyright (17 U.S.C. § 105).", "redistribution": True},
            "jurisdictions": [{"level": "federal"}], "topics": [TOPIC, "indian-affairs-history"],
            "access": {"open": True, "pull_from": ["free-web"]}, "found_in": [SESSION],
            "notes": (f"Class II, Indian Affairs, volume {volume['volume']}: the documents of the {volume['span']}. "
                      f"Scan of the University of Pittsburgh Library System's copy on the Internet Archive ({item}); the title page was read "
                      f"to confirm the class and volume. The Library of Congress's copy in A Century of Lawmaking refuses scripts from the cloud. "
                      f"Generated by {SCRIPT}; nobody has read the volume against the record yet (Unverified)."),
            "review": {"status": "unverified", "by": SCRIPT, "date": today.isoformat(),
                       "checks": [{"check": "listing", "result": "missing", "detail": "Only the title page and the Internet Archive's catalog entry were read"}]},
        }
        path = SOURCES / record["key"][0] / f"{record['key']}.yaml"
        path.write_text(unicodedata.normalize("NFC", yaml.safe_dump(record, sort_keys=False, allow_unicode=True, width=float("inf"))), encoding="utf-8")
        print(f"wrote {path.relative_to(ROOT)}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["fetch", "index", "records"])
    args = parser.parse_args()
    {"fetch": fetch, "index": index, "records": records}[args.command](args)


if __name__ == "__main__":
    main()
