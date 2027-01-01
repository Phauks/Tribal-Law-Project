#!/usr/bin/env python3
"""Files and records for the Native notices of the 1936-1993 Federal Register that the first cut missed or left unfiled.

The first cut (scripts/law/federal_register_issues.py, Dec. 14, 2026) joined some notices to their neighbors, and stored
others without a record because they name Indians or tribes only a few times. The corrected cutter read every issue again
(`cut --again`), and a whole reading of each document (federal_register_readings.py) says which ones reach Native people.

research/acquisition/federal-register-1936-1993/additions.csv lists them, one row each:

  id         year/name of the stored file (federal-register/<id>.pdf)
  issue      the GovInfo package
  document   the document's name in the issue's results: its number, or page-N where the scan lost the number
  pdf_pages  the issue's pages that hold it, first-last
  page       the printed page it starts on
  end_page   the printed page it ends on
  origin     again (cut by the second run, to be stored) or stored (already in the bucket without a record)
  decision   add; hold (kept out for review: neither stored nor given a record); leave (not about Native
             people); or drop (stored, but its own paper names no Native people: the first cut kept it for the words of the
             notice printed beside it, so its record goes and its file stays)
  replaces   the stored file the first cut gave this number, which holds another paper; its record goes too
  why        the reason for a hold, a leave or a drop

Steps:
  file      Store the added documents' pages and text from the second run's results and index them.
  records   Take away the records of dropped and replaced files, and write one for each added document whose reading says
            it is about or affects Native people.

  python3 scripts/law/federal_register_additions.py file --results DIR
  python3 scripts/law/federal_register_readings.py table --answers DIR --texts DIR --read-on DATE
  python3 scripts/law/federal_register_additions.py records
  python3 scripts/law/federal_register_readings.py records
"""
from __future__ import annotations

import argparse
import collections
import concurrent.futures
import csv
import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for folder in ("scripts/law", "scripts/captures", "scripts/library"):
    sys.path.insert(0, str(ROOT / folder))
import federal_register_issues as issues  # noqa: E402
import federal_register_readings as reading_rows  # noqa: E402
import mirror_captures  # noqa: E402

ADDITIONS = issues.FOLDER / "additions.csv"
SCRIPT = "scripts/law/federal_register_additions.py"
SUFFIXES = ((".pdf", "application/pdf"), (".txt", "text/plain"))


def additions(*decisions: str) -> list[dict]:
    with ADDITIONS.open(encoding="utf-8", newline="") as handle:
        return [row for row in csv.DictReader(handle) if row["decision"] in (decisions or ("add",))]


def file(args: argparse.Namespace) -> None:
    results = Path(args.results)
    index = mirror_captures.load_index()
    filed = {row["key"] for row in index}
    readings = reading_rows.readings()
    s3, bucket = mirror_captures.client(), mirror_captures.bucket_name()
    jobs = []
    for row in additions():
        for suffix, media in SUFFIXES:
            key = f"federal-register/{row['id']}{suffix}"
            local = results / suffix.replace(".txt", "text").strip(".") / f"{row['issue']}__{row['document']}{suffix}"
            if row["origin"] == "again" and key not in filed:
                jobs.append((row, suffix, media, key, local))

    def put(job: tuple) -> tuple:
        row, suffix, media, key, local = job
        digest = mirror_captures.sha256_of(local)
        content_type = media + ("; charset=utf-8" if suffix == ".txt" else "")
        return job, digest, mirror_captures.store(s3, bucket, key, digest=digest, content_type=content_type, path=local)

    added, failed = [], 0
    with concurrent.futures.ThreadPoolExecutor(args.streams) as pool:
        for (row, suffix, media, key, local), digest, sent in pool.map(put, jobs):
            if not sent:
                print("verification failed", key, file=sys.stderr)
                failed += 1
                continue
            first, last = row["pdf_pages"].split("-")
            obtained = (f"pages {first}-{last} of the issue {row['issue']} downloaded from GovInfo, kept unchanged by {issues.SCRIPT}" if suffix == ".pdf"
                        else f"text layer of pages {first}-{last} of the issue {row['issue']}, read column by column by {issues.SCRIPT}")
            title = (readings.get(row["id"]) or {}).get("title") or "Federal Register document"
            added.append((mirror_captures.index_row(
                key=key, size=local.stat().st_size, digest=digest, media=media, topic="federal-register",
                title=title + (" (text from the scan)" if suffix == ".txt" else ""), nations="", obtained=obtained,
                links=[issues.ISSUE_PDF.format(row["issue"])], record="", redistribution="yes",
                rights="United States government work (17 U.S.C. § 105).", existing_keys=filed), local))
            filed.add(key)
    index += [entry for entry, _ in added]
    import count_pages  # noqa: PLC0415
    with tempfile.TemporaryDirectory() as links:  # page counts come from the local copies, linked under their bucket keys
        for entry, local in added:
            if entry["key"].endswith(".pdf"):
                target = Path(links) / entry["key"]
                target.parent.mkdir(parents=True, exist_ok=True)
                target.symlink_to(local.resolve())
        mirror_captures.count_new_pages = lambda _rows: count_pages.count_new([entry for entry, _ in added], [Path(links)])
        mirror_captures.write_index(index)
    print(f"filed {len(added)} files; {failed} failed")


def key_for(row: dict) -> str:
    """federal-register-<number>, as the first cut names its records; with the year where there is no number or it is taken."""
    year, name = row["id"].split("/")
    plain = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    taken = (issues.SOURCES / "f" / f"federal-register-{plain}.yaml").exists()
    return f"federal-register-{year}-{plain}" if taken or name.startswith("page-") else f"federal-register-{plain}"


def take_away(files: dict[str, dict]) -> int:
    """Remove the records of the stored files that hold another paper, and their names from the other records."""
    readings = reading_rows.readings()
    wrong = {row["id"] for row in additions("drop")}
    wrong |= {row["replaces"] for row in additions() if row["replaces"] and (readings.get(row["id"]) or {}).get("native") in reading_rows.NATIVE}
    gone = set()
    for identifier in sorted(wrong):
        for suffix, _ in SUFFIXES:
            entry = files.get(f"federal-register/{identifier}{suffix}")
            for key in [key for key in re.split(r"[;, ]+", entry["records"]) if key] if entry else []:
                path = issues.SOURCES / "f" / f"{key}.yaml"
                if path.exists() and issues.SESSION in path.read_text(encoding="utf-8"):  # never a record another script wrote
                    path.unlink()
                    gone.add(key)
                if key in gone:
                    entry.update({"title": "Federal Register document", "records": "", "record_kinds": "", "orphan": "yes"})
    for path in (issues.SOURCES / "f").glob("federal-register-*.yaml") if gone else ():
        text = path.read_text(encoding="utf-8")
        if "shares_link_with:" not in text or not any(f"- {key}\n" in text for key in gone):
            continue
        head, rest = text.split("shares_link_with:\n", 1)
        names = re.match(r"(?:- .+\n)+", rest).group(0)
        kept = "".join(line for line in names.splitlines(keepends=True) if line[2:].strip() not in gone)
        path.write_text(head + (f"shares_link_with:\n{kept}" if kept else "") + rest[len(names):], encoding="utf-8")
    return len(gone)


def records(args: argparse.Namespace) -> None:
    index = mirror_captures.load_index()
    files = {row["key"]: row for row in index if row["key"].startswith("federal-register/")}
    readings = reading_rows.readings()
    removed = take_away(files)
    same_issue = collections.defaultdict(set)
    for path in issues.SOURCES.rglob("*.yaml"):
        link = re.search(r"^original_link: \S+/(FR-\d{4}-\d\d-\d\d)/pdf/", path.read_text(encoding="utf-8"), re.M)
        if link:
            same_issue[link.group(1)].add(path.stem)
    written = 0
    waiting = []
    for row in additions():
        pages = files.get(f"federal-register/{row['id']}.pdf")
        reading = readings.get(row["id"])
        if not pages or pages["records"]:
            continue
        if not reading or reading["native"] not in reading_rows.NATIVE:
            waiting.append(row["id"])
            continue
        key = key_for(row)
        path = issues.SOURCES / "f" / f"{key}.yaml"
        if path.exists():
            waiting.append(row["id"])
            continue
        year, month, day = (int(part) for part in row["issue"][3:13].split("-"))
        retrieved = pages["captured"]
        link = issues.ISSUE_PDF.format(row["issue"])
        title = reading["title"] or reading_rows.UNREAD
        citation = {"type": "legislation", "title": title, "container-title": "Federal Register", "container-title-short": "Fed. Reg.",
                    "volume": str(year - 1935)}
        place = f"{year - 1935} Fed. Reg."
        if row["page"]:
            citation["page"] = row["page"] + (f"-{row['end_page']}" if row["end_page"] not in ("", row["page"]) else "")
            place += f" {int(row['page']):,}" if int(row["page"]) >= 10000 else f" {row['page']}"
        if reading["author"]:
            citation["author"] = [{"literal": reading["author"]}]
        if not row["document"].startswith("page-"):
            citation["number"] = f"FR Doc. {re.sub(r'-again[0-9]*$', '', row['document'])}"
        if reading["kind"]:
            citation["genre"] = reading["kind"]
        citation.update({"URL": link, "issued": {"date-parts": [[year, month, day]]},
                         "accessed": {"date-parts": [[int(part) for part in retrieved.split("-")]]}})
        record = {"key": key, "kind": "federal-register-notice", "citation": citation, "original_link": link, "retrieved": retrieved}
        if same_issue[row["issue"]]:
            record["shares_link_with"] = sorted(same_issue[row["issue"]])
        record["file"] = {"storage_key": pages["key"], "checksum": pages["sha256"], "media_type": pages["media_type"], "bytes": int(pages["bytes"])}
        record.update({"rights": issues.RIGHTS, "jurisdictions": [{"level": "federal"}], "access": {"open": True, "pull_from": ["free-web"]},
                       "found_in": [issues.SESSION]})
        first, last = row["pdf_pages"].split("-")
        placed = (f", {place} ({issues.long_date(year, month, day)}). Cut from the day's issue on GovInfo "
                  f"({row['issue']}, pages {first}-{last} of the scan)")
        record["notes"] = reading_rows.notes_for(reading, placed)
        record["review"] = {"status": "unverified", "by": SCRIPT, "date": retrieved,
                            "checks": [{"check": "citation", "result": "missing",
                                        "detail": f"Read from the scanned issue {row['issue']} by script; not compared with the printed page"}]}
        path.write_text(reading_rows.dump(reading_rows.tagged(record, reading)), encoding="utf-8")
        same_issue[row["issue"]].add(key)
        for suffix, _ in SUFFIXES:
            entry = files.get(f"federal-register/{row['id']}{suffix}")
            if entry:
                entry.update({"records": key, "record_kinds": "source", "orphan": "no"})
        written += 1
    if written or removed:
        mirror_captures.count_new_pages = lambda _rows: None  # nothing new to count
        mirror_captures.write_index(index)
    print(f"took away {removed} records and wrote {written}; {len(waiting)} without one: {waiting[:10]}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.strip().split("\n\n")[0])
    steps = parser.add_subparsers(dest="step", required=True)
    step = steps.add_parser("file", help="store the added documents and index them")
    step.add_argument("--results", required=True, help="the folder of the second run's results (issues, pdf, text)")
    step.add_argument("--streams", type=int, default=12, help="files sent to the bucket at once")
    step.set_defaults(run=file)
    steps.add_parser("records", help="write the records").set_defaults(run=records)
    args = parser.parse_args()
    args.run(args)


if __name__ == "__main__":
    main()
