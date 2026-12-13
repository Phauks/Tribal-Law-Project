#!/usr/bin/env python3
"""The Library of Congress's constitutions, bylaws and corporate charters of Native nations from 1934 on (corpus gap
rank 7, Dec. 13, 2026).

The Library's digitized law collection holds the pamphlets the Office of Indian Affairs printed for each constitution
and charter a nation adopted under the Indian Reorganization Act of 1934 and the Oklahoma Indian Welfare Act of 1936.
The project's list of Library of Congress items not yet in our records
(research/harvard-resources/library-of-congress-items-not-in-our-records.csv) names 229 items dated 1934 or later
(or undated). scripts/law/historic_nation_laws.py took the items printed before 1934.

www.loc.gov answers scripts with a browser check (cloud session, Dec. 13, 2026) or a 503 page (GitHub runner), and
the project does not get past either. The Law Library's files answer at tile.loc.gov without one, at
https://tile.loc.gov/storage-services/service/ll/llscd/<item>/<item>.pdf; this script fetches only there, one file
a second. An item that answers otherwise is listed in the manifest (research/acquisition/library-of-congress/
manifest.csv) and left for later.

Each file becomes a source record (tribal-constitution, or other with genre "Corporate charter"), Unverified, with
its copy in the bucket under constitutions/<nation>/, served on the site as the nation's governing document
(decision record 0031). A nation with no constitution on its profile gets a governing_documents entry.

Usage:
  python3 scripts/constitutions/library_of_congress_constitutions.py fetch --work DIR
  python3 scripts/constitutions/library_of_congress_constitutions.py file --work DIR
  python3 scripts/constitutions/library_of_congress_constitutions.py records --work DIR
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import subprocess
import sys
import time
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "law"))
import nation_site_documents as shared  # noqa: E402
from nation_names import NationNames  # noqa: E402

ITEMS = ROOT / "research" / "harvard-resources" / "library-of-congress-items-not-in-our-records.csv"
MANIFEST = ROOT / "research" / "acquisition" / "library-of-congress" / "manifest.csv"
SCRIPT = "scripts/constitutions/library_of_congress_constitutions.py"
SESSION = "2026-12-13-library-of-congress-constitutions"
FIELDS = ["id", "url", "expected_bytes", "status", "http_status", "bytes", "sha256", "r2_key", "fetched", "note"]


def year_of(row: dict) -> int:
    found = re.search(r"1[89]\d\d", f"{row['date']} {row['title']}")
    return int(found.group(0)) if found else 0


def items() -> list[dict]:
    rows = list(csv.DictReader(ITEMS.open(encoding="utf-8")))
    return [row for row in rows if year_of(row) >= 1934 or not year_of(row)]


def tile_url(item: str) -> str:
    return f"https://tile.loc.gov/storage-services/service/ll/llscd/{item}/{item}.pdf"


def read_manifest() -> dict[str, dict]:
    if not MANIFEST.exists():
        return {}
    return {row["id"]: row for row in csv.DictReader(MANIFEST.open(encoding="utf-8"))}


def write_manifest(rows: dict[str, dict]) -> None:
    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    with MANIFEST.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(sorted(rows.values(), key=lambda row: row["id"]))


def fetch(args) -> None:
    work = Path(args.work)
    (work / "files").mkdir(parents=True, exist_ok=True)
    manifest = read_manifest()
    for row in items():
        item = row["loc_item_id"]
        entry = manifest.setdefault(item, {"id": item, "url": tile_url(item), "expected_bytes": "", "status": "todo",
                                           "http_status": "", "bytes": "", "sha256": "", "r2_key": "", "fetched": "", "note": ""})
        if entry["status"] not in ("todo", "failed"):
            continue
        target = work / "files" / f"{item}.pdf"
        result = subprocess.run(["curl", "-s", "-L", "-o", str(target), "-w", "%{http_code}", "-m", "300", "--retry", "3",
                                 "-A", shared.USER_AGENT, entry["url"]], capture_output=True, text=True)
        code = result.stdout.strip()
        entry["http_status"] = code
        entry["fetched"] = shared.TODAY
        if code == "200" and target.exists() and target.read_bytes()[:4] == b"%PDF":
            data = target.read_bytes()
            entry.update(status="done", bytes=str(len(data)), sha256=hashlib.sha256(data).hexdigest(), note="")
        else:
            target.unlink(missing_ok=True)
            entry.update(status="missing" if code in ("404", "410") else "failed",
                         note=f"tile.loc.gov answered {code}; the item's other files are listed only on www.loc.gov, which refuses scripts")
        print(f"{item} {entry['status']} {code} {row['title'][:70]}", flush=True)
        write_manifest(manifest)
        time.sleep(1)
    write_manifest(manifest)


def kind_of(title: str) -> str:
    if re.search(r"(?i)corporate charter|\bcharter\b", title) and not re.search(r"(?i)constitution", title):
        return "charter"
    if re.search(r"(?i)constitution|by-?laws|amendment", title):
        return "constitution"
    return "other"


def clean_title(title: str) -> str:
    return re.sub(r"\s+", " ", title).strip().rstrip(" /.,;:")


MATCHES = ROOT / "research" / "acquisition" / "library-of-congress" / "nation-matches.csv"


def matched(names: NationNames, title: str, item: str = "") -> list[str]:
    """The nations a title names; research/acquisition/library-of-congress/nation-matches.csv settles the titles that
    use an older name (the Papago Tribe) or a band's name, matched by a person."""
    if MATCHES.exists():
        hand = {row["item"]: row["nation"] for row in csv.DictReader(MATCHES.open(encoding="utf-8"))}
        if item in hand:
            return [hand[item]]
    return names.find(title)


def documents(work: Path) -> list[dict]:
    names = NationNames()
    manifest = read_manifest()
    out = []
    for row in items():
        entry = manifest.get(row["loc_item_id"])
        if not entry or entry["status"] != "done":
            continue
        title = clean_title(row["title"])
        nations = matched(names, title, row["loc_item_id"])
        kind = kind_of(title)
        folder = nations[0] if len(nations) == 1 else "_unmatched"
        out.append({"item": row["loc_item_id"], "title": title, "year": year_of(row), "kind": kind, "nations": nations,
                    "path": work / "files" / f"{row['loc_item_id']}.pdf", "sha256": entry["sha256"],
                    "key": (f"constitutions/{folder}/{entry['sha256'][:16]}.pdf" if kind != "other"
                            else f"tribal-law/library-of-congress/{folder}/{entry['sha256'][:16]}.pdf"),
                    "topic": "constitutions" if kind != "other" else "tribal-law",
                    "links": [f"https://www.loc.gov/item/{row['loc_item_id']}/", entry["url"]],
                    "obtained": f"downloaded from the Library of Congress's file server (tile.loc.gov) by {SCRIPT}, {shared.TODAY}",
                    "record": record_key(title, row["loc_item_id"]),
                    "rights": ("A Native nation's governing document, as printed by the Office of Indian Affairs: served on the website "
                               "under decision record 0031; the nation can ask for removal or redaction.")})
    return out


def record_key(title: str, item: str) -> str:
    return f"{shared.slug(title, 70)}-library-of-congress-{item.lower()}"


def file(args) -> None:
    work = Path(args.work)
    stored = shared.file_documents(documents(work))
    manifest = read_manifest()
    for entry in manifest.values():
        if entry["sha256"] in stored:
            entry["r2_key"] = stored[entry["sha256"]]
    write_manifest(manifest)


def records(args) -> None:
    work = Path(args.work)
    index = {row["key"]: row for row in shared.mirror()[0].read_rows()}
    by_sha = {row["sha256"]: row for row in index.values()}
    written = 0
    unmatched = []
    entries: dict[str, list[dict]] = {}
    for document in documents(work):
        stored = by_sha.get(document["sha256"])
        if stored is None:
            continue
        if len(document["nations"]) != 1:
            unmatched.append(document)
        link = document["links"][0]
        record = {
            "key": document["record"], "kind": {"charter": "other", "constitution": "tribal-constitution"}.get(document["kind"], "tribal-code"),
            "citation": {"type": "legislation", "title": document["title"],
                         **({"author": [{"literal": shared.official_name(document["nations"][0])}]} if len(document["nations"]) == 1 else {}),
                         **({"genre": "Corporate charter"} if document["kind"] == "charter" else {}),
                         **({"issued": {"date-parts": [[document["year"]]]}} if document["year"] else {}),
                         "publisher": "Office of Indian Affairs", "URL": link,
                         "accessed": {"date-parts": [[int(part) for part in shared.TODAY.split("-")]]}},
            "original_link": link, "retrieved": shared.TODAY,
            "file": {"storage_key": stored["key"], "checksum": stored["sha256"], "media_type": "application/pdf", "bytes": int(stored["bytes"])},
            "rights": {"status": "no-permission-needed", "basis": "fact-only",
                       "basis_note": ("A Native nation's governing document as the Office of Indian Affairs printed it. Facts are recorded from it, "
                                      "and the copy is served on this site (decision record 0031); the nation can ask to have it taken down."),
                       "redistribution": True},
            "tribes": document["nations"], "jurisdictions": [{"level": "tribal"}], "topics": ["library-of-congress-constitutions"],
            "access": {"open": True, "pull_from": ["free-web"]}, "found_in": [SESSION],
            "notes": (f"From the Library of Congress's digitized law collection (item {document['item']}); the file came from {document['links'][1]}. "
                      f"Generated by {SCRIPT} from the item's catalog title; the nation was matched by name, and nobody has read the "
                      "document against the record yet (Unverified)."),
            "review": {"status": "unverified", "by": SCRIPT, "date": shared.TODAY,
                       "checks": [{"check": "listing", "result": "missing", "detail": "Only the catalog title was read, not the document"}]},
        }
        shared.write_source(record)
        written += 1
        if len(document["nations"]) == 1:
            nation = document["nations"][0]
            profile = yaml.safe_load(shared.profile_path(nation).read_text(encoding="utf-8"))
            has = {d.get("kind") for d in profile.get("governing_documents") or []}
            profile_kind = {"charter": "corporate-charter", "constitution": "constitution"}.get(document["kind"], "law-code")
            if profile_kind not in has or nation in entries:
                entries.setdefault(nation, []).append({
                    "kind": profile_kind, "title": document["title"], **({"year": str(document["year"])} if document["year"] else {}),
                    "link": link, "source": record["key"], "confidence": "medium", "verification": "title-only", "as_of": shared.TODAY,
                    "locator": "Library of Congress catalog title",
                    "note": "Printed by the Office of Indian Affairs; the Library of Congress's copy is served on this site (decision record 0031). Found by script (Unverified)."})
    added = sum(shared.add_profile_documents(nation, list_) for nation, list_ in sorted(entries.items()))
    with (ROOT / "research" / "acquisition" / "library-of-congress" / "unmatched.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(["item", "title", "nations_named"])
        for document in unmatched:
            writer.writerow([document["item"], document["title"], ";".join(document["nations"])])
    print(f"{written} records, {added} profile entries, {len(unmatched)} not matched to one nation")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("step", choices=["fetch", "file", "records"])
    parser.add_argument("--work", required=True)
    args = parser.parse_args()
    {"fetch": fetch, "file": file, "records": records}[args.step](args)


if __name__ == "__main__":
    main()
