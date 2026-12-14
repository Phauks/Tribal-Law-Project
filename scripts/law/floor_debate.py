#!/usr/bin/env python3
"""Floor debate on the Acts of Congress the corpus holds (corpus gap rank 9, Dec. 13, 2026).

We hold the text of about 600 federal Acts on Indian affairs but none of the debate in Congress on them. Trevor
approved collecting it on Dec. 13, 2026 (thread "Collect the congressional record gaps"). The way in, from GovInfo:

1. acts     Each federal-statute record that names a Statutes at Large granule (STATUTE-<volume>-Pg<page>); the
            granule's summary names the bill that became the Act (references, collection BILLS: type, number, Congress)
            and the day it was approved. Written to research/acquisition/floor-debate/acts.csv.
2. search   For each bill, GovInfo's full-text search of the Congressional Record in that Congress's days: the bound
            Record (CRECB, 1873 on) for Congresses before the 104th, the daily Record (CREC) from the 104th (1995) on.
            A bound Record hit is a chamber's proceedings for one day (a granule such as GPO-CRECB-1934-pt9-v78-2-1,
            "Senate: May 22, 1934"); the volume's History of Bills and Index are recorded too, but not collected.
            Written to hits.csv (one row per Act and granule) and the download list manifest.csv.
3. fetch    Each chamber-day or article granule's PDF, stored unchanged in the bucket at floor-debate/<granule>.pdf.
4. details  Each granule's MODS record on GovInfo: the Record's volume, the printed pages, the Congress and session,
            the chamber. Written to details.csv.
   index    Each stored granule into research/capture-index.csv, its page count from the printed page range.
5. records  One congressional-document record for each stored granule, citing the Record by volume and page and
            naming, under legislative.laws, the Acts whose bill it names; an Act's page lists them under Legislative
            history.

Debate before 1873 (Annals of Congress, Register of Debates, Congressional Globe) is not on GovInfo; the Library of
Congress's copies refuse the cloud, so those Acts are listed as such. A bill number is a narrow test: debate that
names the bill only by its title is missed, and a day that mentions the number only in a list of bills referred is
kept. The search also asks that the day speak of Indians, tribes, Alaska Natives or Native Hawaiians, so an omnibus
Act's days shrink to those that touch its Native provisions; the records say they are unread (Unverified).

Usage:
  python3 scripts/law/floor_debate.py acts | search | fetch [--minutes 100] | details | index | records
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
import mirror_captures  # noqa: E402

SCRIPT = "scripts/law/floor_debate.py"
FOLDER = ROOT / "research/acquisition/floor-debate"
ACTS = FOLDER / "acts.csv"
HITS = FOLDER / "hits.csv"
MANIFEST = FOLDER / "manifest.csv"
DETAILS = FOLDER / "details.csv"
SOURCES = ROOT / "content/sources"
SERVICE = "https://api.govinfo.gov"
AGENT = "TribalLawProject/1.0 (research archive)"
TOPIC = "floor-debate"
SESSION = "2026-12-13-congressional-record-gaps"
MANIFEST_FIELDS = ["id", "url", "expected_bytes", "status", "http_status", "bytes", "sha256", "r2_key", "fetched", "note"]
ACT_FIELDS = ["record", "granule", "approved", "congress", "bills", "title", "note"]
HIT_FIELDS = ["record", "bill", "granule", "package", "title", "date", "kind"]
DETAIL_FIELDS = ["granule", "package", "edition", "volume", "first_page", "last_page", "congress", "session", "chamber", "title", "date"]
BILL_FORMS = {"HR": "H.R.", "S": "S.", "HJRES": "H.J. Res.", "SJRES": "S.J. Res.", "HCONRES": "H. Con. Res.", "SCONRES": "S. Con. Res.",
              "HRES": "H. Res.", "SRES": "S. Res."}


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


def search(query: str, limit: int = 1000) -> list[dict]:
    results, mark = [], "*"
    while len(results) < limit:
        page = get_json(f"{SERVICE}/search?api_key={key()}", {"query": query, "pageSize": 1000, "offsetMark": mark})
        results += page.get("results", [])
        if not page.get("results") or page.get("offsetMark") in (None, mark):
            break
        mark = page["offsetMark"]
    return results


def read_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: Path, fields: list[str], rows: list[dict], sort) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, lineterminator="\n", extrasaction="ignore")
        writer.writeheader()
        writer.writerows(sorted(rows, key=sort))


# ---------------------------------------------------------------- 1. the Acts and their bills

def acts(args) -> None:
    import yaml

    loader = getattr(yaml, "CSafeLoader", yaml.SafeLoader)
    wanted = []
    for path in sorted(SOURCES.glob("*/*.yaml")):
        text = path.read_text(encoding="utf-8")
        if "kind: federal-statute" not in text:
            continue
        granules = sorted(set(re.findall(r"STATUTE-\d+-Pg\d+", text)), key=lambda g: [int(n) for n in re.findall(r"\d+", g)])
        if not granules:
            # Records written by hand cite the Statutes at Large ("48 Stat. 984") without naming GovInfo's granule; an Act's
            # granule is named by its first page, so the cite finds it when it gives that page.
            granules = [f"STATUTE-{volume}-Pg{page}" for volume, page in re.findall(r"\b(\d+) Stat\. (\d+)\b", text)[:1]]
        record = yaml.load(text, Loader=loader)
        title = (record.get("citation") or {}).get("title", "")
        wanted.append((record["key"], granules[0] if granules else "", title))

    def one(item):
        record, granule, title = item
        if not granule:
            return {"record": record, "title": title, "note": "no Statutes at Large granule named"}
        volume = granule.split("-")[1]
        try:
            found = get_json(f"{SERVICE}/packages/STATUTE-{volume}/granules/{granule}/summary?api_key={key()}")
        except urllib.error.HTTPError as error:
            if error.code != 400:  # GovInfo answers 400 for a granule name it does not know
                raise
            found = {}
        bills = []
        for reference in found.get("references") or []:
            if reference.get("collectionCode") != "BILLS":
                continue
            for item in reference.get("contents") or []:
                bills.append(f"{item.get('congress')}-{item.get('type', '').upper()}-{item.get('number')}")
        congress = sorted({bill.split("-")[0] for bill in bills})
        return {"record": record, "granule": granule, "approved": found.get("dateIssued", ""), "congress": ";".join(congress),
                "bills": ";".join(bills), "title": title, "note": "" if bills else ("granule not found" if not found else "GovInfo names no bill")}

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        rows = list(pool.map(one, wanted))
    write_csv(ACTS, ACT_FIELDS, rows, lambda row: row["record"])
    print(f"{len(rows)} Acts; {sum(bool(row.get("bills")) for row in rows)} with a bill named")


# ---------------------------------------------------------------- 2. the Record's days that name each bill



def congress_span(congress: int) -> tuple[str, str]:
    """The days a Congress could sit: from March 4 (before the 73d, Jan. 3 after the Twentieth Amendment) of its first
    year to the start of the next, a little wider on each side so a special session is not cut off."""
    first = 1789 + 2 * (congress - 1)
    return f"{first - 1}-11-01", f"{first + 2}-03-31"


# A day or article must name the bill and also speak of Native people, so an omnibus Act's thousands of mentions
# shrink to those that touch its Indian provisions.
NATIVE_TERMS = '(Indian OR Indians OR tribe OR tribes OR tribal OR "Alaska Native" OR "Alaska Natives" OR "Native Hawaiian" OR "Native Hawaiians")'
PROCEDURAL = re.compile(r"(?i)^(additional (co)?sponsors|amendments submitted|text of amendments|public bills and resolutions|constitutional authority|"
                        r"daily digest|messages? from the (house|senate|president)|enrolled bills|reports? of committees|introduction of bills|"
                        r"submitted resolutions|executive and other communications|measures (referred|placed)|bills presented|petitions and memorials|"
                        r"executive communications|memorials|senate committee meetings|notices of hearings|authority for committees|"
                        r"privileges of the floor|unanimous consent agreement|order for|orders for|program|adjournment|recess|"
                        r"changes? in the (house|senate) calendar|report of committee|extensions of remarks|"
                        r"(senate |house )?enrolled bills? (signed|presented)|.*approved by the president|.*presented to the president|"
                        r"(senate|house) bills referred|budget scorekeeping report|personal explanation|announcement by the speaker|"
                        r"notice of hearing|legislative program|further messages? from)\b")


def bill_phrase(bill: str) -> str:
    congress, kind, number = bill.split("-")
    return f"{BILL_FORMS.get(kind, kind)} {number}"


def search_one(row: dict) -> list[dict]:
    out = []
    for bill in row["bills"].split(";"):
        congress = int(bill.split("-")[0])
        start, end = congress_span(congress)
        collection = "CREC" if congress >= 104 else "CRECB"
        if congress < 43:
            out.append({"record": row["record"], "bill": bill, "granule": "", "kind": "before the bound Record (1873)"})
            continue
        query = f'collection:{collection} AND publishdate:range({start},{end}) AND "{bill_phrase(bill)}" AND {NATIVE_TERMS}'
        for result in search(query):
            granule = result.get("granuleId") or ""
            if not granule:
                continue
            title = result.get("title", "")
            if collection == "CRECB":
                if re.search(r"History of Bills|Index to the Proceedings", title):
                    kind = "index"
                elif re.fullmatch(r".*-v\d+-\d+-\d+", granule) or re.match(r"(Senate|House of Representatives|Extensions of Remarks)", title):
                    kind = "chamber-day"
                else:
                    continue  # the whole day, which repeats its chamber parts
            elif PROCEDURAL.search(title):
                continue  # lists of cosponsors, bills referred, messages and the like, not debate
            else:
                kind = "article"
            out.append({"record": row["record"], "bill": bill, "granule": granule, "package": result.get("packageId", ""),
                        "title": title, "date": result.get("dateIssued", ""), "kind": kind})
    return out


def search_all(args) -> None:
    hits: list[dict] = read_csv(HITS)
    searched = {hit["record"] for hit in hits}
    rows = [row for row in read_csv(ACTS) if row["bills"] and row["record"] not in searched]
    print(f"{len(rows)} Acts to search", flush=True)
    lock = threading.Lock()

    def one(row):
        found = search_one(row)
        with lock:
            hits.extend(found)
            if len(hits) % 500 < len(found):
                print(f"{len(hits)} hits so far", flush=True)

    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        list(pool.map(one, rows))
    write_csv(HITS, HIT_FIELDS, hits, lambda row: (row["record"], row["granule"]))
    manifest = {row["id"]: row for row in read_csv(MANIFEST)}
    for hit in hits:
        if hit["kind"] in ("chamber-day", "article") and hit["granule"] not in manifest:
            manifest[hit["granule"]] = {"id": hit["granule"], "url": f"https://www.govinfo.gov/content/pkg/{hit['package']}/pdf/{hit['granule']}.pdf",
                                        "status": "todo"}
    write_csv(MANIFEST, MANIFEST_FIELDS, list(manifest.values()), lambda row: row["id"])
    acts_with = {hit["record"] for hit in hits if hit["kind"] in ("chamber-day", "article")}
    print(f"{len(hits)} hits; {len(acts_with)} Acts have debate days; {len(manifest)} granules to fetch")


# ---------------------------------------------------------------- 3. download

def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def fetch(args) -> None:
    manifest = {row["id"]: row for row in read_csv(MANIFEST)}
    todo = [row for row in manifest.values() if row["status"] in ("todo", "failed")]
    print(f"{len(manifest)} in the manifest, {len(todo)} to fetch", flush=True)
    s3, bucket = mirror_captures.client(), mirror_captures.bucket_name()
    lock = threading.Lock()
    work = Path(tempfile.mkdtemp(prefix="floor-debate-"))
    stop_at = time.time() + args.minutes * 60
    counts = {"done": 0, "bytes": 0, "other": 0}

    def one(row: dict) -> None:
        if time.time() > stop_at:
            return
        path = work / f"{row['id']}.pdf"
        status, code, note = "failed", "", ""
        for attempt in range(5):
            result = subprocess.run(["curl", "-sL", "-m", "1800", "-A", AGENT, "-o", str(path), "-w", "%{http_code}", row["url"]], capture_output=True, text=True)
            code = result.stdout.strip()
            if code == "200" and path.exists() and path.read_bytes()[:5] == b"%PDF-":
                status = "done"
                break
            if code in ("401", "403", "404"):
                status, note = ("missing" if code == "404" else "refused"), f"HTTP {code}"
                break
            note = f"curl exit {result.returncode}, HTTP {code}"
            time.sleep([2, 4, 8, 16, 60][attempt])
        if status == "done":
            digest, size = sha256(path), path.stat().st_size
            r2_key = f"{TOPIC}/{row['id']}.pdf"
            if mirror_captures.store(s3, bucket, r2_key, digest=digest, content_type="application/pdf", path=path):
                row.update(bytes=str(size), sha256=digest, r2_key=r2_key)
            else:
                status, note = "failed", "the bucket's copy does not match"
        path.unlink(missing_ok=True)
        with lock:
            row.update(status=status, http_status=code, fetched=dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"), note=note)
            counts["done" if status == "done" else "other"] += 1
            counts["bytes"] += int(row.get("bytes") or 0) if status == "done" else 0
            write_csv(MANIFEST, MANIFEST_FIELDS, list(manifest.values()), lambda r: r["id"])
            if (counts["done"] + counts["other"]) % 50 == 0:
                print(f"{counts['done']} stored ({counts['bytes'] / 1e9:.2f} GB), {counts['other']} not stored", flush=True)

    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
        list(pool.map(one, todo))
    left = sum(row["status"] in ("todo", "failed") for row in manifest.values())
    print(f"done: {counts['done']} stored ({counts['bytes'] / 1e9:.2f} GB), {counts['other']} not stored, {left} left", flush=True)

# ---------------------------------------------------------------- 4. what GovInfo knows of each granule

def ordinal(number: int) -> str:
    if 10 <= number % 100 <= 20:
        return f"{number}th"
    return f"{number}{ {1: 'st', 2: 'd', 3: 'd'}.get(number % 10, 'th') }"


def mods_text(package: str, granule: str) -> str:
    url = f"{SERVICE}/packages/{package}/granules/{granule}/mods?api_key={key()}"
    for attempt in range(6):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": AGENT}), timeout=120) as response:
                return response.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as error:
            if error.code == 404:
                return ""
            if error.code not in (429, 500, 502, 503, 504):
                raise
        except (urllib.error.URLError, TimeoutError):
            pass
        time.sleep([2, 4, 8, 16, 60, 60][attempt])
    raise RuntimeError(f"GovInfo did not answer: {url.split('?')[0]}")


def first(pattern: str, text: str) -> str:
    found = re.search(pattern, text)
    return found.group(1).strip() if found else ""


def details(args) -> None:
    done = {row["granule"]: row for row in read_csv(DETAILS)}
    hits = {}
    for hit in read_csv(HITS):
        if hit["kind"] in ("chamber-day", "article"):
            hits.setdefault(hit["granule"], hit)
    todo = [hit for granule, hit in hits.items() if granule not in done]
    print(f"{len(hits)} granules, {len(todo)} to read", flush=True)
    lock = threading.Lock()

    def one(hit: dict) -> None:
        text = mods_text(hit["package"], hit["granule"])
        bound = hit["granule"].startswith("GPO-CRECB")
        if bound:
            pages = re.search(r'<printPageRange first="([^"]*)" last="([^"]*)"', text)
            volume = first(r'<field name="volume">(\d+)<', text)
            title = first(r"<titleInfo>\s*<title>([^<]*)</title>", text) or hit["title"]
            chamber = ("senate" if title.startswith("Senate") else "house" if re.match(r"House|Extensions", title) else "congress")
        else:
            pages = re.search(r"<start>([^<]*)</start>\s*<end>([^<]*)</end>", text)
            volume = first(r"<volume>(\d+)</volume>", text)
            title = hit["title"]
            chamber = {"SENATE": "senate", "HOUSE": "house", "EXTENSIONS": "house"}.get(first(r"<granuleClass>([A-Z]+)<", text), "congress")
        row = {"granule": hit["granule"], "package": hit["package"], "edition": "bound" if bound else "daily", "volume": volume,
               "first_page": pages.group(1) if pages else "", "last_page": pages.group(2) if pages else "",
               "congress": first(r"<congress>(\d+)</congress>", text), "session": first(r"<session>(\d+)</session>", text),
               "chamber": chamber, "title": html.unescape(title), "date": hit["date"]}
        with lock:
            done[row["granule"]] = row
            if len(done) % 250 == 0:
                write_csv(DETAILS, DETAIL_FIELDS, list(done.values()), lambda r: r["granule"])
                print(f"{len(done)} read", flush=True)

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(one, todo))
    write_csv(DETAILS, DETAIL_FIELDS, list(done.values()), lambda r: r["granule"])
    print(f"{len(done)} granules read; {sum(not row['volume'] for row in done.values())} without a volume")


# ---------------------------------------------------------------- 4b. the capture index

def index(args) -> None:
    """Add each stored granule to research/capture-index.csv. Its page count comes from the Record's printed page range
    (one PDF page to a printed page; eight sampled granules matched), so the index write need not read 190 GB back."""
    info = {row["granule"]: row for row in read_csv(DETAILS)}
    pages_path = ROOT / "research/copy-pages.csv"
    counts = {row["sha256"]: row["pages"] for row in read_csv(pages_path)}
    manifest = [row for row in read_csv(MANIFEST) if row["status"] == "done" and row["id"] in info]
    for row in manifest:
        detail = info[row["id"]]
        first, last = (re.sub(r"\D", "", detail[name]) for name in ("first_page", "last_page"))
        if row["sha256"] not in counts and first and last and int(last) >= int(first):
            counts[row["sha256"]] = str(int(last) - int(first) + 1)
    with pages_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(["sha256", "pages"])
        for digest in sorted(counts):
            writer.writerow([digest, counts[digest]])
    rows = mirror_captures.load_index()
    known = {row["key"] for row in rows}
    added = 0
    for row in manifest:
        if row["r2_key"] in known:
            continue
        detail = info[row["id"]]
        entry = mirror_captures.index_row(
            key=row["r2_key"], size=int(row["bytes"]), digest=row["sha256"], media="application/pdf", topic=TOPIC,
            title=f"Congressional Record: {detail['title']}", nations="", obtained=f"downloaded from GovInfo by {SCRIPT}, {row['fetched'][:10]}",
            links=[row["url"]], record=record_key(row["id"]), redistribution="yes",
            rights=f"Public domain: the proceedings of the United States Congress, {detail['date'][:4]} (17 U.S.C. § 105).", existing_keys=known)
        entry["captured"] = row["fetched"][:10]
        rows.append(entry)
        known.add(row["r2_key"])
        added += 1
    mirror_captures.write_index(rows)
    print(f"{added} files added to the capture index")


# ---------------------------------------------------------------- 5. records

GOVERNMENT = {"status": "no-permission-needed", "basis": "us-government-work",
              "basis_note": "The proceedings of the United States Congress, not subject to copyright (17 U.S.C. § 105).", "redistribution": True}
MONTH_NAMES = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
SMALL_WORDS = {"a", "an", "and", "as", "at", "by", "for", "from", "in", "of", "on", "or", "the", "to", "with"}
ROMAN = re.compile(r"(?i)^[ivxl]+[,.:;]?$")


def headline(title: str) -> str:
    """The daily Record's headings are in capitals; set them in title case, keeping bill numbers and Roman numerals."""
    words = []
    for index, word in enumerate(title.split()):
        lower = word.lower()
        if "." in word.rstrip(".,:;") or ROMAN.match(word) or re.search(r"\d", word):
            words.append(word)
        elif index and lower in SMALL_WORDS:
            words.append(lower)
        else:
            words.append(lower[:1].upper() + lower[1:])
    return " ".join(words)


MONTHS = ["Jan.", "Feb.", "Mar.", "Apr.", "May", "June", "July", "Aug.", "Sept.", "Oct.", "Nov.", "Dec."]


def bill_cite(bill: str) -> str:
    congress, kind, number = bill.split("-")
    return f"{BILL_FORMS.get(kind, kind)} {number} ({ordinal(int(congress))} Cong.)"


def record_key(granule: str) -> str:
    return "congressional-record-" + re.sub(r"[^a-z0-9]+", "-", granule.lower().removeprefix("gpo-")).strip("-")


def records(args) -> None:
    import yaml

    manifest = {row["id"]: row for row in read_csv(MANIFEST)}
    info = {row["granule"]: row for row in read_csv(DETAILS)}
    by_granule: dict[str, list[dict]] = {}
    for hit in read_csv(HITS):
        if hit["kind"] in ("chamber-day", "article"):
            by_granule.setdefault(hit["granule"], []).append(hit)
    today = dt.date.today()
    written = left = 0
    for granule, hits in sorted(by_granule.items()):
        entry, row = manifest.get(granule, {}), info.get(granule)
        if entry.get("status") != "done" or not row:
            left += 1
            continue
        year, month, day = (int(part) for part in row["date"].split("-"))
        sitting = re.search(r"(January|February|March|April|May|June|July|August|September|October|November|December) (\d{1,2}), (\d{4})", row["title"])
        if row["edition"] == "bound" and sitting:
            # GovInfo's date for a bound granule is often the next day; the title names the day of the sitting.
            year, day = int(sitting.group(3)), int(sitting.group(2))
            month = MONTH_NAMES.index(sitting.group(1)) + 1
        when = f"{MONTHS[month - 1]} {day}, {year}"
        start, end = row["first_page"], row["last_page"]
        if row["edition"] == "bound":
            number = f"{row['volume']} Cong. Rec. {start} ({year})" if row["volume"] and start else ""
        else:
            number = f"{row['volume']} Cong. Rec. {start} (daily ed. {when})" if row["volume"] and start else ""
        details_link = f"https://www.govinfo.gov/app/details/{row['package']}/{granule}"
        chamber = row["chamber"]
        title = re.sub(r"\s+", " ", row["title"]).strip().rstrip(" :;,")
        if row["edition"] == "daily" and title.isupper():
            title = headline(title)
        citation: dict = {"type": "report", "title": title,
                          "genre": {"senate": "Senate proceedings", "house": "House proceedings"}.get(chamber, "Proceedings of Congress"),
                          "author": [{"literal": {"house": "United States House of Representatives", "senate": "United States Senate"}.get(chamber, "United States Congress")}]}
        if number:
            citation["number"] = number
        citation["container-title"] = "Congressional Record" + (" (bound edition)" if row["edition"] == "bound" else " (daily edition)")
        if row["volume"]:
            citation["volume"] = row["volume"]
        if start:
            citation["page"] = start if start == end or not end else f"{start}-{end}"
        citation |= {"issued": {"date-parts": [[year, month, day]]}, "URL": details_link,
                     "accessed": {"date-parts": [[today.year, today.month, today.day]]}}
        laws = sorted({hit["record"] for hit in hits})
        bills = sorted({bill_cite(hit["bill"]) for hit in hits})
        legislative: dict = {"chamber": chamber}
        if row["congress"].isdigit():
            legislative["congress"] = int(row["congress"])
        if row["session"].isdigit() and 1 <= int(row["session"]) <= 4:
            legislative["session"] = int(row["session"])
        legislative |= {"bills": bills, "laws": laws, "govinfo_package": row["package"]}
        part = "the day's proceedings" if row["edition"] == "bound" else "this item"
        record: dict = {"key": record_key(granule), "kind": "congressional-document", "citation": citation, "original_link": details_link,
                        "retrieved": entry["fetched"][:10] or today.isoformat(), "legislative": legislative,
                        "file": {"storage_key": entry["r2_key"], "checksum": entry["sha256"], "media_type": "application/pdf", "bytes": int(entry["bytes"])},
                        "rights": GOVERNMENT, "jurisdictions": [{"level": "federal"}], "topics": [TOPIC],
                        "access": {"open": True, "pull_from": ["free-web"]}, "found_in": [SESSION],
                        "notes": (f"GovInfo's full-text search found {part} naming {', '.join(bills)} together with Indians, tribes, Alaska Natives "
                                  f"or Native Hawaiians (corpus gaps, Dec. 13, 2026); granule {granule}. The bill number may appear only in passing. "
                                  f"Generated by {SCRIPT} from GovInfo's search and MODS record; nobody has read the debate yet (Unverified)."),
                        "review": {"status": "unverified", "by": SCRIPT, "date": today.isoformat(),
                                   "checks": [{"check": "listing", "result": "missing", "detail": "Only GovInfo's search and MODS record were read, not the debate"}]}}
        path = SOURCES / record["key"][0] / f"{record['key']}.yaml"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(unicodedata.normalize("NFC", yaml.safe_dump(record, sort_keys=False, allow_unicode=True, width=float("inf"))), encoding="utf-8")
        written += 1
    print(f"{written} records written; {left} granules not stored")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("acts")
    sub.add_parser("search")
    command = sub.add_parser("fetch")
    command.add_argument("--workers", type=int, default=12)
    command.add_argument("--minutes", type=int, default=100)
    sub.add_parser("details")
    sub.add_parser("index")
    sub.add_parser("records")
    args = parser.parse_args()
    {"acts": acts, "search": search_all, "fetch": fetch, "details": details, "index": index, "records": records}[args.command](args)


if __name__ == "__main__":
    main()
