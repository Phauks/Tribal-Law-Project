#!/usr/bin/env python3
"""Opinions of the Attorney General of the United States and of the Office of
Legal Counsel on Indian affairs (corpus gap 14; research/analyses/2026-12-13-corpus-gaps.md,
item 6; the project held none).

Two sources, both works of the United States government:

Attorney General, 1789-1974. *Official Opinions of the Attorneys General of the
United States* (43 volumes; volume 43 ends in 1982, though its last opinions date
from 1974). The Internet Archive item "op-atty-gen"
(https://archive.org/details/op-atty-gen) holds all 43 volumes as scans with a
text layer (001.pdf to 043.pdf). HathiTrust holds the set too but refuses
scripts, so it is not used.

Office of Legal Counsel, 1933-2020. *Opinions of the Office of Legal Counsel*
(volumes 1-44, with 4A and 4B) and the supplemental volume of 1933-1977
opinions, as whole-volume PDFs listed on https://www.justice.gov/olc/opinions-volume.
The Office's list of single opinions (https://www.justice.gov/olc/opinions, 1,459
on Dec. 13, 2026) pages by "?page=", which justice.gov's robots.txt forbids and its
edge refuses (403 to any address with a query), so opinions since 2021 (not yet in
a bound volume) are taken only from the list's first page.

Every volume is kept whole. The script reads each volume's text, finds where each
opinion begins (its heading in the Attorney General volumes; the table of contents
in the Office of Legal Counsel volumes), and keeps an opinion as about Indian
affairs when its heading or title names Indian affairs (SUBJECT_WORDS) or when
its text uses those words often (STRONG_WORDS, at least TEXT_HITS times). Each kept
opinion is cut from its volume into a PDF of its own, by printed page range.

justice.gov asks robots for a 10-second Crawl-delay: the script makes one request
to it at a time, 10 seconds apart. archive.org gets 4 streams, 1 second apart.

Steps:
  list     Read the two volume lists and write the manifest
           (research/acquisition/attorney-general-opinions/manifest.csv).
  fetch    Download each manifest row still todo or failed into --work/files/,
           writing the row as it finishes.
  select   Read the volumes' text (pdftotext), find the opinions and those on
           Indian affairs, and cut each into --work/opinions/. Writes --work/opinions.json.
  file     Store the volumes and the cut opinions in the bucket
           (attorney-general-opinions/) and add them to the capture index.
  records  Write content/sources/<letter>/<key>.yaml for each opinion kept.

Usage:
  python3 scripts/law/attorney_general_opinions.py list --work DIR
  python3 scripts/law/attorney_general_opinions.py fetch --work DIR
  python3 scripts/law/attorney_general_opinions.py select --work DIR
  python3 scripts/law/attorney_general_opinions.py file --work DIR
  python3 scripts/law/attorney_general_opinions.py records --work DIR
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
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "captures"))
import capture_index  # noqa: E402

CAPTURE_INDEX = capture_index.INDEX
MANIFEST = ROOT / "research/acquisition/attorney-general-opinions/manifest.csv"
MANIFEST_FIELDS = ["id", "url", "expected_bytes", "status", "http_status", "bytes", "sha256", "r2_key", "fetched", "note"]
SOURCES = ROOT / "content/sources"
SESSION = "2026-12-13-attorney-general-opinions"
SCRIPT = "scripts/law/attorney_general_opinions.py"
TOPIC = "attorney-general-opinions"
TODAY = "2026-12-13"
AGENT = "TribalLawProject/1.0 (research archive)"

JUSTICE = "https://www.justice.gov"
LEGAL_COUNSEL_VOLUMES = f"{JUSTICE}/olc/opinions-volume"
LEGAL_COUNSEL_LIST = f"{JUSTICE}/olc/opinions"
JUSTICE_DELAY = 10  # robots.txt Crawl-delay
ARCHIVE_ITEM = "op-atty-gen"
ARCHIVE = "https://archive.org"

ATTORNEY_GENERAL = "Attorney General of the United States"
LEGAL_COUNSEL = "U.S. Department of Justice, Office of Legal Counsel"
ATTORNEY_GENERAL_SERIES = "Official Opinions of the Attorneys General of the United States"
LEGAL_COUNSEL_SERIES = "Opinions of the Office of Legal Counsel"
SUPPLEMENT_SERIES = "Opinions of the Office of Legal Counsel, Supplemental Volume 1 (1933-1977)"

SUBJECT_WORDS = re.compile(
    r"\b(?:Indians?|Tribes?|Tribal|Tribally|Indigenous|Sacred Sites|Hawaiian Home Lands|Alaska Natives?|Native Alaskans?|Native Hawaiians?|Native Americans?|Pueblos?|Reservations? \(Indian\)|"
    r"Indian Reservations?|Bureau of Indian Affairs|Indian Affairs|Indian Gaming|Gaming Regulatory|IGRA|Rancherias?|Allottees?|"
    r"Cherokees?|Choctaws?|Chickasaws?|Creeks? (?:Indians|Nation)|Seminoles?|Osages?|Navajos?|Sioux|Chippewas?|Ojibw?ay?|Menominees?|Klamath|"
    r"Kiowa|Comanche|Apaches?|Cheyennes?|Arapahoe?s?|Pottawatomies?|Potawatomi|Winnebagos?|Senecas?|Oneidas?|Mohawks?|Onondaga|Iroquois|"
    r"Six Nations|Five Civilized Tribes|Delawares? Indians|Shawnees?|Miamis? Indians|Kickapoos?|Sac and Fox|Sacs and Foxes|Wyandott?e?s?|"
    r"Ottawas? Indians|Pawnees?|Poncas?|Omahas? Indians|Otoes?|Kaws?|Kansas Indians|Quapaws?|Modocs?|Nez Perces?|Shoshones?|Bannocks?|Ute (?:Indians|Tribe|Reservation)|Southern Utes|Uintah|"
    r"Crow Indians|Blackfeet|Flathead|Yakimas?|Puyallup|Colville|Spokane Indians|Hopi|Zuni|Papagos?|Pimas?|Mission Indians|Metlakahtla|"
    r"Annette Island|Alaska Native Claims|Indian Self-Determination|Indian Child Welfare|Indian Civil Rights|Indian Country|"
    r"Indian Claims|Indian Trust|Indian Health|Indian Lands?|Indian Agents?|Indian Traders?|Indian Depredations?)\b")
# Words that, used often in an opinion's text, mark it as about Indian affairs even when its title does not say so.
STRONG_WORDS = re.compile(r"\b(?:Indians?|Indian tribes?|Indian nations?|tribal|tribes?|Indian country|Indian lands?|Indian reservations?|reservation Indians|"
                          r"Native Hawaiians?|Alaska Natives?|Bureau of Indian Affairs|Commissioner of Indian Affairs|Indian Affairs|Indian Gaming|"
                          r"allottees?|Indian agents?|Indian traders?|Indian Office)\b", re.I)
TEXT_HITS = 8  # and at least three a page
# Phrases that use the words but are not about Indian affairs.
NOT_INDIAN = re.compile(r"\b(?:West Indi\w*|East Indi\w*|Indiana\w*|Indian Ocean|Indian Head|Indian River|British India)\b")

RIGHTS = {"status": "no-permission-needed", "basis": "us-government-work",
          "basis_note": "A work of the United States government, not subject to copyright (17 U.S.C. § 105).",
          "redistribution": True}
CAPTURE_RIGHTS = "United States government work (17 U.S.C. § 105)."

_justice_lock = threading.Lock()
_justice_last = [0.0]
_archive_lock = threading.Lock()
_archive_last = [0.0]
_manifest_lock = threading.Lock()


def dump(value) -> str:
    return yaml.safe_dump(value, sort_keys=False, allow_unicode=True, width=10_000)


# ---------------------------------------------------------------- fetching

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


OPENER = urllib.request.build_opener(NoRedirect)


def polite_wait(url: str) -> None:
    """One request to justice.gov at a time, 10 seconds apart; archive.org requests at least 1 second apart."""
    host = urllib.parse.urlsplit(url).hostname or ""
    lock, last, gap = (_justice_lock, _justice_last, JUSTICE_DELAY) if host.endswith("justice.gov") else (_archive_lock, _archive_last, 1)
    with lock:
        pause = last[0] + gap - time.monotonic()
        if pause > 0:
            time.sleep(pause)
        last[0] = time.monotonic()


def request(url: str, target: Path | None = None) -> tuple[int, bytes | None, str]:
    """GET a URL, following redirects one polite hop at a time, backing off on 429 and 5xx (2, 4, 8, 16, 60 s; 5 tries).
    With a target the body streams to that file. Gives back (status, body or None, final URL)."""
    waits = [2, 4, 8, 16, 60]
    hops = 0
    attempt = 0
    while True:
        polite_wait(url)
        try:
            response = OPENER.open(urllib.request.Request(url, headers={"User-Agent": AGENT}), timeout=600)
            status = response.status
            if target is None:
                return status, response.read(), url
            target.parent.mkdir(parents=True, exist_ok=True)
            partial = target.with_suffix(target.suffix + ".part")
            with partial.open("wb") as handle:
                while block := response.read(1 << 20):
                    handle.write(block)
            partial.replace(target)
            return status, None, url
        except urllib.error.HTTPError as error:
            if error.code in (301, 302, 303, 307, 308) and hops < 5:
                url = urllib.parse.urljoin(url, error.headers["Location"])
                hops += 1
                continue
            if (error.code == 429 or error.code >= 500) and attempt < len(waits) - 1:
                time.sleep(waits[attempt])
                attempt += 1
                continue
            return error.code, None, url
        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError):
            if attempt < len(waits) - 1:
                time.sleep(waits[attempt])
                attempt += 1
                continue
            return 0, None, url


def get_text(url: str) -> str:
    status, body, _ = request(url)
    if status != 200 or body is None:
        raise SystemExit(f"{url}: HTTP {status}")
    return body.decode("utf-8", "replace")


# ---------------------------------------------------------------- manifest

def read_manifest() -> list[dict]:
    if not MANIFEST.exists():
        return []
    with MANIFEST.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def write_manifest(rows: list[dict]) -> None:
    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    with MANIFEST.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=MANIFEST_FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(sorted(rows, key=lambda row: row["id"]))


def volume_slug(label: str) -> str:
    """"4A" -> "04a", "12" -> "12"."""
    number = re.match(r"(\d+)([A-Z]?)", label)
    return f"{int(number.group(1)):02d}{number.group(2).lower()}"


def list_sources(args) -> None:
    """The manifest: the Office of Legal Counsel volumes, the Attorney General volumes and the newest single opinions."""
    work = Path(args.work)
    (work / "pages").mkdir(parents=True, exist_ok=True)
    rows = {row["id"]: row for row in read_manifest()}

    def add(row_id: str, url: str, expected: str = "", note: str = "") -> None:
        if row_id in rows:
            rows[row_id]["url"] = url
            rows[row_id]["expected_bytes"] = rows[row_id]["expected_bytes"] or expected
            return
        rows[row_id] = {"id": row_id, "url": url, "expected_bytes": expected, "status": "todo", "http_status": "", "bytes": "",
                        "sha256": "", "r2_key": "", "fetched": "", "note": note}

    page = get_text(LEGAL_COUNSEL_VOLUMES)
    (work / "pages" / "opinions-volume.html").write_text(page, encoding="utf-8")
    seen: set[str] = set()
    for link, label in re.findall(r'<a[^>]*href="([^"]+)"[^>]*>\s*Volume\s+(\d+[AB]?)\s*</a>', page):
        url = urllib.parse.urljoin(JUSTICE, html.unescape(link).split("?", 1)[0])
        row_id = f"legal-counsel-volume-{volume_slug(label)}"
        # The supplemental volume of 1933-1977 opinions is the second "Volume 1" on the page.
        if row_id in seen:
            row_id = "legal-counsel-volume-supplement-01"
        seen.add(row_id)
        add(row_id, url, note=f"{SUPPLEMENT_SERIES}" if "supplement" in row_id else f"{LEGAL_COUNSEL_SERIES}, volume {label}")

    meta = json.loads(get_text(f"{ARCHIVE}/metadata/{ARCHIVE_ITEM}"))
    (work / "pages" / "archive-metadata.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    for entry in meta["files"]:
        number = re.fullmatch(r"(\d{3})\.pdf", entry["name"])
        if number:
            volume = int(number.group(1))
            add(f"attorney-general-volume-{volume:02d}", f"{ARCHIVE}/download/{ARCHIVE_ITEM}/{entry['name']}", entry.get("size", ""),
                f"{ATTORNEY_GENERAL_SERIES}, volume {volume} (Internet Archive item {ARCHIVE_ITEM})")

    # The newest single opinions, from the first page of the Office's list (the only page robots.txt and the edge allow).
    listing = get_text(LEGAL_COUNSEL_LIST)
    (work / "pages" / "opinions.html").write_text(listing, encoding="utf-8")
    recent = []
    for block in re.findall(r'(?s)<article class="news-content-listing node-opinion">(.*?)</article>', listing):
        link = re.search(r'href="([^"]+)"', block)
        title = re.search(r'field-formatter--string">([^<]+)', block)
        date = re.search(r'<time datetime="(\d{4}-\d\d-\d\d)', block)
        overview = re.sub(r"<[^>]+>", " ", (re.search(r'(?s)field_overview">(.*?)</div>', block) or [None, ""])[1])
        if not (link and title and date):
            continue
        item = {"link": urllib.parse.urljoin(JUSTICE, link.group(1)), "title": html.unescape(title.group(1)).strip(), "date": date.group(1),
                "overview": re.sub(r"\s+", " ", html.unescape(overview)).strip()}
        recent.append(item)
        if SUBJECT_WORDS.search(item["title"] + " " + item["overview"]):
            number = re.search(r"/media/(\d+)/", item["link"])
            add(f"legal-counsel-opinion-{item['date'][:4]}-{number.group(1)}", item["link"], note=item["title"])
    (work / "recent.json").write_text(json.dumps(recent, indent=1, ensure_ascii=False), encoding="utf-8")
    write_manifest(list(rows.values()))
    print(f"manifest: {len(rows)} rows; {len(recent)} opinions on the list's first page, "
          f"{sum(1 for key in rows if key.startswith('legal-counsel-opinion-'))} about Indian affairs")


def fetch(args) -> None:
    work = Path(args.work)
    rows = read_manifest()
    by_id = {row["id"]: row for row in rows}
    todo = [row for row in rows if row["status"] in ("todo", "failed")]
    print(f"{len(todo)} to fetch of {len(rows)}")

    def save() -> None:
        with _manifest_lock:
            write_manifest(list(by_id.values()))

    def one(row: dict) -> None:
        target = work / "files" / f"{row['id']}.pdf"
        status, _, final = request(row["url"], target)
        row["http_status"] = str(status)
        row["fetched"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
        if status == 200 and target.exists():
            data_head = target.open("rb").read(5)
            size = target.stat().st_size
            if not data_head.startswith(b"%PDF"):
                row.update(status="refused" if b"<" in data_head else "failed", note=(row["note"] + "; not a PDF").strip("; "))
                target.unlink()
            elif row["expected_bytes"] and int(row["expected_bytes"]) != size:
                row.update(status="failed", bytes=str(size), note=(row["note"] + f"; size {size} differs from expected").strip("; "))
            else:
                digest = hashlib.sha256()
                with target.open("rb") as handle:
                    while block := handle.read(1 << 20):
                        digest.update(block)
                row.update(status="done", bytes=str(size), sha256=digest.hexdigest())
        elif status in (401, 403):
            row["status"] = "refused"
        elif status in (404, 410):
            row["status"] = "missing"
        else:
            row["status"] = "failed"
        print(row["id"], row["status"], row["http_status"], row["bytes"], flush=True)
        save()

    justice = [row for row in todo if "justice.gov" in row["url"]]
    others = [row for row in todo if "justice.gov" not in row["url"]]
    # One stream for justice.gov (its Crawl-delay), four for archive.org.
    with concurrent.futures.ThreadPoolExecutor(1) as justice_pool, concurrent.futures.ThreadPoolExecutor(4) as archive_pool:
        futures = [justice_pool.submit(one, row) for row in justice] + [archive_pool.submit(one, row) for row in others]
        for future in futures:
            future.result()
    counts: dict[str, int] = {}
    for row in by_id.values():
        counts[row["status"]] = counts.get(row["status"], 0) + 1
    print(counts)


# ---------------------------------------------------------------- reading the volumes

MONTH = r"(?:January|February|March|April|May|June|July|August|September|October|November|December|Jan\.|Feb\.|Aug\.|Sept?\.|Oct\.|Nov\.|Dec\.)"
DATE = re.compile(r"(" + MONTH + r")\s*(\d{1,2})\s*[,.]?\s*(1[789]\d\s?\d|20[0-2]\s?\d)", re.I)
# An Attorney General's opinion opens with its heading in capitals, a syllabus, and then the office and date.
# From volume 39 (1937) on, the date stands alone in capitals ("JANUARY 8, 1941.").
DATELINE = re.compile(r"^\s*(?:ATTORNEY[- ]?GENERAL'?S?\s+OFFICE|OFFICE\s+OF\s+(?:THE\s+)?ATTORNEY[- ]?GENERAL|DEPARTMENT\s+OF\s+JUSTICE)\b"
                      r"|^\s{12,}(?:JANUARY|FEBRUARY|MARCH|APRIL|MAY|JUNE|JULY|AUGUST|SEPTEMBER|OCTOBER|NOVEMBER|DECEMBER)\s+\d{1,2}\s*,\s*\d{4}\s*\.?\s*$", re.I)
# The close of an opinion, and the printer's signature marks at the foot of some pages ("5687—VOL 20——36").
CLOSING = re.compile(r"obedient servant|Very respectfully|Respectfully,|^\s*(?:The|To the)\s+[A-Z]{3,}|^\s*Hon\.\s|^\s*[A-Z][A-Z.]+\s+[A-Z]\.\s+[A-Z]+\.?\s*$")
SIGN_OFF = re.compile(r"respectfully|obedient servant|yours,|^\s*Sincerely", re.I)
SIGNATURE_MARK = re.compile(r"\bVOL\.?\s*[IVXLC\d]+\s*[-—]|^\s*\d{3,6}\s*[-—°]", re.I)


def volume_pages(path: Path) -> list[str]:
    """The text of each page of a volume (pdftotext, layout kept)."""
    out = subprocess.run(["pdftotext", "-layout", str(path), "-"], capture_output=True, text=True, check=True).stdout
    pages = out.split("\f")
    return pages[:-1] if pages and not pages[-1].strip() else pages


def _number(token: str) -> int | None:
    token = token.replace("I", "1").replace("l", "1").replace("O", "0").replace("o", "0")
    return int(token) if token.isdigit() and 0 < int(token) < 2000 else None


def printed_pages(pages: list[str]) -> list[int | None]:
    """The printed page number of each scan page: the numbers in the running heads and feet, smoothed by the most common
    difference between scan page and printed page among the pages around it."""
    seen: list[list[int]] = []
    for text in pages:
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        found = []
        for line in lines[:2] + lines[-2:]:
            for token in re.findall(r"^([0-9IlOo]{1,4})\b|\b([0-9IlOo]{1,4})$", line):
                number = _number(token[0] or token[1])
                if number:
                    found.append(number)
        seen.append(found)
    out: list[int | None] = []
    for index in range(len(pages)):
        votes: dict[int, int] = {}
        for near in range(max(0, index - 12), min(len(pages), index + 13)):
            for number in seen[near]:
                votes[near - number] = votes.get(near - number, 0) + 1
        best = max(votes.items(), key=lambda item: item[1]) if votes else None
        out.append(index - best[0] if best and best[1] >= 3 and index - best[0] > 0 else None)
    return out


def caps(line: str) -> bool:
    letters = re.sub(r"[^A-Za-z]", "", line)
    return len(letters) >= 3 and sum(char.isupper() for char in letters) / len(letters) > 0.85


def clean_title(text: str) -> str:
    text = re.sub(r"\s+", " ", text).strip(" .,;")
    text = re.sub(r"\s+([,.;:’”)])", r"\1", text)
    text = re.sub(r"([(“])\s+", r"\1", text)
    text = re.sub(r"(\w) -(\w)", r"\1-\2", text)  # a space the scan's text put before a hyphen
    text = re.sub(r"(\w)- ([a-z])", r"\1\2", text)  # a word broken at a line's end
    text = re.sub(r"(\w)- ([A-Z])", r"\1-\2", text)
    text = re.sub(r"\s+(?:-|—|--)\s+|—\s*|\s*—", "—", text)
    return text


def title_case(text: str) -> str:
    small = {"a", "an", "and", "as", "at", "by", "for", "from", "in", "into", "of", "on", "or", "the", "to", "under", "upon", "with", "v.", "vs."}
    words = []
    for index, word in enumerate(text.split(" ")):
        lower = word.lower()
        if re.fullmatch(r"(?:[A-Z]\.){2,},?|[IVX]+[.,]?|U\.S\.?,?", word):
            words.append(word)
        elif index and lower in small:
            words.append(lower)
        else:
            words.append(re.sub(r"[a-z]", lambda found: found.group(0).upper(), lower, count=1))
    return re.sub(r"(?<=[-—])[a-z]", lambda found: found.group(0).upper(), " ".join(words))


def iso_date(match: re.Match | None) -> str:
    if not match:
        return ""
    month = match.group(1).rstrip(".")[:3]
    try:
        return dt.datetime.strptime(f"{month} {match.group(2)} {match.group(3).replace(' ', '')}", "%b %d %Y").date().isoformat()
    except ValueError:
        return ""


def indian_hits(text: str) -> int:
    return len(STRONG_WORDS.findall(NOT_INDIAN.sub(" ", text)))


def about_indian_affairs(title: str) -> bool:
    return bool(SUBJECT_WORDS.search(NOT_INDIAN.sub(" ", title_case(title) if caps(title) else title)))


def running_title(text: str) -> str:
    """The opinion's title from a page's running heads: the line under the page heading in the older volumes
    ("Claim for Damages for Breach of Contract."), or the even page's heading itself in the later ones
    ("14 Political Activity by Government Employees")."""
    lines = [line.strip() for line in text.splitlines() if line.strip()][:2]
    addressee = re.compile(r"^(?:The|To the)\s+(?:President|Secretary|Attorney|Postmaster|Acting|Director|Chairman|Administrator|Comptroller)|^HON\b|^TO THE\b", re.I)
    if lines:
        first = re.sub(r"^\d+\s+Op\s*\.\s*A\s*\.\s*G\s*\.\s*|^\d+\s+|\s+\d+$", "", lines[0]).strip()
        if first and first != lines[0] and not addressee.search(first) and not caps(first) and len(first) < 100:
            return first
    if len(lines) > 1 and len(lines[1]) < 90 and re.match(r"[A-Z]", lines[1]) and not lines[1].endswith("-") and not addressee.search(lines[1]):
        return lines[1]
    return ""


def attorney_general_opinions(pages: list[str]) -> list[dict]:
    """Each opinion in an Attorney General volume: its heading (the capitals before its syllabus and dateline), the scan
    page it starts on, and its text up to the next heading. The index at the volume's end is left out."""
    lines = [(page, line) for page, text in enumerate(pages) for line in text.splitlines()]
    index_starts = next((page for page, text in enumerate(pages) if page > len(pages) * 0.6
                         and re.match(r"\s*(?:\d+\s+)?(?:INDEX|DIGEST|TABLE OF CASES)\b|\s*(?:INDEX|DIGEST)\s*\.?\s*$", text.strip().splitlines()[0] if text.strip() else "")), len(pages))
    starts = []
    for at, (page, line) in enumerate(lines):
        if not DATELINE.match(line) or page >= index_starts:
            continue
        back = at - 1
        heading = True
        while back >= 0 and at - back < 60:
            text = lines[back][1].strip()
            first_lines = [entry.strip() for entry in pages[lines[back][0]].splitlines() if entry.strip()][:2]
            if CLOSING.search(text):
                heading = False  # the previous opinion's close: this one has no heading of its own
                break
            if text and caps(text) and not DATELINE.match(text) and not SIGNATURE_MARK.search(text) and text not in first_lines:
                # A name in capitals just under "Respectfully," is the previous opinion's signature, not a heading.
                before = [lines[number][1] for number in range(max(0, back - 4), back) if lines[number][1].strip()][-1:]
                if any(SIGN_OFF.search(entry) for entry in before):
                    heading = False
                break
            back -= 1
        if back < 0 or at - back >= 60:
            continue
        if not heading:
            # The opinion's title is the running head under the page heading of the page after.
            title = running_title(pages[page + 1] if page + 1 < len(pages) else "")
            date = iso_date(DATE.search(" ".join(lines[number][1] for number in range(at, min(len(lines), at + 4)))))
            if not (starts and starts[-1]["line"] >= at - 1):
                starts.append({"line": at, "page": page, "title": clean_title(title), "date": date})
            continue
        top = back
        while top - 1 >= 0 and back - top < 6:
            above = lines[top - 1][1].strip()
            if SIGNATURE_MARK.search(above) or CLOSING.search(above):
                break
            if above and caps(above) and not DATELINE.match(above) and not re.match(r"^(?:OPINIONS|OF|HON\.?|APPOINTED)\b", above):
                top -= 1
            elif not above and top - 2 >= 0 and caps(lines[top - 2][1].strip()) and back - top < 3 \
                    and not re.match(r"^(?:OPINIONS|OF|HON\.?|APPOINTED)\b", lines[top - 2][1].strip()) and not CLOSING.search(lines[top - 2][1]):
                top -= 2
            else:
                break
        title = clean_title(" ".join(lines[number][1].strip() for number in range(top, back + 1)))
        date = iso_date(DATE.search(" ".join(lines[number][1] for number in range(at, min(len(lines), at + 4)))))
        if starts and starts[-1]["line"] == top:
            continue
        starts.append({"line": top, "page": lines[top][0], "title": title, "date": date})
    out = []
    for number, start in enumerate(starts):
        end_line = starts[number + 1]["line"] if number + 1 < len(starts) else next((at for at, (page, _) in enumerate(lines) if page >= index_starts), len(lines))
        body = "\n".join(line for _, line in lines[start["line"]:end_line])
        last_page = lines[max(start["line"], end_line - 1)][0]
        # A page whose only text of this opinion is above the next heading still belongs to it; a next heading at a page's top does not.
        if number + 1 < len(starts):
            next_start = starts[number + 1]
            above = 0
            at = next_start["line"] - 1
            while at >= 0 and lines[at][0] == next_start["page"]:
                above += bool(lines[at][1].strip())
                at -= 1
            last_page = next_start["page"] if above > 3 else max(start["page"], next_start["page"] - 1)
        out.append({"title": start["title"], "date": start["date"], "first": start["page"], "last": last_page, "body": body})
    return out


TOC_LINE = re.compile(r"^(.*?)(?:\s*[._…·\s]{3,}|\s{2,})\s*([0-9Il'$S](?: ?[0-9Il'$S]){0,3})[,.]?\s*$")
CONTENTS = re.compile(r"C\s?o\s?n\s?t\s?e\s?n\s?t\s?s", re.I)
TOC_SKIP = re.compile(r"^(?:N\s?u\s?m\s?b\s?e\s?r\b.*|C\s?o\s?n\s?t\s?e\s?n\s?t\s?s(?:\s+P\s?a\s?g\s?e)?|P\s?a\s?g\s?e|[ivxlc]+|Opinions? o\s?f the .*|"
                      r"Memorandum Opinions .*|Supplemental Opinions .*|Table o\s?f Contents|I\s?n\s?d\s?e\s?x)$", re.I)


def tidy(title: str) -> str:
    """Spaces the scan's text put inside words of a contents entry: the date in parentheses at its end
    ("(D ecem ber 24, 1 9 8 1)"), "o f", and a capital standing apart from the rest of its word ("T ort")."""
    date = re.search(r"\(([^()]*\d[^()]*)\)\s*\.?\s*$", title)
    if date and re.search(r"[A-Za-z]", date.group(1)):
        inner = re.sub(r"\s+", "", date.group(1))
        inner = re.sub(r"^([A-Za-z]+)(\d{1,2}),?(\d{4})$", r"\1 \2, \3", inner)
        title = title[:date.start()] + "(" + inner + ")"
    title = re.sub(r"\bo f\b", "of", title)
    title = re.sub(r"\b([B-HJ-Z]) ([a-z]{2,})", r"\1\2", title)
    return title.strip(" .")


def contents(pages: list[str], printed: list[int | None]) -> list[tuple[str, int]]:
    """The table of contents of an Office of Legal Counsel volume: (title with its date, printed page), read from the first
    page headed Contents to the page before the first opinion."""
    begin = next((scan for scan, text in enumerate(pages[:60]) if CONTENTS.search(text) and len(TOC_LINE.findall(text)) + sum(
        1 for line in text.splitlines() if TOC_LINE.match(line.strip())) >= 2), None)
    if begin is None:
        return []
    # The contents run until the first page with fewer than two lines that end in a page number.
    first_opinion = next((scan for scan in range(begin + 1, len(pages))
                          if sum(1 for line in pages[scan].splitlines() if TOC_LINE.match(line.strip()) and re.search(r"[._…·]{4,}", line)) < 2), len(pages))
    entries, buffer = [], []
    for text in pages[begin:first_opinion]:
        for line in text.splitlines():
            line = line.strip()
            if not line or TOC_SKIP.match(line):
                continue
            found = TOC_LINE.match(line)
            page = found and re.sub(r"[^0-9]", "", found.group(2).replace("I", "1").replace("l", "1").replace("$", "8").replace("S", "5"))
            if found and page and found.group(1).strip() and not TOC_SKIP.match(clean_title(found.group(1))):
                buffer.append(found.group(1))
                title = clean_title(" ".join(buffer))
                title = re.sub(r"^\d{2}-\d+[A-Z]?\s+", "", title)  # the opinion's number in volumes 1-3
                entries.append((tidy(title), int(page)))
                buffer = []
            elif found and page and buffer:
                title = clean_title(" ".join(buffer))
                entries.append((tidy(re.sub(r"^\d{2}-\d+[A-Z]?\s+", "", title)), int(page)))
                buffer = []
            else:
                buffer.append(line)
    return entries


def legal_counsel_opinions(path: Path, pages: list[str], printed: list[int | None]) -> list[dict]:
    """Each opinion in an Office of Legal Counsel volume, from its table of contents: the title and printed page of each,
    found in the scan by the printed page numbers. Each opinion begins on a new page."""
    toc = contents(pages, printed)
    printed_to_scan: dict[int, int] = {}
    for scan, number in enumerate(printed):
        if number is not None and number not in printed_to_scan:
            printed_to_scan[number] = scan
    index_page = next((scan for scan, text in enumerate(pages) if scan > len(pages) * 0.7 and re.match(r"\s*(?:Index|INDEX|I N D E X)\b", text.strip())), len(pages))
    starts = [(printed_to_scan[page], page, title) for title, page in toc if page in printed_to_scan]
    starts.sort(key=lambda start: (start[0], start[1]))
    out = []
    for number, (scan, page, title) in enumerate(starts):
        following = next((later[0] for later in starts[number + 1:] if later[0] > scan), index_page)
        last = max(scan, following - 1)
        shared = sum(1 for other in starts if other[0] == scan) > 1
        date = iso_date(DATE.search(title)) or iso_date(DATE.search(pages[scan][:2500]))
        out.append({"title": re.sub(r"\.?\s*\(" + MONTH + r"[^)]*\d{4}\)\s*$", "", title, flags=re.I).strip(" ."), "date": date,
                    "first": scan, "last": last, "page": page, "body": "\n".join(pages[scan:last + 1]), "shared": shared})
    return out


def slug(text: str, words: int = 8) -> str:
    kept = [word for word in re.sub(r"[^a-z0-9 ]+", " ", text.lower().replace("’", "").replace("'", "")).split()
            if word not in {"the", "of", "a", "an", "and", "to", "in", "for", "on", "by", "under", "with", "whether"}]
    return "-".join(kept[:words]) or "opinion"


def cut(source: Path, first: int, last: int, target: Path) -> None:
    from pypdf import PdfReader, PdfWriter

    reader = PdfReader(str(source))
    writer = PdfWriter()
    for page in range(first, last + 1):
        writer.add_page(reader.pages[page])
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("wb") as handle:
        writer.write(handle)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while block := handle.read(1 << 20):
            digest.update(block)
    return digest.hexdigest()


def read_volume(work: Path, row: dict) -> list[dict]:
    """Every opinion in one volume, with whether it is about Indian affairs."""
    path = work / "files" / f"{row['id']}.pdf"
    pages = volume_pages(path)
    printed = printed_pages(pages)
    series = "attorney-general" if row["id"].startswith("attorney-general") else \
        "legal-counsel-supplement" if "supplement" in row["id"] else "legal-counsel"
    volume = re.search(r"volume-(?:supplement-)?(\d+[ab]?)$", row["id"]).group(1).lstrip("0").upper()
    found = attorney_general_opinions(pages) if series == "attorney-general" else legal_counsel_opinions(path, pages, printed)
    # A date the scan's text misread ("1942" for "1842") lies far from the volume's other dates: it is dropped.
    years = sorted(int(opinion["date"][:4]) for opinion in found if opinion["date"])
    middle = years[len(years) // 2] if years else None
    out = []
    for opinion in found:
        if middle and opinion["date"] and abs(int(opinion["date"][:4]) - middle) > 12:
            opinion["date"] = ""
        if re.fullmatch(r"(?i)dep\w+ of justice|attorney[- ]general", opinion["title"].strip(" .")):
            opinion["title"] = ""
        body = opinion.pop("body")
        page = opinion.get("page") or printed[opinion["first"]]
        hits = indian_hits(body)
        title = title_case(opinion["title"]) if caps(opinion["title"]) else opinion["title"]
        out.append({**opinion, "title": title, "series": series, "volume": volume, "volume_year": str(middle or ""), "manifest": row["id"], "page": page,
                    "pages": opinion["last"] - opinion["first"] + 1, "hits": hits, "title_match": about_indian_affairs(opinion["title"]),
                    "selected": about_indian_affairs(opinion["title"]) or (hits >= TEXT_HITS and hits >= 3 * (opinion["last"] - opinion["first"] + 1))})
    return out


def opinion_key(opinion: dict) -> str:
    if opinion["series"] == "attorney-general":
        return f"attorney-general-opinion-{opinion['volume'].lower()}-op-atty-gen-{opinion['page']}"
    year = (opinion["date"] or opinion["volume_year"])[:4]  # an undated opinion takes the year most of its volume's opinions bear
    return f"legal-counsel-opinion-{year}-{slug(opinion['title'])}"


def select(args) -> None:
    work = Path(args.work)
    rows = [row for row in read_manifest() if row["status"] == "done" and "-volume-" in row["id"]]
    with concurrent.futures.ProcessPoolExecutor(4) as pool:
        volumes = list(pool.map(read_volume, [work] * len(rows), rows))
    everything = [opinion for volume in volumes for opinion in volume]
    chosen = [opinion for opinion in everything if opinion["selected"]]
    keys: dict[str, int] = {}
    for opinion in chosen:
        key = opinion_key(opinion)
        keys[key] = keys.get(key, 0) + 1
        opinion["key"] = key if keys[key] == 1 else f"{key}-{keys[key]}"
    for opinion in chosen:
        target = work / "opinions" / f"{opinion['key']}.pdf"
        if not target.exists():
            cut(work / "files" / f"{opinion['manifest']}.pdf", opinion["first"], opinion["last"], target)
        opinion.update(file=f"opinions/{opinion['key']}.pdf", sha256=sha256_file(target), bytes=target.stat().st_size)
    (work / "all-opinions.json").write_text(json.dumps(everything, indent=1, ensure_ascii=False), encoding="utf-8")
    (work / "opinions.json").write_text(json.dumps(chosen, indent=1, ensure_ascii=False), encoding="utf-8")
    for series in ("attorney-general", "legal-counsel", "legal-counsel-supplement"):
        print(f"{series}: {sum(1 for o in everything if o['series'] == series)} opinions found, "
              f"{sum(1 for o in chosen if o['series'] == series)} about Indian affairs "
              f"({sum(1 for o in chosen if o['series'] == series and o['title_match'])} by title)")


# ---------------------------------------------------------------- the bucket and the records

def series_name(opinion: dict) -> str:
    return {"attorney-general": ATTORNEY_GENERAL_SERIES, "legal-counsel": LEGAL_COUNSEL_SERIES,
            "legal-counsel-supplement": SUPPLEMENT_SERIES}[opinion["series"]]


def reporter(opinion: dict) -> str:
    """The reporter citation: "9 Op. Att'y Gen. 24", "3 Op. O.L.C. 111", "1 Op. O.L.C. Supp. 12"."""
    if opinion["series"] == "attorney-general":
        return f"{opinion['volume']} Op. Att'y Gen. {opinion['page']}"
    if opinion["series"] == "legal-counsel-supplement":
        return f"1 Op. O.L.C. Supp. {opinion['page']}"
    return f"{opinion['volume']} Op. O.L.C. {opinion['page']}"


def volume_key(manifest_id: str) -> str:
    return f"{TOPIC}/volumes/{manifest_id}.pdf"


def file(args) -> None:
    sys.path.insert(0, str(ROOT / "scripts/captures"))
    import mirror_captures  # noqa: E402

    work = Path(args.work)
    opinions = json.loads((work / "opinions.json").read_text(encoding="utf-8"))
    manifest = read_manifest()
    rows = mirror_captures.load_index()
    filed = {row["key"] for row in rows}
    by_digest = {row["sha256"]: row["key"] for row in rows}
    s3 = mirror_captures.client()
    bucket = mirror_captures.bucket_name()
    cut_from: dict[str, list[str]] = {}
    for opinion in opinions:
        cut_from.setdefault(opinion["manifest"], []).append(opinion["key"])
    todo = []
    for row in manifest:
        if row["status"] != "done" or "-volume-" not in row["id"]:
            continue
        key = volume_key(row["id"])
        row["r2_key"] = by_digest.get(row["sha256"], key)
        if key not in filed and row["sha256"] not in by_digest:
            todo.append({"key": key, "path": work / "files" / f"{row['id']}.pdf", "sha256": row["sha256"], "bytes": int(row["bytes"]),
                         "title": row["note"].split(" (Internet Archive")[0], "links": [row["url"]],
                         "records": ";".join(cut_from.get(row["id"], [])),
                         "obtained": "downloaded by script from the Internet Archive item op-atty-gen" if row["id"].startswith("attorney-general")
                         else "downloaded by script from the Office of Legal Counsel's Opinions by Volume page (justice.gov)"})
            by_digest[row["sha256"]] = key
    write_manifest(manifest)
    for opinion in opinions:
        key = f"{TOPIC}/{opinion['file']}"
        if key in filed or opinion["sha256"] in by_digest:
            continue
        source = next(row for row in manifest if row["id"] == opinion["manifest"])
        todo.append({"key": key, "path": work / opinion["file"], "sha256": opinion["sha256"], "bytes": opinion["bytes"],
                     "title": f"{opinion['title'] or 'Untitled opinion'}, {reporter(opinion)} ({(opinion['date'] or '')[:4] or 'undated'})",
                     "links": [source["url"]], "records": opinion["key"],
                     "obtained": f"pages {opinion['first'] + 1}-{opinion['last'] + 1} cut by script from {volume_key(source['id'])}"})
        by_digest[opinion["sha256"]] = key

    def put(entry):
        ok = mirror_captures.store(s3, bucket, entry["key"], digest=entry["sha256"], content_type="application/pdf", path=entry["path"])
        return entry if ok else None

    added = 0
    with concurrent.futures.ThreadPoolExecutor(8) as pool:
        for entry, result in zip(todo, pool.map(put, todo)):
            if not result:
                print("verification failed:", entry["key"], file=sys.stderr)
                continue
            rows.append(mirror_captures.index_row(
                key=entry["key"], size=entry["bytes"], digest=entry["sha256"], media="application/pdf", topic=TOPIC, title=entry["title"],
                nations="", obtained=entry["obtained"], links=entry["links"], record=entry["records"], redistribution="yes",
                rights=CAPTURE_RIGHTS, existing_keys=filed))
            filed.add(entry["key"])
            added += 1
    mirror_captures.write_index(rows)
    print(f"filed {added}")


def record_for(opinion: dict, copy: dict | None, source_url: str, nations: list[str]) -> dict:
    attorney_general = opinion["series"] == "attorney-general"
    date = opinion["date"]
    year = date[:4] if date else ""
    title = opinion["title"] or f"Opinion at {reporter(opinion)}"
    citation = {"type": "report", "title": title, "author": [{"literal": ATTORNEY_GENERAL if attorney_general else LEGAL_COUNSEL}],
                "genre": "Attorney General's opinion" if attorney_general else "Office of Legal Counsel opinion",
                "container-title": series_name(opinion), "volume": opinion["volume"] if opinion["series"] != "legal-counsel-supplement" else "1",
                "page": str(opinion["page"])}
    if date:
        citation["issued"] = {"date-parts": [[int(part) for part in date.split("-")]]}
    link = f"{source_url}#page={opinion['first'] + 1}"
    citation.update({"URL": link, "accessed": {"date-parts": [[2026, 12, 13]]}})
    indigo = f"{title}, {reporter(opinion)} ({year or 'n.d.'})"
    where = (f"Printed in volume {opinion['volume']} of {series_name(opinion)} beginning at page {opinion['page']} "
             f"(pages {opinion['first'] + 1}-{opinion['last'] + 1} of the volume's scan"
             + (", Internet Archive item op-atty-gen" if attorney_general else ", justice.gov") + ").")
    how = ("Title" + (" (set from the heading's capitals into title case)" if attorney_general else "")
           + ", date and page read by script from the volume's text layer"
           + ("" if opinion["title_match"] else f"; kept because its text uses Indian-affairs words {opinion['hits']} times though its title does not")
           + ("; the cut's first and last pages may also hold the end or start of neighboring opinions" if attorney_general else "") + ".")
    notes = (f"Indigo Book citation: {indigo}. {where} {how} Generated by {SCRIPT}, with the nations matched by name in the title; "
             "not yet read by a person (Unverified).")
    record = {"key": opinion["key"], "kind": "federal-agency-document", "citation": citation, "original_link": link, "retrieved": TODAY}
    if copy:
        record["file"] = copy
    record["rights"] = RIGHTS
    record["jurisdictions"] = [{"level": "federal"}]
    if nations:
        record["tribes"] = nations
    record.update({"topics": ["attorney-general-opinion" if attorney_general else "legal-counsel-opinion"],
                   "access": {"open": True, "pull_from": ["free-web"]}, "found_in": [SESSION], "notes": notes,
                   "review": {"status": "unverified", "by": SCRIPT, "date": TODAY,
                              "checks": [{"check": "listing", "result": "missing",
                                          "detail": "Found by reading the volume's text by script; the volume's own index was not checked"}]}})
    return record


def records(args) -> None:
    sys.path.insert(0, str(ROOT / "scripts/law"))
    from nation_names import NationNames  # noqa: E402

    work = Path(args.work)
    opinions = json.loads((work / "opinions.json").read_text(encoding="utf-8"))
    urls = {row["id"]: row["url"] for row in read_manifest()}
    copies = {}
    for row in capture_index.read_rows():
        copies[row["sha256"]] = {"storage_key": row["key"], "checksum": row["sha256"], "media_type": row["media_type"], "bytes": int(row["bytes"])}
    names = NationNames()
    # Opinions cut from one volume link to that volume (at their own pages, which lint_records sets aside): each lists the others
    # it shares the volume with (lint_records duplicate-link).
    by_volume: dict[str, list[str]] = {}
    for opinion in opinions:
        by_volume.setdefault(opinion["manifest"], []).append(opinion["key"])
    written = 0
    for opinion in opinions:
        path = SOURCES / opinion["key"][0] / f"{opinion['key']}.yaml"
        if path.exists() and SESSION not in path.read_text(encoding="utf-8"):
            print("key taken by another record, skipped:", opinion["key"], file=sys.stderr)
            continue
        record = record_for(opinion, copies.get(opinion["sha256"]), urls[opinion["manifest"]], names.find(opinion["title"]))
        others = sorted(other for other in by_volume[opinion["manifest"]] if other != opinion["key"])
        if others:
            record = {**{name: value for name, value in record.items() if name in ("key", "kind", "citation", "original_link", "retrieved", "file")},
                      "shares_link_with": others, **record}
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(dump(record), encoding="utf-8")
        written += 1
    print(f"wrote {written} records")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("list", "fetch", "select", "file", "records"):
        sub.add_parser(name).add_argument("--work", required=True)
    args = parser.parse_args()
    {"list": list_sources, "fetch": fetch, "select": select, "file": file, "records": records}[args.command](args)


if __name__ == "__main__":
    main()
