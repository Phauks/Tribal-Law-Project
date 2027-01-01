#!/usr/bin/env python3
"""Copies and records for *Decisions of the Department of the Interior* (corpus gap 3; thread "Collect Interior
decisions and Justice opinions", Dec. 13, 2026).

Interior's library serves all 101 volumes as PDFs (https://www.doi.gov/library/collections/law/decisions): volumes
1-52 are the Land Decisions of 1881-1929 ("L.D."), volumes 53-101 the Interior Decisions of 1930-1994 ("I.D.").
Each volume prints the Department's chosen decisions and the Solicitor's opinions of its year, with a table of
decisions and a table of opinions giving each one's first page.

Steps:
  fetch    Download every volume named in the manifest (research/acquisition/interior-decisions/manifest.csv) that is
           still todo or failed, checking that each file is a PDF and writing each row as it finishes, so a run
           that stops resumes where it left off. Files go to --work/pdf/.
  store    Put each volume in the bucket (interior-decisions/volumes/doi_decisions_NNN.pdf) and add it to the
           capture index through scripts/captures/capture_index.write_rows.
  items    Find every decision and opinion each volume prints and say which are about Indian affairs
           (scripts/law/interior_decision_items.py tells how). Writes --work/items.json and the list
           research/acquisition/interior-decisions/items.csv (citation, kind, how it was found; no names for an item
           held back as about a child or a protected person).
  cut      Copy the scan pages of each Indian affairs item into a PDF of its own (--work/items/<key>.pdf). The volume
           itself is never changed. Decisions of the Interior Board of Indian Appeals that already have a record (they
           came from the Board's own files) and items held back are not cut.
  file     Put the cut PDFs in the bucket (interior-decisions/items/<key>.pdf) and add them to the capture index.
  records  Write a book record for each volume and a record for each cut item: a federal-case record for a decision,
           a federal-agency-document record for a Solicitor's opinion, instructions, regulations or a circular.

A decision or opinion about a child or a protected person (its caption or headnotes speak of a minor, a guardian, a
conservator, custody or adoption) is listed by citation only and gets no copy and no record, as the Board of Indian
Appeals' decisions do (decision record 0057).

Usage:
  python3 scripts/law/interior_decisions.py fetch --work DIR
  python3 scripts/law/interior_decisions.py store --work DIR
  python3 scripts/law/interior_decisions.py items --work DIR
  python3 scripts/law/interior_decisions.py cut --work DIR
  python3 scripts/law/interior_decisions.py file --work DIR
  python3 scripts/law/interior_decisions.py records --work DIR
"""
from __future__ import annotations

import argparse
import concurrent.futures
import csv
import datetime as dt
import hashlib
import json
import re
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCES = ROOT / "content/sources"
ITEMS = ROOT / "research/acquisition/interior-decisions/items.csv"
SESSION = "2026-12-13-interior-decisions"
SCRIPT = "scripts/law/interior_decisions.py"
RIGHTS = {"status": "no-permission-needed", "basis": "us-government-work",
          "basis_note": "A work of the United States government, not subject to copyright (17 U.S.C. § 105).", "redistribution": True}
LAND_DECISIONS = "Decisions of the Department of the Interior and General Land Office in Cases Relating to the Public Lands"
INTERIOR_DECISIONS = "Decisions of the Department of the Interior"
BOARDS = {"IBIA": "Interior Board of Indian Appeals", "IBLA": "Interior Board of Land Appeals", "ANCAB": "Alaska Native Claims Appeal Board",
          "IBCA": "Interior Board of Contract Appeals", "IBSMA": "Interior Board of Surface Mining and Reclamation Appeals",
          "IBMA": "Interior Board of Mine Operations Appeals", "OHA": "Office of Hearings and Appeals"}
SMALL = {"a", "an", "and", "as", "at", "by", "for", "from", "in", "into", "of", "on", "or", "the", "to", "under", "upon", "with", "v.", "et", "al."}
MANIFEST = ROOT / "research/acquisition/interior-decisions/manifest.csv"
FIELDS = ["id", "url", "expected_bytes", "status", "http_status", "bytes", "sha256", "r2_key", "fetched", "note"]
HOST = "https://www.doi.gov/sites/default/files/uploads"
TOPIC = "interior-decisions"
AGENT = "TribalLawProject/1.0 (research archive)"
VOLUMES = 101


def volume_name(number: int) -> str:
    return f"doi_decisions_{number:03d}.pdf"


def read_manifest() -> list[dict]:
    if not MANIFEST.exists():
        return [{"id": f"volume-{number:03d}", "url": f"{HOST}/{volume_name(number)}", "expected_bytes": "", "status": "todo",
                 "http_status": "", "bytes": "", "sha256": "", "r2_key": f"{TOPIC}/volumes/{volume_name(number)}", "fetched": "", "note": ""}
                for number in range(1, VOLUMES + 1)]
    with MANIFEST.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def write_manifest(rows: list[dict]) -> None:
    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    rows = sorted(rows, key=lambda row: row["id"])
    with MANIFEST.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def download(row: dict, folder: Path) -> dict:
    """One volume, with the backoff of the acquisition playbook (2, 4, 8, 16, 60 seconds; five tries)."""
    target = folder / row["url"].rsplit("/", 1)[-1]
    for attempt, wait in enumerate((2, 4, 8, 16, 60)):
        time.sleep(1)  # Interior's robots.txt asks for a crawl delay of one second.
        try:
            request = urllib.request.Request(row["url"], headers={"User-Agent": AGENT})
            with urllib.request.urlopen(request, timeout=600) as response:
                status = response.status
                expected = response.headers.get("Content-Length", "")
                data = response.read()
        except urllib.error.HTTPError as error:
            if error.code in (401, 403):
                return {**row, "status": "refused", "http_status": str(error.code)}
            if error.code == 404:
                return {**row, "status": "missing", "http_status": "404"}
            status, data, expected = error.code, b"", ""
        except Exception as error:  # noqa: BLE001 - a network failure is retried, then marked failed
            status, data, expected, note = 0, b"", "", str(error)[:120]
        if data.startswith(b"%PDF") and (not expected or int(expected) == len(data)):
            target.write_bytes(data)
            return {**row, "status": "done", "http_status": str(status), "expected_bytes": expected, "bytes": str(len(data)),
                    "sha256": hashlib.sha256(data).hexdigest(), "fetched": dt.date.today().isoformat(), "note": ""}
        if data and not data.startswith(b"%PDF"):
            return {**row, "status": "refused", "http_status": str(status), "note": "not a PDF (an HTML page came back)"}
        if attempt < 4:
            time.sleep(wait)
    return {**row, "status": "failed", "http_status": str(status), "note": "gave up after five tries"}


def fetch(args) -> None:
    folder = Path(args.work) / "pdf"
    folder.mkdir(parents=True, exist_ok=True)
    rows = read_manifest()
    todo = [row for row in rows if row["status"] in ("todo", "failed")]
    by_id = {row["id"]: row for row in rows}
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        for result in pool.map(lambda row: download(row, folder), todo):
            by_id[result["id"]] = result
            write_manifest(list(by_id.values()))
            print(result["id"], result["status"], result["bytes"], flush=True)
    counts: dict[str, int] = {}
    for row in by_id.values():
        counts[row["status"]] = counts.get(row["status"], 0) + 1
    print(counts)


def store(args) -> None:
    sys.path.insert(0, str(ROOT / "scripts/captures"))
    import capture_index  # noqa: E402
    import mirror_captures  # noqa: E402

    folder = Path(args.work) / "pdf"
    rows = read_manifest()
    index = mirror_captures.load_index()
    filed = {row["key"] for row in index}
    s3 = mirror_captures.client()
    bucket = mirror_captures.bucket_name()
    todo = [row for row in rows if row["status"] == "done" and row["r2_key"] not in filed]

    def put(row: dict):
        path = folder / row["url"].rsplit("/", 1)[-1]
        if hashlib.sha256(path.read_bytes()).hexdigest() != row["sha256"]:
            return row, False
        return row, mirror_captures.store(s3, bucket, row["r2_key"], digest=row["sha256"], content_type="application/pdf", path=path)

    added = 0
    with concurrent.futures.ThreadPoolExecutor(6) as pool:
        for row, stored in pool.map(put, todo):
            if not stored:
                print("not stored or not verified:", row["id"], file=sys.stderr)
                continue
            number = int(row["id"].split("-")[1])
            reporter = "Land Decisions" if number <= 52 else "Interior Decisions"
            index.append(mirror_captures.index_row(
                key=row["r2_key"], size=int(row["bytes"]), digest=row["sha256"], media="application/pdf", topic=TOPIC,
                title=f"Decisions of the Department of the Interior, volume {number} ({reporter})", nations="",
                obtained="downloaded from the Interior Library's Administrative Decisions page (doi.gov) by script",
                links=[row["url"]], record=f"interior-decisions-volume-{number:03d}", redistribution="yes",
                rights="United States government work (17 U.S.C. § 105).", existing_keys=filed))
            filed.add(row["r2_key"])
            added += 1
    capture_index.write_rows(index)
    count_pages({row["sha256"]: folder / row["url"].rsplit("/", 1)[-1] for row in rows if row["status"] == "done"})
    print(f"stored and indexed {added} volumes")


def count_pages(paths: dict[str, Path]) -> None:
    """Add the page count of each new file to research/copy-pages.csv from its local copy (the shared index writer would
    download every uncounted file in the bucket, other threads' files too)."""
    sys.path.insert(0, str(ROOT / "scripts/library"))
    import count_pages as pages  # noqa: E402

    counts = pages.read_existing()
    for digest, path in paths.items():
        if digest not in counts:
            number = pages.pages_in(path, path.name)
            if number:
                counts[digest] = number
    pages.write(counts)


def reporter(volume: int) -> str:
    return "L.D." if volume <= 52 else "I.D."


def describe_volume(path: Path) -> list[dict]:
    sys.path.insert(0, str(ROOT / "scripts/law"))
    import interior_decision_items as finder  # noqa: E402

    number = int(re.search(r"(\d{3})\.pdf$", path.name).group(1))
    try:
        return finder.describe(path, number)
    except Exception as error:  # noqa: BLE001 - a volume no reader opens (096) is reported and skipped
        print(f"volume {number}: {error}", file=sys.stderr)
        return []


def items_step(args) -> None:
    sys.path.insert(0, str(ROOT / "scripts/law"))
    import interior_decision_items as finder  # noqa: E402

    folder = Path(args.work) / "pdf"
    paths = [folder / row["url"].rsplit("/", 1)[-1] for row in read_manifest() if row["status"] == "done"]
    found: list[dict] = []
    with concurrent.futures.ProcessPoolExecutor(8) as pool:
        for result in pool.map(describe_volume, paths):
            found += result
    (Path(args.work) / "items.json").write_text(json.dumps(found, indent=0, ensure_ascii=False), encoding="utf-8")
    ITEMS.parent.mkdir(parents=True, exist_ok=True)
    with ITEMS.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(["volume", "page", "scan_first", "scan_last", "date", "kind", "board", "indian", "candidate", "held_back", "caption"])
        for item in found:
            writer.writerow([item["volume"], item["page"] or "", item["scan_first"], item["scan_last"], item["date"], item["kind"], item["board"],
                             item["indian"], "yes" if item["candidate"] else "", "yes" if item["child"] else "",
                             "" if item["child"] else " / ".join(line for line in item["caption"] if finder.capitals(line))[:200]])
    indian = [item for item in found if item["indian"]]
    print(f"{len(found)} items; {len(indian)} about Indian affairs; {sum(item['candidate'] for item in found)} candidates; "
          f"{sum(item['child'] for item in indian)} of the Indian ones held back")


def title_case(text: str) -> str:
    words = []
    for index, word in enumerate(text.split()):
        lower = word.lower()
        if re.fullmatch(r"(?:[A-Z]\.){2,}|[IVX]+[.,]?|U\.S\.?|IBIA|IBLA|ANCAB|IBCA|ANCSA|BLM", word):
            words.append(word)
        elif index and lower in SMALL:
            words.append(lower)
        else:
            words.append("-".join(part[:1].upper() + part[1:] for part in lower.split("-")))
    return " ".join(words)


def title_of(item: dict) -> tuple[str, str]:
    """The item's name and, in the Land Decisions, its subject heading, from the capitals of its caption."""
    sys.path.insert(0, str(ROOT / "scripts/law"))
    import interior_decision_items as finder  # noqa: E402

    caps = [re.sub(r"\s{2,}", " ", line).strip(" .:;,*'") for line in item["caption"] if finder.capitals(line) and not finder.BOARD.fullmatch(line.strip())]
    caps = [line for line in caps if line and not re.fullmatch(r"(?:(?:DEPARTMENT )?OF THE )?INTERIOR|DECISIONS|OF THE", line)]
    if not caps:
        return f"Untitled item, {item['volume']} {reporter(item['volume'])} {item['page']}", ""
    if item["volume"] <= 52 and len(caps) >= 2 and caps[-1] not in ("INSTRUCTIONS", "REGULATIONS", "CIRCULAR"):
        return title_case(caps[-1]), title_case(" ".join(caps[:-1]))
    joined = re.sub(r"\s+([Vv]\.?)\s+", " v. ", " ".join(caps))
    return title_case(joined), ""


def slug(text: str) -> str:
    return re.sub(r"-+", "-", re.sub(r"[^a-z0-9]+", "-", text.lower())).strip("-")[:70].rstrip("-")


def existing_board_record(item: dict) -> str | None:
    found = re.fullmatch(r"(\d+) IBIA (\d+)", item["board"])
    if not found:
        return None
    matches = sorted(SOURCES.glob(f"*/*-{found.group(1)}-ibia-{found.group(2)}.yaml"))
    return matches[0].stem if matches else None


def existing_opinion_record(item: dict) -> str | None:
    found = re.fullmatch(r"M (\d{5})", item["board"])
    if not found:
        return None
    pattern = re.compile(rf"number: M-{found.group(1)}\b")
    for path in (SOURCES / "s").glob("solicitor-opinion*.yaml"):
        text = path.read_text(encoding="utf-8")
        if pattern.search(text) and SESSION not in text:  # this script's own records are not "existing"
            return path.stem
    return None


SOLICITOR_DATES: dict[str, list[tuple[str, str]]] = {}


def existing_opinion_by_date(item: dict, title: str) -> str | None:
    """A Solicitor's opinion printed without its M-number ("Opinion, October 25, 1934") that already has a record from the
    1917-1974 compilation: same date and at least half the words of the title in common."""
    if not SOLICITOR_DATES:
        for path in (SOURCES / "s").glob("solicitor-opinion*.yaml"):
            text = path.read_text(encoding="utf-8")
            if SESSION in text:
                continue
            issued = re.search(r"date-parts:\n\s*- - (\d{4})\n\s*- (\d{1,2})\n\s*- (\d{1,2})", text)
            name = re.search(r"^  title: (.*)$", text, re.M)
            if issued and name:
                SOLICITOR_DATES.setdefault(f"{int(issued.group(1)):04d}-{int(issued.group(2)):02d}-{int(issued.group(3)):02d}", []).append((path.stem, name.group(1)))
    words = set(re.findall(r"[a-z]{4,}", title.lower()))
    for key, name in SOLICITOR_DATES.get(item["date"], []):
        theirs = set(re.findall(r"[a-z]{4,}", name.lower()))
        if words and len(words & theirs) >= len(words) / 2:
            return key
    return None


def chosen(work: Path) -> list[dict]:
    """The Indian affairs items that get a copy and a record, each with its record key."""
    items = json.loads((work / "items.json").read_text(encoding="utf-8"))
    out, taken, printed = [], set(), set()
    for item in items:
        # Interior's PDFs of volumes 23 and 24 scan some pages twice; the second scan is not another decision.
        place = (item["volume"], item["page"], " ".join(item["caption"]))
        if place in printed:
            continue
        printed.add(place)
        if not item["indian"] or item["child"] or item["page"] is None or existing_board_record(item) or existing_opinion_record(item):
            continue
        title, subject = title_of(item)
        if item["board"].startswith("M ") and (title.startswith("Untitled") or title[:1].isdigit()):
            title = f"Solicitor's Opinion M-{item['board'][2:]}"
        if title.startswith("Untitled") or title[:1].isdigit():  # no caption read: left in the list for a person
            continue
        if item["date"] and existing_opinion_by_date(item, title):
            continue
        opinion = item["board"].startswith("M ")
        base = f"solicitor-opinion-m-{item['board'][2:]}" if opinion else f"{slug(title)}-{item['volume']}-{'ld' if item['volume'] <= 52 else 'id'}-{item['page']}"
        key, number = base, 2
        while key in taken:
            key, number = f"{base}-{number}", number + 1
        taken.add(key)
        out.append({**item, "key": key, "title": title, "subject": subject})
    return out


def cut(args) -> None:
    from pypdf import PdfReader, PdfWriter

    work = Path(args.work)
    (work / "items").mkdir(exist_ok=True)
    picked = chosen(work)
    by_volume: dict[int, list[dict]] = {}
    for item in picked:
        by_volume.setdefault(item["volume"], []).append(item)
    for volume, items in sorted(by_volume.items()):
        reader = PdfReader(str(work / "pdf" / volume_name(volume)), strict=False)
        for item in items:
            target = work / "items" / f"{item['key']}.pdf"
            if target.exists():
                continue
            writer = PdfWriter()
            for index in range(item["scan_first"] - 1, item["scan_last"]):
                writer.add_page(reader.pages[index])
            writer.add_metadata({"/Title": f"{item['title']}, {volume} {reporter(volume)} {item['page']}",
                                 "/Subject": f"Scan pages {item['scan_first']}-{item['scan_last']} of {volume_name(volume)} (Interior Library), copied unchanged"})
            with target.open("wb") as handle:
                writer.write(handle)
    print(f"cut {len(picked)} items from {len(by_volume)} volumes")


def file_items(args) -> None:
    sys.path.insert(0, str(ROOT / "scripts/captures"))
    import capture_index  # noqa: E402
    import mirror_captures  # noqa: E402

    work = Path(args.work)
    picked = chosen(work)
    index = mirror_captures.load_index()
    filed = {row["key"] for row in index}
    s3 = mirror_captures.client()
    bucket = mirror_captures.bucket_name()

    def put(item: dict):
        path = work / "items" / f"{item['key']}.pdf"
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        key = f"{TOPIC}/items/{item['key']}.pdf"
        return item, key, digest, path.stat().st_size, mirror_captures.store(s3, bucket, key, digest=digest, content_type="application/pdf", path=path)

    todo = [item for item in picked if f"{TOPIC}/items/{item['key']}.pdf" not in filed]
    paths = {}
    with concurrent.futures.ThreadPoolExecutor(8) as pool:
        for item, key, digest, size, stored in pool.map(put, todo):
            if not stored:
                print("not stored or not verified:", key, file=sys.stderr)
                continue
            volume = item["volume"]
            index.append(mirror_captures.index_row(
                key=key, size=size, digest=digest, media="application/pdf", topic=TOPIC,
                title=f"{item['title']}, {volume} {reporter(volume)} {item['page']}", nations="",
                obtained=f"scan pages {item['scan_first']}-{item['scan_last']} copied unchanged by script from volume {volume} (doi.gov)",
                links=[f"{HOST}/{volume_name(volume)}"], record=item["key"], redistribution="yes",
                rights="United States government work (17 U.S.C. § 105).", existing_keys=filed))
            filed.add(key)
            paths[digest] = work / "items" / f"{item['key']}.pdf"
    capture_index.write_rows(index)
    count_pages(paths)
    print(f"stored and indexed {len(paths)} items")


def dump(value) -> str:
    import yaml

    return yaml.safe_dump(value, sort_keys=False, allow_unicode=True, width=10_000)


def long_date(value: str) -> str:
    day = dt.date.fromisoformat(value)
    return f"{day:%B} {day.day}, {day.year}"


def volume_years(items: list[dict]) -> dict[int, tuple[int, int]]:
    years: dict[int, list[int]] = {}
    for item in items:
        if item["date"]:
            years.setdefault(item["volume"], []).append(int(item["date"][:4]))
    out = {}
    for volume, found in years.items():
        found.sort()
        middle = found[len(found) // 2]
        kept = [year for year in found if abs(year - middle) <= 3]  # a misread year ("1988" for 1983) is left out
        out[volume] = (kept[0], kept[-1])
    return out


def records(args) -> None:
    sys.path.insert(0, str(ROOT / "scripts/law"))
    from nation_names import NationNames  # noqa: E402
    from ibia_decisions import role_of  # noqa: E402

    work = Path(args.work)
    every = json.loads((work / "items.json").read_text(encoding="utf-8"))
    years = volume_years(every)
    picked = chosen(work)
    copies = {}
    sys.path.insert(0, str(ROOT / "scripts/captures"))
    import capture_index  # noqa: E402
    for row in capture_index.read_rows():
        if row["key"].startswith(f"{TOPIC}/"):
            copies[row["key"]] = {"storage_key": row["key"], "checksum": row["sha256"], "media_type": row["media_type"], "bytes": int(row["bytes"])}
    names = NationNames()
    by_volume: dict[int, list[str]] = {}
    for item in picked:
        by_volume.setdefault(item["volume"], []).append(item["key"])
    written = 0
    for row in read_manifest():
        volume = int(row["id"].split("-")[1])
        key = f"interior-decisions-volume-{volume:03d}"
        first, last = years.get(volume, (None, None))
        citation = {"type": "book", "title": f"{LAND_DECISIONS if volume <= 52 else INTERIOR_DECISIONS}, Vol. {volume}",
                    "author": [{"literal": "U.S. Department of the Interior"}], "publisher": "Government Printing Office",
                    "publisher-place": "Washington, DC", "volume": str(volume)}
        if first:
            citation["issued"] = {"date-parts": [[last]]}
        citation.update({"URL": row["url"], "accessed": {"date-parts": [[2026, 12, 13]]}})
        record = {"key": key, "kind": "book", "citation": citation, "original_link": row["url"], "retrieved": "2026-12-13"}
        if row["r2_key"] in copies:
            record["file"] = copies[row["r2_key"]]
        if by_volume.get(volume):
            record["shares_link_with"] = by_volume[volume]
        span = (f"{first}" if first == last else f"{first}-{last}") if first else "years not read"
        damaged = " Interior's file of this volume is damaged (no reader opens it); another copy is needed." if row["note"] else ""
        record.update({
            "rights": RIGHTS, "topics": ["interior-decisions", "primary-sources"],
            "access": {"open": True, "pull_from": ["free-web"]}, "found_in": [SESSION],
            "notes": (f"Volume {volume} ({reporter(volume)}), decisions of {span} by the dates the script read in it. Downloaded from the Interior "
                      f"Library's Administrative Decisions collection on Dec. 13, 2026; {len(by_volume.get(volume, []))} of its items about Indian "
                      f"affairs have records of their own.{damaged} Generated by {SCRIPT}; not yet read by a person (Unverified)."),
            "review": {"status": "unverified", "by": SCRIPT, "date": "2026-12-13",
                       "checks": [{"check": "listing", "result": "missing", "detail": "Only Interior's PDF was read; the volume was not compared with a library catalog"}]},
        })
        path = SOURCES / "i" / f"{key}.yaml"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(dump(record), encoding="utf-8")
        written += 1
    for item in picked:
        volume = item["volume"]
        source = f"{HOST}/{volume_name(volume)}"
        year = int(item["date"][:4]) if item["date"] and years.get(volume) and years[volume][0] - 1 <= int(item["date"][:4]) <= years[volume][1] + 1 else None
        date_parts = [int(part) for part in item["date"].split("-")] if year else ([years[volume][1]] if volume in years else None)
        report_cite = f"{volume} {reporter(volume)} {item['page']}"
        opinion = item["board"].startswith("M ")
        instructions = item["kind"] in ("circular",) or re.search(r"\b(INSTRUCTIONS|REGULATIONS|CIRCULAR)\b", " ".join(item["caption"]))
        board = re.fullmatch(r"(\d+) (\w+) (\d+)", item["board"])
        copy = copies.get(f"{TOPIC}/items/{item['key']}.pdf")
        named = names.named(item["title"] + " " + item["subject"]) if hasattr(names, "named") else []
        when = f"({long_date(item['date'])})" if year and item["date"] else f"({date_parts[0]})" if date_parts else ""
        if opinion:
            number = "M-" + item["board"][2:]
            citation = {"type": "report", "title": f"{number}: {item['title']}", "author": [{"literal": "U.S. Department of the Interior, Office of the Solicitor"}],
                        "genre": "Solicitor's opinion", "number": number, "container-title": INTERIOR_DECISIONS, "volume": str(volume), "page": str(item["page"])}
            indigo = f"{item['title']}, Op. Sol. Interior {number}, {report_cite} {when.replace('(', '(').strip()}".strip()
            kind = "federal-agency-document"
        elif instructions:
            citation = {"type": "report", "title": item["title"] if not item["subject"] else f"{item['subject']}: {item['title']}",
                        "author": [{"literal": "U.S. Department of the Interior"}], "genre": "Departmental instructions",
                        "container-title": LAND_DECISIONS if volume <= 52 else INTERIOR_DECISIONS, "volume": str(volume), "page": str(item["page"])}
            indigo = f"{citation['title']}, {report_cite} {when}".strip()
            kind = "federal-agency-document"
        else:
            citation = {"type": "legal_case", "title": item["title"], "container-title": reporter(volume), "volume": str(volume), "page": str(item["page"]),
                        "authority": BOARDS.get(board.group(2), "U.S. Department of the Interior") if board else "U.S. Department of the Interior"}
            if item["board"]:
                citation["number"] = item["board"] if board else item["board"].replace(" ", "-")
            indigo = f"{item['title']}, {item['board'] + ', ' if board else ''}{report_cite} {when}".strip()
            kind = "federal-case"
        if date_parts:
            citation["issued"] = {"date-parts": [date_parts]}
        citation.update({"URL": source, "accessed": {"date-parts": [[2026, 12, 13]]}})
        record = {"key": item["key"], "kind": kind, "citation": citation, "original_link": f"{source}#page={item['scan_first']}", "retrieved": "2026-12-13"}
        if copy:
            record["file"] = copy
        others = [other for other in by_volume[volume] if other != item["key"]] + [f"interior-decisions-volume-{volume:03d}"]
        record["shares_link_with"] = others
        record["rights"] = RIGHTS
        record["jurisdictions"] = [{"level": "federal"}]
        nations = [nation for nation, _ in named]
        if nations:
            record["tribes"] = list(dict.fromkeys(nations))
        if kind == "federal-case":
            record["nations_in_case"] = {"checked": "2026-12-13", "named": [{"nation": nation, "named_as": words, "role": role_of(item["title"], words)}
                                                                         for nation, words in dict((nation, words) for nation, words in named).items()]}
        how = {"caption": "its caption names Indians, a tribe or Indian lands", "headnote": "a headnote or syllabus heading is about Indian affairs",
               "board": "it is a decision of the Interior Board of Indian Appeals or the Alaska Native Claims Appeal Board"}[item["indian"]]
        subject = f" Subject heading: {item['subject']}." if item["subject"] else ""
        record.update({
            "topics": ["interior-decisions"] + (["solicitor-opinion"] if opinion else []),
            "access": {"open": True, "pull_from": ["free-web"]}, "found_in": [SESSION],
            "notes": (f"Indigo Book citation: {indigo}.{subject} Printed in volume {volume} of {citation.get('container-title') if kind != 'federal-case' else (LAND_DECISIONS if volume <= 52 else INTERIOR_DECISIONS)} "
                      f"beginning at page {item['page']} (scan pages {item['scan_first']}-{item['scan_last']} of Interior's PDF, copied unchanged). "
                      f"Chosen as about Indian affairs because {how}. Name, date and page read by script from the scan's text layer; "
                      f"the item's end is where the next item begins, so a copy can hold the start of the next. Generated by {SCRIPT}, "
                      f"with the nations matched by name in the name; not yet read by a person (Unverified)."),
            "review": {"status": "unverified", "by": SCRIPT, "date": "2026-12-13",
                       "checks": [{"check": "listing", "result": "missing", "detail": "Found by reading the volume's text, not checked against its table of decisions"}]},
        })
        path = SOURCES / item["key"][0] / f"{item['key']}.yaml"
        if path.exists() and SESSION not in path.read_text(encoding="utf-8"):
            print("key taken by another record, skipped:", item["key"], file=sys.stderr)
            continue
        if path.exists() and (archives := re.search(r"^archives:\n(?:[- ] .*\n)+", path.read_text(encoding="utf-8"), re.M)):
            import yaml

            record.update(yaml.safe_load(archives.group(0)))
        path.write_text(dump(record), encoding="utf-8")
        written += 1
    print(f"wrote {written} records")
    # What readers found in the whole texts goes back over the names and dates the scans garbled.
    import apply_interior_readings  # noqa: E402

    apply_interior_readings.main()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("fetch", "store", "items", "cut", "file", "records"):
        sub.add_parser(name).add_argument("--work", required=True)
    args = parser.parse_args()
    {"fetch": fetch, "store": store, "items": items_step, "cut": cut, "file": file_items, "records": records}[args.command](args)


if __name__ == "__main__":
    main()
