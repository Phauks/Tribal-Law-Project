#!/usr/bin/env python3
"""Decisions of the Interior Board of Land Appeals on Native allotments (corpus
gap 21, "IBLA Alaska Native allotments"; acquisition playbook,
research/acquisition/playbook.md).

Source. The Board's chronological index on www.doi.gov
(https://www.doi.gov/oha/organization/ibla/Finding-IBLA-Decisions/Chronological-Index-of-Decisions)
has one page per calendar year since 1970. Each row gives the decision's name,
the date decided and its citation, linked to a PDF on www.oha.doi.gov
(/IBLA/Ibladecisions/<vvv>IBLA/<vvv>IBLA<ppp>.pdf). The index gives no subject.
The Board's subject digest on www.doi.gov (IBLA-Digest.pdf, 499 pages, decisions
of Oct. 1999 to Oct. 2007, 151-172 IBLA) gives one for the decisions it covers. www.doi.gov allows
scripts (robots.txt, Crawl-delay: 1). www.oha.doi.gov's robots.txt says
"User-agent: * / Disallow: /" (unchanged since Aug. 31, 2023), so the fetch step
asks robots.txt before every host and marks a disallowed PDF "skipped" in the
manifest rather than fetching it.

Selection. A decision is a Native allotment decision when
  digest   the Board's digest files it under a Native allotment heading or its
           headnote speaks of a Native allotment, the Alaska Native Allotment Act,
           a Native veteran's allotment or an Indian allotment (strong);
  caption  its name in the index says so ("Native Allotment", "Native Veteran",
           "Indian allotment", "Allotment Application") (strong);
  text     its PDF's text (pdftotext) says "Native allotment", "Allotment Act of
           May 17, 1906", "43 U.S.C. § 270-1", ANILCA section 905, the Native
           veterans' allotment act (43 U.S.C. § 1629g / § 1629g-1) or the public
           domain allotment sections (25 U.S.C. §§ 334, 336) (strong; needs the
           PDF, so it runs only on copies the fetch step could take);
  candidate its name follows the pattern of the Alaska allotment appeals (an
           "Heirs of" or "Estate of" caption, or the State of Alaska or an Alaska
           Native corporation as a party) but nothing above confirms it. Candidates
           go in the manifest so a later text reading can confirm or drop them;
           no record is written for one.
Each selected decision is tagged with its program: alaska-1906-act (the Alaska
Native Allotment Act of May 17, 1906, as amended in 1956), anilca-905
(legislative approval, 43 U.S.C. § 1634), alaska-native-veterans (the 1998 Act,
43 U.S.C. § 1629g, and the 2019 Dingell Act, 43 U.S.C. § 1629g-1),
public-domain-allotment (25 U.S.C. §§ 334, 336, outside Alaska), or
native-allotment (Native allotment, program not told).

Privacy. Allotment decisions name private people: applicants, often deceased,
and their heirs. A decision about a child or a protected person gets the
handling scripts/law/ibia_decisions.py gives the Indian Appeals decisions: its
copy is stored but never served, no record is written, and its parties' names
are kept out of the repository; research/land-appeals/held-back.csv lists it by
citation and date only. That is a decision whose name speaks of a minor or a
guardianship, or whose digest headnote or text is about one (the IBIA rules).

Steps:
  list     Read the index's year pages and the digest into --work (cached), and
           write research/acquisition/ibla-alaska-allotments/decisions.csv
           (every decision listed).
  select   Choose the allotment decisions and write selected.csv and manifest.csv
           in the same folder (manifest rows already done are kept).
  fetch    Download each todo/failed manifest row the host's robots.txt allows
           into --work/pdf, check it starts with %PDF, record its SHA-256, and
           write the manifest after every row. Then run select again to add
           the text method.
  store    Put each done PDF in the bucket under interior-board-of-land-appeals/
           and add it to research/capture-index.csv.
  records  Write content/sources/<letter>/<key>.yaml for each confirmed decision
           not held back, and research/land-appeals/held-back.csv.

Usage:
  python3 scripts/law/land_appeals_allotments.py list --work DIR
  python3 scripts/law/land_appeals_allotments.py select --work DIR
  python3 scripts/law/land_appeals_allotments.py fetch --work DIR
  python3 scripts/law/land_appeals_allotments.py store --work DIR
  python3 scripts/law/land_appeals_allotments.py records --work DIR
"""
from __future__ import annotations

import argparse
import concurrent.futures
import csv
import datetime as dt
import hashlib
import html
import json
import re
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
FOLDER = ROOT / "research/acquisition/ibla-alaska-allotments"
DECISIONS = FOLDER / "decisions.csv"
SELECTED = FOLDER / "selected.csv"
MANIFEST = FOLDER / "manifest.csv"
CAPTURE_INDEX = ROOT / "research/capture-index.csv"
HELD_BACK = ROOT / "research/land-appeals/held-back.csv"
SOURCES = ROOT / "content/sources"
SESSION = "2026-12-13-land-appeals-allotments"
TODAY = "2026-12-13"
TOPIC = "interior-board-of-land-appeals"
BOARD = "Interior Board of Land Appeals"
SCRIPT = "scripts/law/land_appeals_allotments.py"
AGENT = "TribalLawProject/1.0 (research archive)"
INDEX_PAGE = "https://www.doi.gov/oha/organization/ibla/Finding-IBLA-Decisions/Chronological-Index-of-Decisions"
DIGEST = "https://www.doi.gov/sites/default/files/uploads/IBLA-Digest.pdf"
MANIFEST_FIELDS = ["id", "url", "expected_bytes", "status", "http_status", "bytes", "sha256", "r2_key", "fetched", "note"]
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
SHORT_MONTHS = {m[:3]: i + 1 for i, m in enumerate(MONTHS)}
RIGHTS = {"status": "no-permission-needed", "basis": "us-government-work",
          "basis_note": "A work of the United States government, not subject to copyright (17 U.S.C. § 105).",
          "redistribution": True}
CAPTURE_RIGHTS = "United States government work (17 U.S.C. § 105)."
HELD_RIGHTS = ("United States government work (17 U.S.C. § 105). Held back for a privacy review: "
               "a decision about a child or a protected person, which names private people (decision record 0057).")

# The child and protected person rules of scripts/law/ibia_decisions.py.
CHILD = re.compile(r"\b(minors?|conservator|guardianship|guardian ad litem|guardian of|juvenile)\b", re.IGNORECASE)
CHILD_TEXT = re.compile(r"\bminor (?:child|children|heirs?|daughter|son|grandchild|grandchildren|beneficiar|at the time|when)\b|\bminors\b|"
                        r"\bguardian(?:ship)?\b|\bguardian ad litem\b|\bconservator\b|\bjuvenile\b|\bcustody\b|\bchild support\b", re.IGNORECASE)
CHILD_CASE_TEXT = re.compile(r"Indian Child Welfare Act|\bICWA\b|termination of (?:the )?parental rights|\badoption\b|child custody|"
                             r"protective order|order of protection|protection order|juvenile court|youth court", re.IGNORECASE)

# Selection: words that make a decision a Native allotment decision, with the program each names.
PROGRAM_WORDS = [
    ("alaska-native-veterans", re.compile(r"Native Veterans?(?:'|’)? Allotment|Veterans? Allotment|1629g|Alaska Native Vietnam|"
                                         r"Dingell|Alaska Native Veterans Land Allotment", re.IGNORECASE)),
    ("anilca-905", re.compile(r"legislative(?:ly)? approv|section 905|§\s*905|43 U\.S\.C\.?\s*§?\s*1634\b", re.IGNORECASE)),
    ("alaska-1906-act", re.compile(r"Alaska Native Allotment Act|Native Allotment Act|Act of May 17,\s*1906|"
                                  r"270-1|270-3|34 Stat\.?\s*197|Aguilar|Alaska Native allotment", re.IGNORECASE)),
    ("public-domain-allotment", re.compile(r"25 U\.S\.C\.?\s*§*\s*33[46]\b|section 4 of the General Allotment Act|"
                                          r"Indian allotment on (?:the )?public domain|public domain allotment|Indian allotment application|"
                                          r"Indian Allotments?\b", re.IGNORECASE)),
]
NATIVE_ALLOTMENT = re.compile(r"\bNative allotments?\b|\bNative allottee|\ballotment applica\w+ (?:of|by|filed by) (?:an? )?(?:Alaska )?Native", re.IGNORECASE)
CAPTION_STRONG = re.compile(r"native allot|native veteran|veterans? allot|indian allot|allotment applic|\ballottee\b|\(allotment\)", re.IGNORECASE)
CAPTION_CANDIDATE = re.compile(r"^(?:the )?heirs? of\b|\bheirs of\b|^estate of\b|\bestate of\b|state of alaska|\bnative (?:village|corp|association|council)|"
                               r"\b(?:Doyon|Calista|Sealaska|Ahtna|Chugach|Koniag|NANA|Bristol Bay Native|Cook Inlet Region|Arctic Slope|Aleut Corp|Bering Straits)\b",
                               re.IGNORECASE)


def dump(value) -> str:
    return yaml.safe_dump(value, allow_unicode=True, sort_keys=False, width=float("inf"))


def slug(text: str) -> str:
    text = text.replace("’", "").replace("'", "").replace("&", " and ")
    return re.sub(r"-+", "-", re.sub(r"[^a-z0-9]+", "-", text.lower())).strip("-")


# polite fetching ---------------------------------------------------------------

class Host:
    """robots.txt, Crawl-delay and spacing for one host: at most `streams` requests at once, `delay` seconds apart."""

    def __init__(self, base: str, streams: int = 4, delay: float = 1.0):
        self.robots = urllib.robotparser.RobotFileParser(base + "/robots.txt")
        try:
            request = urllib.request.Request(base + "/robots.txt", headers={"User-Agent": AGENT})
            with urllib.request.urlopen(request, timeout=60) as response:
                self.robots.parse(response.read().decode("utf-8", "replace").splitlines())
        except urllib.error.HTTPError as problem:
            # 4xx: no robots.txt, everything allowed; 5xx: treat as disallowed for now (RFC 9309).
            self.robots.parse([] if problem.code < 500 else ["User-agent: *", "Disallow: /"])
        except Exception:  # noqa: BLE001 - an unreachable robots.txt is treated as disallowing
            self.robots.parse(["User-agent: *", "Disallow: /"])
        crawl = self.robots.crawl_delay(AGENT)
        self.delay = max(delay, float(crawl or 0))
        self.gate = threading.Semaphore(streams)
        self.lock = threading.Lock()
        self.last = 0.0

    def allowed(self, link: str) -> bool:
        return self.robots.can_fetch(AGENT, link)

    def get(self, link: str) -> tuple[int, bytes | None, str]:
        """(HTTP status, body, problem). Backs off on 429 and 5xx: 2, 4, 8, 16, 60 seconds; five tries."""
        waits = [2, 4, 8, 16, 60]
        status, problem = 0, ""
        for attempt in range(5):
            with self.gate:
                with self.lock:
                    pause = self.last + self.delay - time.monotonic()
                    if pause > 0:
                        time.sleep(pause)
                    self.last = time.monotonic()
                try:
                    request = urllib.request.Request(link, headers={"User-Agent": AGENT})
                    with urllib.request.urlopen(request, timeout=180) as response:
                        return response.status, response.read(), ""
                except urllib.error.HTTPError as error:
                    status, problem = error.code, f"HTTP {error.code}"
                    if error.code != 429 and error.code < 500:
                        return status, None, problem
                except Exception as error:  # noqa: BLE001 - network trouble is retried, then reported
                    status, problem = 0, str(error)[:200]
            time.sleep(waits[attempt])
        return status, None, problem


_hosts: dict[str, Host] = {}


def host_for(link: str) -> Host:
    parts = urllib.parse.urlsplit(link)
    base = f"{parts.scheme}://{parts.netloc}"
    if base not in _hosts:
        _hosts[base] = Host(base)
    return _hosts[base]


# list ---------------------------------------------------------------------------

def cell_text(value: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", value))).strip()


def parse_year(page: str) -> list[dict]:
    main = re.search(r"<main.*?</main>", page, re.DOTALL)
    rows = []
    for row in re.findall(r"<tr[^>]*>(.*?)</tr>", main.group(0) if main else page, re.DOTALL):
        cells = re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", row, re.DOTALL)
        if len(cells) < 3:
            continue
        link = re.search(r'href="([^"]+\.pdf)"', cells[2], re.IGNORECASE)
        decided = re.search(r"(\d{1,2})/(\d{1,2})/(\d{2,4})", cell_text(cells[1]))
        if not link:
            continue
        url = html.unescape(link.group(1)).strip().replace("http://", "https://")
        named = re.search(r"/(\d{1,3})IBLA(\d{1,4}[A-Za-z]?)(?:_[A-Za-z])?\.pdf$", url, re.IGNORECASE)
        shown = re.sub(r"\s+", "", cell_text(cells[2])).upper()
        cited = re.fullmatch(r"(\d{1,3})IBLA(\d{1,4}[A-Z]?)", shown)
        volume, page_no = (cited or named).groups() if (cited or named) else ("", "")
        if decided:
            month, day, year = (int(part) for part in decided.groups())
            year += 1900 if year < 100 and year >= 50 else (2000 if year < 100 else 0)
            date = f"{year:04d}-{month:02d}-{day:02d}"
        else:
            date = ""
        rows.append({"citation": f"{int(volume)} IBLA {page_no.lstrip('0').upper() or '0'}" if volume else "",
                     "volume": str(int(volume)) if volume else "", "page": page_no.lstrip("0").upper(),
                     "name": cell_text(cells[0]), "decided": date, "link": url})
    return rows


def list_step(args) -> None:
    work = Path(args.work)
    (work / "index").mkdir(parents=True, exist_ok=True)
    doi = host_for(INDEX_PAGE)
    cached = work / "index" / "index.html"
    if not cached.exists():
        status, body, problem = doi.get(INDEX_PAGE)
        if not body:
            sys.exit(f"index page: {status} {problem}")
        cached.write_bytes(body)
    years = sorted(set(re.findall(r'href="(/oha/organization/ibla/Finding-IBLA-Decisions/Chronological-Index-of-Decisions/[Cc]alendar-[Yy]ear-\d{4})"',
                                  cached.read_text(encoding="utf-8"))))
    rows: list[dict] = []
    for path in years:
        year = path[-4:]
        page_file = work / "index" / f"{year}.html"
        if not page_file.exists():
            link = "https://www.doi.gov" + path
            if not doi.allowed(link):
                print("robots.txt disallows", link, file=sys.stderr)
                continue
            status, body, problem = doi.get(link)
            if not body:
                print("FAILED", link, status, problem, file=sys.stderr)
                continue
            page_file.write_bytes(body)
        found = parse_year(page_file.read_text(encoding="utf-8", errors="replace"))
        for row in found:
            row["index_year"] = year
        rows.extend(found)
        print(year, len(found))
    # The digest: a subject index of the decisions of Oct. 1999 to Oct. 2007 (151-172 IBLA).
    digest_pdf = work / "digest" / "IBLA-Digest.pdf"
    digest_pdf.parent.mkdir(exist_ok=True)
    if not digest_pdf.exists() and doi.allowed(DIGEST):
        status, body, problem = doi.get(DIGEST)
        if body and body.startswith(b"%PDF"):
            digest_pdf.write_bytes(body)
    if digest_pdf.exists() and not (work / "digest" / "digest.txt").exists():
        subprocess.run(["pdftotext", "-layout", "-enc", "UTF-8", str(digest_pdf), str(work / "digest" / "digest.txt")], check=False)
    rows.sort(key=lambda r: (int(r["volume"] or 0), int(re.sub(r"\D", "", r["page"]) or 0), r["page"], r["link"]))
    FOLDER.mkdir(parents=True, exist_ok=True)
    with DECISIONS.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=["citation", "volume", "page", "name", "decided", "index_year", "link"], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print(f"{len(rows)} decisions listed from {len(years)} year pages; volumes {rows[0]['volume']}-{rows[-1]['volume']}")


# select -------------------------------------------------------------------------

DIGEST_CITE = re.compile(r"(\d{1,3}) IBLA (\d{1,4}[A-Z]?)\s*\(\s*(?:[A-Za-z. ]*?,\s*)?([A-Z][a-z]{2,4})\.?\s*(\d{1,2}),\s*(\d{4})\s*\)")
DIGEST_HEADING = re.compile(r"Native Allotment|Native Veteran Allotment|Allotments on Public Domain|Indian Allotment", re.IGNORECASE)


def digest_entries(work: Path) -> list[dict]:
    """Each digest entry: its heading path, its headnote, and the decision it cites (name, citation, date)."""
    text_file = work / "digest" / "digest.txt"
    if not text_file.exists():
        return []
    entries, block = [], []
    for line in text_file.read_text(encoding="utf-8", errors="replace").splitlines():
        block.append(line)
        stripped = line.strip()
        match = DIGEST_CITE.search(stripped)
        if match and re.search(r"\)\.?\s*$", stripped):
            lines = [b for b in block if b.strip()]
            heading = []
            for b in lines:
                if len(b.strip()) < 70 and not b.strip().endswith((".", ";", ",")) and not DIGEST_CITE.search(b):
                    heading.append(b.strip())
                else:
                    break
            body = " ".join(b.strip() for b in lines[len(heading):-1])
            name = stripped[:match.start()].rstrip(", ").strip()
            volume, page, month, day, year = match.groups()
            month_number = SHORT_MONTHS.get(month[:3].title())
            entries.append({"heading": " / ".join(heading), "headnote": re.sub(r"\s+", " ", body).replace("- ", "-"),
                            "name": name, "citation": f"{int(volume)} IBLA {page}",
                            "date": f"{int(year):04d}-{month_number:02d}-{int(day):02d}" if month_number else ""})
            block = []
    return entries


def programs_in(text: str) -> list[str]:
    return [program for program, words in PROGRAM_WORDS if words.search(text)]


def text_of(work: Path, stem: str) -> str:
    """The PDF's whole text (pdftotext), cached in --work/text; empty when there is no PDF."""
    text_file = work / "text" / f"{stem}.txt"
    pdf = work / "pdf" / f"{stem}.pdf"
    if not text_file.exists() and pdf.exists():
        text_file.parent.mkdir(exist_ok=True)
        subprocess.run(["pdftotext", "-q", "-enc", "UTF-8", str(pdf), str(text_file)], check=False)
    return re.sub(r"\s+", " ", text_file.read_text(encoding="utf-8", errors="replace")) if text_file.exists() else ""


def file_stem(link: str) -> str:
    """The manifest id and the bucket file name: 117ibla162 (the Board's own file name, in lower case)."""
    return link.rsplit("/", 1)[1].rsplit(".", 1)[0].lower()


def read_manifest() -> dict[str, dict]:
    if not MANIFEST.exists():
        return {}
    return {row["id"]: row for row in csv.DictReader(MANIFEST.open(encoding="utf-8"))}


_manifest_lock = threading.Lock()


def write_manifest(rows: dict[str, dict]) -> None:
    with _manifest_lock:
        part = MANIFEST.with_suffix(".part")
        with part.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=MANIFEST_FIELDS, lineterminator="\n")
            writer.writeheader()
            for key in sorted(rows):
                writer.writerow({field: rows[key].get(field, "") for field in MANIFEST_FIELDS})
        part.replace(MANIFEST)


SELECTED_FIELDS = ["id", "citation", "name", "decided", "programs", "method", "confirmed", "held", "evidence", "link"]


def select_step(args) -> None:
    work = Path(args.work)
    decisions = list(csv.DictReader(DECISIONS.open(encoding="utf-8")))
    by_cite: dict[str, list[dict]] = {}
    for row in decisions:
        by_cite.setdefault(row["citation"], []).append(row)
    digest: dict[str, list[dict]] = {}
    for entry in digest_entries(work):
        heading_hit = bool(DIGEST_HEADING.search(entry["heading"]))
        note_hit = bool(NATIVE_ALLOTMENT.search(entry["headnote"])) or bool(set(programs_in(entry["headnote"])) - {"public-domain-allotment"})
        if heading_hit or note_hit:
            entry["how"] = "digest heading" if heading_hit else "digest headnote"
            digest.setdefault(entry["citation"], []).append(entry)
    chosen: dict[str, dict] = {}
    unmatched_digest = []
    for citation, entries in digest.items():
        rows = by_cite.get(citation)
        if not rows:
            unmatched_digest.append(citation)
            continue
        row = rows[0]
        notes = " ".join(e["headnote"] for e in entries)
        headings = sorted({e["heading"] for e in entries})
        programs = programs_in(" ".join(headings) + " " + notes) or ["native-allotment"]
        if any("Veteran" in h for h in headings) and "alaska-native-veterans" not in programs:
            programs.insert(0, "alaska-native-veterans")
        # A heading confirms; a headnote that only mentions an allotment (a village selection case, say) makes a candidate.
        confirmed = any(e["how"] == "digest heading" for e in entries)
        chosen[file_stem(row["link"])] = {
            "row": row, "digest_name": entries[0]["name"], "digest_date": entries[0]["date"], "programs": programs if confirmed else [],
            "method": "digest heading" if confirmed else "candidate (digest headnote)", "confirmed": confirmed,
            "evidence": "; ".join(headings), "child_text": notes}
    for row in decisions:
        stem = file_stem(row["link"])
        text = text_of(work, stem)
        if text:
            found = NATIVE_ALLOTMENT.search(text) or any(words.search(text) for _, words in PROGRAM_WORDS[:3])
            if found:
                item = chosen.setdefault(stem, {"row": row, "programs": [], "method": "", "confirmed": True, "evidence": "", "child_text": ""})
                item["programs"] = sorted(set(item["programs"]) | set(programs_in(text)) - {"native-allotment"}) or ["native-allotment"]
                item["method"] = "; ".join(filter(None, [item["method"] if item["confirmed"] else "", "text"]))
                item["confirmed"] = True
                item["text"] = text
            elif stem in chosen and not chosen[stem]["confirmed"]:
                chosen[stem]["method"] += "; text read, no allotment words"
                chosen[stem]["confirmed"] = False
            continue
        if stem in chosen:
            continue
        if CAPTION_STRONG.search(row["name"]):
            chosen[stem] = {"row": row, "programs": programs_in(row["name"]) or ["native-allotment"], "method": "caption", "confirmed": True,
                            "evidence": row["name"], "child_text": ""}
        elif CAPTION_CANDIDATE.search(row["name"]) and int(row["volume"] or 0) >= 1:
            chosen[stem] = {"row": row, "programs": [], "method": "candidate (caption)", "confirmed": False,
                            "evidence": CAPTION_CANDIDATE.search(row["name"]).group(0), "child_text": ""}
    # Privacy: a decision about a child or a protected person is held back (the rules of scripts/law/ibia_decisions.py).
    for stem, item in chosen.items():
        name = item["row"]["name"] + " " + item.get("digest_name", "")
        text = item.get("text", "") or item["child_text"]
        if CHILD.search(name):
            item["held"] = "minor"
        elif text and (CHILD_TEXT.search(text) or len(CHILD_CASE_TEXT.findall(text)) >= 3):
            item["held"] = "about a child or a protected person"
        else:
            item["held"] = ""
    (work / "selected.json").write_text(json.dumps({k: {**v, "text": ""} for k, v in chosen.items()}, indent=1, ensure_ascii=False), encoding="utf-8")
    with SELECTED.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=SELECTED_FIELDS, lineterminator="\n")
        writer.writeheader()
        for stem in sorted(chosen):
            item = chosen[stem]
            row = item["row"]
            held = item["held"]
            # A held-back decision's name stays out of the repository.
            writer.writerow({"id": stem, "citation": row["citation"], "name": "" if held else (item.get("digest_name") or row["name"]),
                             "decided": row["decided"], "programs": ";".join(item["programs"]), "method": item["method"],
                             "confirmed": "yes" if item["confirmed"] else "no", "held": held,
                             "evidence": "" if held else item["evidence"], "link": row["link"]})
    manifest = read_manifest()
    for stem, item in chosen.items():
        if stem not in manifest:
            manifest[stem] = {"id": stem, "url": item["row"]["link"], "status": "todo"}
    write_manifest(manifest)
    tally: dict[str, int] = {}
    for item in chosen.values():
        tally[item["method"]] = tally.get(item["method"], 0) + 1
        for program in item["programs"]:
            tally["program " + program] = tally.get("program " + program, 0) + 1
    tally["held back"] = sum(1 for item in chosen.values() if item["held"])
    print(json.dumps(tally, indent=1, sort_keys=True))
    if unmatched_digest:
        print("digest citations not in the index:", ", ".join(sorted(unmatched_digest)), file=sys.stderr)


# fetch --------------------------------------------------------------------------

def fetch_step(args) -> None:
    work = Path(args.work)
    (work / "pdf").mkdir(parents=True, exist_ok=True)
    manifest = read_manifest()
    todo = [row for row in manifest.values() if row["status"] in ("todo", "failed")]

    def one(row: dict) -> None:
        link = row["url"]
        host = host_for(link)
        now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        if not host.allowed(link):
            row.update(status="skipped", http_status="", fetched=now,
                       note=f"robots.txt of {urllib.parse.urlsplit(link).netloc} disallows this path for every agent (Disallow: /); not fetched")
        else:
            target = work / "pdf" / f"{row['id']}.pdf"
            status, body, problem = host.get(link)
            row.update(http_status=str(status or ""), fetched=now)
            if body is None:
                row.update(status="refused" if status in (401, 403) else "missing" if status in (404, 410) else "failed", note=problem)
            elif not body.startswith(b"%PDF"):
                row.update(status="refused" if b"<html" in body[:2000].lower() else "missing", note="not a PDF (starts " + body[:20].decode("latin-1") + ")")
            else:
                part = target.with_suffix(".part")
                part.write_bytes(body)
                part.replace(target)
                row.update(status="done", bytes=str(len(body)), sha256=hashlib.sha256(body).hexdigest(), note="")
        manifest[row["id"]] = row
        write_manifest(manifest)

    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        list(pool.map(one, todo))
    counts: dict[str, int] = {}
    for row in manifest.values():
        counts[row["status"]] = counts.get(row["status"], 0) + 1
    print(json.dumps(counts, sort_keys=True))


# store --------------------------------------------------------------------------

def selected_items(work: Path) -> dict[str, dict]:
    return json.loads((work / "selected.json").read_text(encoding="utf-8"))


def store_step(args) -> None:
    sys.path.insert(0, str(ROOT / "scripts/captures"))
    import mirror_captures

    work = Path(args.work)
    items = selected_items(work)
    manifest = read_manifest()
    done = [row for row in manifest.values() if row["status"] == "done"]
    if not done:
        print("no fetched files to store")
        return
    rows = mirror_captures.load_index()
    filed = {row["key"] for row in rows}
    s3 = mirror_captures.client()
    bucket = mirror_captures.bucket_name()
    added = 0
    for entry in done:
        key = f"{TOPIC}/{entry['id']}.pdf"
        path = work / "pdf" / f"{entry['id']}.pdf"
        item = items.get(entry["id"])
        if key in filed or not path.exists() or not item:
            continue
        digest = mirror_captures.sha256_of(path)
        if digest != entry["sha256"]:
            print("changed since fetched, not stored:", key, file=sys.stderr)
            continue
        if not mirror_captures.store(s3, bucket, key, digest=digest, content_type="application/pdf", path=path):
            print("verification failed", key, file=sys.stderr)
            continue
        held = bool(item["held"])
        record = "" if held or not item["confirmed"] else record_key(item)
        title = (f"{BOARD} decision, {item['row']['citation']}" if held
                 else f"{display_name(item)}, {item['row']['citation']} ({item['row']['decided'][:4]})")
        rows.append(mirror_captures.index_row(
            key=key, size=path.stat().st_size, digest=digest, media="application/pdf", topic=TOPIC, title=title, nations="",
            obtained="downloaded from the Office of Hearings and Appeals (oha.doi.gov) by script", links=[entry["url"]],
            record=record, redistribution="no" if held else "yes", rights=HELD_RIGHTS if held else CAPTURE_RIGHTS, existing_keys=filed))
        manifest[entry["id"]]["r2_key"] = key
        added += 1
    write_manifest(manifest)
    mirror_captures.write_index(rows)
    print(f"stored {added}")


# records ------------------------------------------------------------------------

def display_name(item: dict) -> str:
    """The digest's name for the decision when it has one, else the index's, out of capitals ("HEIRS OF X" to "Heirs of X")."""
    if item.get("digest_name"):
        return item["digest_name"]
    name = item["row"]["name"]
    if name.upper() != name:
        return name
    small = {"of", "and", "the", "v.", "et", "al.", "on", "in", "for", "de"}
    words = []
    for i, word in enumerate(name.lower().split()):
        if i and word in small:
            words.append(word)
        elif re.fullmatch(r"(?:[a-z]\.)+", word) or word in {"llc", "llc.", "blm", "u.s.a."}:
            words.append(word.upper())
        else:
            words.append("-".join(part[:1].upper() + part[1:] for part in word.split("-")))
    return re.sub(r"\bMc([a-z])", lambda m: "Mc" + m.group(1).upper(), " ".join(words))


_keys: dict[str, str] = {}


def record_key(item: dict) -> str:
    """The decision's name, cut at a word near 64 characters, and its citation: heirs-of-x-117-ibla-162."""
    citation = item["row"]["citation"]
    if citation not in _keys:
        name = slug(re.sub(r"\s*\((?:on )?(?:recon|reconsideration|judicial remand)[^)]*\)", "", display_name(item), flags=re.IGNORECASE))
        if len(name) > 64:
            name = name[:64].rsplit("-", 1)[0]
        volume, page = citation.split(" IBLA ")
        _keys[citation] = f"{name}-{volume}-ibla-{page.lower()}"
    return _keys[citation]


def long_date(iso: str) -> str:
    year, month, day = iso.split("-")
    return f"{MONTHS[int(month) - 1]} {int(day)}, {year}"


PROGRAM_TEXT = {
    "alaska-1906-act": "the Alaska Native Allotment Act of May 17, 1906, as amended in 1956",
    "anilca-905": "legislative approval under section 905 of the Alaska National Interest Lands Conservation Act (43 U.S.C. § 1634)",
    "alaska-native-veterans": "the Alaska Native veterans' allotment acts (43 U.S.C. §§ 1629g, 1629g-1)",
    "public-domain-allotment": "Indian allotments on the public domain (25 U.S.C. §§ 334, 336)",
    "native-allotment": "a Native allotment",
}


# The topic tags for each program; every record also carries alaska-native-allotments (or public-domain-allotments) and the Board's topic.
PROGRAM_TOPICS = {"alaska-1906-act": "alaska-native-allotment-act", "anilca-905": "anilca-905-legislative-approval",
                  "alaska-native-veterans": "alaska-native-veterans-allotments", "public-domain-allotment": "public-domain-allotments"}


def topics_for(programs: list[str]) -> list[str]:
    tags = ["alaska-native-allotments"] if set(programs) - {"public-domain-allotment"} else []
    tags += [PROGRAM_TOPICS[p] for p in programs if p in PROGRAM_TOPICS]
    return list(dict.fromkeys(tags + [TOPIC]))


def record_for(item: dict, copy: dict | None, named: list[tuple[str, str]]) -> dict:
    row = item["row"]
    name = display_name(item)
    volume, page = row["citation"].split(" IBLA ")
    year, month, day = (int(part) for part in row["decided"].split("-"))
    checks = [{"check": "decided",
               "result": ("agree" if item.get("digest_date") == row["decided"] else "differs") if item.get("digest_date") else "missing",
               "detail": f"index {row['decided']}" + (f"; digest {item['digest_date']}" if item.get("digest_date") else "; digest not read")}]
    citation = {"type": "legal_case", "title": name, "container-title": "IBLA", "volume": volume, "page": page, "authority": BOARD,
                "issued": {"date-parts": [[year, month, day]]}, "URL": row["link"], "accessed": {"date-parts": [[2026, 12, 13]]}}
    how = {"digest heading": "the Board's digest (IBLA-Digest.pdf) files it under " + item["evidence"],
           "digest headnote": "a headnote of the Board's digest (IBLA-Digest.pdf) speaks of a Native allotment",
           "caption": "its name in the Board's index", "text": "its text"}
    method = "; ".join(how.get(part.strip(), part.strip()) for part in item["method"].split(";"))
    notes = (f"Indigo Book citation: {name}, {volume} IBLA {page} ({year}). Decision of the {BOARD}, listed in the Board's chronological index "
             f"(decided {long_date(row['decided'])}). About " + "; ".join(PROGRAM_TEXT[p] for p in item["programs"]) +
             f". Chosen as a Native allotment decision because {method}. "
             f"Generated by {SCRIPT}, with the nations matched by name in the decision's name; not yet read by a person (Unverified).")
    if not copy:
        notes += (" No copy kept: the Office of Hearings and Appeals' robots.txt (www.oha.doi.gov) asks scripts not to fetch its files, "
                  "so the decision's text was not read and the child and protected person check used only its name and the digest's headnotes.")
    record = {"key": record_key(item), "kind": "federal-case", "citation": citation, "original_link": row["link"], "retrieved": TODAY}
    if copy:
        record["file"] = copy
    record.update({
        "rights": RIGHTS,
        "jurisdictions": [{"level": "federal"}],
        **({"tribes": [nation for nation, _ in named]} if named else {}),
        "nations_in_case": {"checked": TODAY, "named": [{"nation": nation, "named_as": words, "role": "party"} for nation, words in named]},
        "subjects": ["land"],
        "topics": topics_for(item["programs"]),
        "access": {"open": True, "pull_from": ["free-web"]},
        "found_in": [SESSION],
        "notes": notes,
        "review": {"status": "unverified", "by": SCRIPT, "date": TODAY, "checks": checks},
    })
    return record


def records_step(args) -> None:
    work = Path(args.work)
    items = selected_items(work)
    copies = {}
    for row in csv.DictReader(CAPTURE_INDEX.open(encoding="utf-8")):
        if row["key"].startswith(f"{TOPIC}/"):
            copies[row["key"].split("/", 1)[1].rsplit(".", 1)[0]] = {"storage_key": row["key"], "checksum": row["sha256"],
                                                                     "media_type": row["media_type"], "bytes": int(row["bytes"])}
    existing = {path.stem for path in SOURCES.rglob("*.yaml")}
    sys.path.insert(0, str(ROOT / "scripts/law"))
    from nation_names import NationNames
    names = NationNames()
    written, held = 0, []
    for stem, item in sorted(items.items()):
        if item["held"]:
            held.append(item)
            continue
        if not item["confirmed"]:
            continue
        key = record_key(item)
        path = SOURCES / (key[0] if key[0].isalpha() else "_other") / f"{key}.yaml"
        if key in existing and SESSION not in path.read_text(encoding="utf-8"):
            print("key taken by another record, skipped:", key, file=sys.stderr)
            continue
        path.parent.mkdir(exist_ok=True)
        path.write_text(dump(record_for(item, copies.get(stem), names.named(item["row"]["name"]))), encoding="utf-8")
        written += 1
    HELD_BACK.parent.mkdir(parents=True, exist_ok=True)
    with HELD_BACK.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(["citation", "decided", "reason"])
        for item in sorted(held, key=lambda i: (int(i["row"]["volume"]), i["row"]["page"])):
            writer.writerow([item["row"]["citation"], item["row"]["decided"], item["held"]])
    print(f"wrote {written} records; {len(held)} held back")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    steps = {"list": list_step, "select": select_step, "fetch": fetch_step, "store": store_step, "records": records_step}
    for name in steps:
        sub.add_parser(name).add_argument("--work", required=True)
    args = parser.parse_args()
    steps[args.command](args)


if __name__ == "__main__":
    main()
